"""Exercise all initially enabled collection methods with real manual review."""

from pathlib import Path
import re
import time
from uuid import uuid4

from playwright.sync_api import expect


def dialog_geometry(page, dialog, control):
    """Check a real viewport and scroll the action inside a bounded dialog."""
    expect(dialog).to_be_visible()
    dialog.evaluate("""async e => {
        await Promise.all(e.getAnimations().map(a => a.finished.catch(() => {})));
        await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
    }""")
    box = dialog.bounding_box()
    viewport = page.viewport_size
    diagnostic = "Dialog bounds after layout: " + str(dict(viewport=viewport, bounds=box))
    assert box and box["y"] >= 0 and box["x"] >= 0, diagnostic
    assert box["y"] + box["height"] <= viewport["height"] + 1, diagnostic
    assert box["x"] + box["width"] <= viewport["width"] + 1, diagnostic
    assert abs(box["x"] + box["width"] / 2 - viewport["width"] / 2) < 2
    control.scroll_into_view_if_needed()
    assert control.evaluate("""e => {
        const r = e.getBoundingClientRect();
        const hit = document.elementFromPoint(r.x+r.width/2, r.y+r.height/2);
        return r.top >= 0 && r.bottom <= innerHeight + 1 &&
            r.left >= 0 && r.right <= innerWidth + 1 &&
            (hit === e || e.contains(hit));
    }""")


