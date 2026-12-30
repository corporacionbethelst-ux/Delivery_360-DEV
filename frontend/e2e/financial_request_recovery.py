"""Check retained financial references using GETs and explicit local retirement."""

import json
from playwright.sync_api import expect


def pending_reference(page, owner, order, domain):
    key = "delivery360-financial-request-v1:" + domain + ":" + owner + ":" + order
    raw = page.evaluate("key=>sessionStorage.getItem(key)", key)
    assert isinstance(raw, str) and len(raw) <= 2048
    value = json.loads(raw)
    assert set(value) == {
        "version", "owner", "order", "domain", "kind", "key", "target",
        "action", "revision",
    }
    assert value["owner"] == owner and value["order"] == order
    assert value["domain"] == domain and value["version"] == 1
    return key, raw


def financial_snapshot(sql):
    return {
        table: sql(
            "SELECT count(*)::text||':'||md5(coalesce(string_agg("
            "to_jsonb(t)::text,'' ORDER BY to_jsonb(t)::text),'')) FROM "
            + table + " t"
        )
        for table in (
            "customer_collections", "customer_collection_reviews", "customer_refunds",
            "customer_refund_events", "orders", "audit_logs",
        )
    }


def exercise_retained_recovery(page, key, raw, record_id, out, sql, tag):
    """A copied warning may outlive an acknowledged reply; it cannot replay it."""
    intent = json.loads(raw)
    name = "cobro" if intent["domain"] == "collections" else "devolución"
    before = financial_snapshot(sql)
    writes = []

    def track(request):
        if "/api/v1/" in request.url and request.method not in ("GET", "OPTIONS"):
            writes.append(request.method)

    original_viewport = page.viewport_size
    page.on("request", track)
    try:
        assert page.evaluate("key=>sessionStorage.getItem(key)", key) is None
        # Restore only the actual pre-ack identifier copy, never a monetary body.
        page.evaluate("v=>sessionStorage.setItem(v.key,v.raw)", {"key": key, "raw": raw})
        page.reload(wait_until="domcontentloaded")
        notice = page.get_by_role("region", name="Recuperación de " + name, exact=True)
        expect(notice).to_be_visible(timeout=30000)
        assert page.evaluate("key=>sessionStorage.getItem(key)", key) == raw
        with page.expect_response(
            lambda response: "/api/v1/financial-requests/orders/" in response.url
            and response.request.method == "GET"
        ) as located:
            notice.get_by_role(
                "button", name="Consultar solicitud original de " + name, exact=True
            ).click()
        response = located.value
        assert response.status == 200 and response.headers["cache-control"] == "no-store"
        found = response.json()
        assert found["request_key"] == intent["key"]
        assert found["actor_id"] == intent["owner"] and found["order_id"] == intent["order"]
        assert found["kind"] == intent["kind"] and found["record_id"] == record_id
        assert found["action"] == intent["action"] and found["revision"] == intent["revision"]
        expect(notice).to_contain_text("Referencia original localizada")
        expect(notice).to_contain_text(record_id)
        assert page.evaluate("key=>sessionStorage.getItem(key)", key) == raw
        for width, height in ((320, 844), (390, 844), (844, 390)):
            page.set_viewport_size({"width": width, "height": height})
            if width < 768:
                page.wait_for_function(
                    "document.querySelector('aside').getBoundingClientRect().right<=1"
                )
            for label in (
                "Consultar solicitud original de ", "Consultar estado actual de ",
                "Verificar aviso de ", "Revisar retiro del aviso de ",
            ):
                control = notice.get_by_role("button", name=label + name, exact=True)
                control.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
                page.wait_for_function(
                    "el=>{const r=el.getBoundingClientRect(),h=document.elementFromPoint("
                    "r.x+r.width/2,r.y+r.height/2);return r.left>=0&&r.right<=innerWidth+1"
                    "&&(h===el||el.contains(h));}", arg=control.element_handle(),
                )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            notice.screenshot(path=str(out / (tag + "-" + str(width) + ".png")))
        notice.get_by_role(
            "button", name="Revisar retiro del aviso de " + name, exact=True
        ).click()
        modal = page.get_by_role("dialog", name="Retirar aviso de " + name, exact=True)
        expect(modal).to_be_visible()
        expect(modal).to_contain_text("No cancela solicitudes iniciadas")
        bounds = modal.bounding_box()
        assert abs(bounds["x"] + bounds["width"] / 2 - 844 / 2) < 2
        modal.get_by_role(
            "button", name="He revisado; retirar aviso local", exact=True
        ).click()
        expect(notice).to_have_count(0)
        assert page.evaluate("key=>sessionStorage.getItem(key)", key) is None
        assert not writes and financial_snapshot(sql) == before
        return {
            "kind": intent["kind"], "original_record_id": record_id,
            "original_reference_separate_from_current_receipt": True,
            "business_writes": writes, "protected_tables_unchanged": 6,
            "viewports": [320, 390, "844x390"],
        }
    finally:
        page.remove_listener("request", track)
        if original_viewport:
            page.set_viewport_size(original_viewport)