def exercise(page, call, review_call, sql, base, out, run, rate, admin, supervisor):
    assert admin["id"] != supervisor["id"]
    order = call(
        "POST", "/orders",
        dict(customer_name="Method matrix " + run,
             customer_phone="+584120000000",
             pickup_address="Synthetic method origin",
             delivery_address="Synthetic method destination",
             delivery_contact="Laboratory only",
             items=[dict(product_name="Four exact payments", quantity="1", unit_price="3.00")],
             delivery_fee="1.00", currency="USD"),
        201,
    )
    oid = order["id"]
    path = "/customer-collections/orders/" + oid
    quote = call(
        "POST", "/currency/orders/" + oid + "/quotes",
        dict(request_key=str(uuid4()), rate_id=rate["id"], expected_pricing_revision=1),
        201,
    )
    assert quote["rate"]["ves_per_usd"] == "1.50000000"
    records, screens, checks = [], [], []
    cases = [
        ("cash-usd", "EFECTIVO", "USD", "1.00"),
        ("cash-ves", "EFECTIVO", "VES", "1.50"),
        ("transfer-ves", "TRANSFERENCIA", "VES", "1.50"),
        ("mobile-ves", "PAGO_MOVIL", "VES", "1.50"),
    ]
    for index, (name, method, currency, actual) in enumerate(cases):
        # UI reads and direct API requests share the real actor budget.
        # Keep each method in its own unmodified window, with no retry of writes.
        for _ in range(61):
            time.sleep(1)
        page.set_viewport_size(dict(width=844, height=390))
        page.goto(base + "/manager/operations/orders/" + oid, wait_until="domcontentloaded")
        panel = page.get_by_role("region", name="Cobros de clientes", exact=True)
        submit = panel.get_by_role("button", name="Revisar declaración de cobro", exact=True)
        expect(submit).to_be_visible(timeout=20000)
        panel.get_by_label("Medio de cobro", exact=True).select_option(method)
        if method != "PAGO_MOVIL":
            panel.get_by_label("Moneda recibida", exact=True).select_option(currency)
        else:
            expect(panel.get_by_label("Moneda recibida", exact=True)).to_have_value("VES")
            expect(panel.get_by_label("Moneda recibida", exact=True)).to_be_disabled()
        if currency == "VES":
            panel.get_by_label("Cotización BCV conservada", exact=True).select_option(quote["id"])
        panel.get_by_label("Abono a la orden en USD", exact=True).fill("1.00")
        panel.get_by_label("Importe realmente recibido", exact=True).fill(actual)
        panel.get_by_label("Alias interno de caja o cuenta", exact=True).fill("METHODS-" + run.upper())
        panel.get_by_label("Referencia completa o recibo único", exact=True).fill(name.upper() + "-" + run.upper())
        acknowledgement = panel.get_by_label(re.compile("Confirmo que el importe"))
        acknowledgement.check()
        panel.get_by_label("Importe realmente recibido", exact=True).fill("1.01")
        expect(acknowledgement).not_to_be_checked()
        expect(submit).to_be_disabled()
        panel.get_by_label("Importe realmente recibido", exact=True).fill(actual)
        acknowledgement.check()
        submit.click()
        modal = page.get_by_role("dialog", name="Confirmar declaración de cobro", exact=True)
        expect(modal).to_be_visible()
        for width, height in [(844, 390), (320, 844)]:
            page.set_viewport_size(dict(width=width, height=height))
            dialog_geometry(page, modal, modal.get_by_role("button", name="Cancelar", exact=True))
            file = name + "-review-" + str(width) + ".png"
            page.screenshot(path=str(Path(out) / file), animations="disabled")
            screens.append(file)
        modal.get_by_role("button", name="Cancelar", exact=True).click()
        before = call("GET", path)
        assert before["collection_revision"] == index * 2
        assert len(before["collections"]) == index
        submit.click()
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/v1" + path)) as posted:
            modal.get_by_role("button", name="Confirmar y guardar", exact=True).click()
        assert posted.value.status == 201
        receipt = posted.value.json()
        payload = posted.value.request.post_data_json
        assert receipt["amount_usd"] == "1.00" and receipt["paid_amount"] == actual
        assert receipt["paid_currency"] == currency and receipt["method"] == method
        assert receipt["declared_by"] == admin["id"]
        assert receipt["status"] == "PENDIENTE" and receipt["bank_verified"] is False
        assert receipt["quote"] == (quote if currency == "VES" else None)
        assert call("POST", path, payload, 201) == receipt
        pending = call("GET", path)
        assert pending["summary"]["pending_usd"] == "1.00"
        assert pending["summary"]["verified_usd"] == str(index) + ".00"
        assert pending["collection_revision"] == index * 2 + 1
        decision = dict(
            request_key=str(uuid4()), expected_collection_revision=index * 2 + 1,
            decision="VERIFICADO", note="Synthetic receipt counted independently",
            verified_evidence=True, acknowledge_refund_due=False,
        )
        call("POST", "/customer-collections/" + receipt["id"] + "/review", decision, 403)
        verified = review_call("POST", "/customer-collections/" + receipt["id"] + "/review", decision, 201)
        assert verified["review"]["reviewed_by"] == supervisor["id"]
        assert verified["status"] == "VERIFICADO_MANUALMENTE" and verified["bank_verified"] is False
        assert verified["paid_amount"] == actual and verified["paid_currency"] == currency
        assert review_call("POST", "/customer-collections/" + receipt["id"] + "/review", decision, 201) == verified
        # A new request key cannot reuse a verified receipt's source/reference.
        # On the final fully paid order either duplicate or exhausted amount
        # must still be rejected without adding a fifth receipt.
        duplicate = {**payload, "request_key": str(uuid4()),
                     "expected_collection_revision": (index + 1) * 2}
        call("POST", path, duplicate, 409)
        current = call("GET", path)
        assert current["collection_revision"] == (index + 1) * 2
        assert current["summary"]["verified_usd"] == str(index + 1) + ".00"
        assert current["summary"]["pending_usd"] == "0.00"
        assert len(current["collections"]) == index + 1
        assert sql("SELECT count(*) FROM customer_collections WHERE order_id='" + oid + "'") == str(index + 1)
        records.append(dict(method=method, currency=currency, usd="1.00", received=actual,
                            independent_review=True, same_key_replay=True,
                            duplicate_rejected=True, bank_verified=False))
        checks.append(name + ": exact pending receipt, cancellation without write, independent review and no duplicate credit")
    final = call("GET", path)
    assert final["summary"]["state"] == "COMPLETO" and final["summary"]["due_usd"] == "0.00"
    assert final["summary"]["verified_usd"] == "4.00"
    assert sum(item["paid_currency"] == "VES" for item in final["collections"]) == 3
    return dict(cases=records, screenshots=screens, checks=checks,
                verified_usd="4.00", synthetic_rate="1.50000000",
                bank_transfer_performed=False, human_acceptance=False)
