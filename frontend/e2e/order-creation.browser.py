"""Actual production creation UI; every business response is explicitly simulated."""

import argparse, json, re
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

OID = "00000000-0000-4000-8000-000000000144"
OWNER = "00000000-0000-4000-8000-000000000145"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:3072")
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    a = p.parse_args()
    base = a.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    state = {"status": 503, "role": "GERENTE", "key": None, "receipt_status": 404}
    receipt_reads = []
    writes = []
    rejected = []
    errors = []
    checks = []

    def passed(t):
        checks.append(t)
        print("passed: " + t, flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        ctx = browser.new_context(
            viewport={"width": 1440, "height": 1000},
            timezone_id="America/Caracas",
            service_workers="block",
        )
        ctx.set_default_timeout(15000)
        ctx.add_cookies(
            [{"name": "auth-token", "value": "synthetic-creation144", "url": base}]
        )
        ctx.add_init_script(
            "if(!localStorage.getItem('creation144-init')){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic-creation144');localStorage.setItem('refresh_token','synthetic-refresh144');localStorage.setItem('creation144-init','yes');}"
        )
        ctx.route_web_socket("**/*", lambda socket: None)

        def intercept(route):
            req = route.request
            u = urlparse(req.url)
            path = u.path.removeprefix("/api/v1")
            business = (
                u.path.startswith("/api/v1/") or u.netloc != urlparse(base).netloc
            )
            headers = {
                "access-control-allow-origin": base,
                "access-control-allow-headers": "authorization,content-type",
                "access-control-allow-methods": "GET,POST,OPTIONS",
            }

            def reply(body, status=200):
                route.fulfill(status=status, json=body, headers=headers)

            if req.method == "OPTIONS":
                reply({}, 204)
            elif not business:
                route.continue_()
            elif (
                req.method == "POST"
                and path.startswith("/orders/creation-requests/")
                and state["role"] in ("GERENTE", "SUPERADMIN", "OPERADOR")
            ):
                payload = req.post_data_json
                assert (
                    payload["subtotal"] == "0.30"
                    and payload["delivery_fee"] == "0.20"
                    and payload["total"] == "0.50"
                )
                assert "nonce" not in payload
                writes.append(
                    {"method": "POST", "path": path, "status": state["status"]}
                )
                if state["status"] != 201:
                    reply(
                        {"detail": "SELECT private_password; Bearer secret"},
                        state["status"],
                    )
                    return
                state["key"] = path.rsplit("/", 1)[1]
                reply(
                    {
                        "version": 1,
                        "actor_id": OWNER,
                        "request_key": state["key"],
                        "order_id": OID,
                        "created_at": "2026-12-01T00:00:00Z",
                        "pricing": {
                            "version": 1,
                            "revision": 1,
                            "currency": "USD",
                            "subtotal": "0.30",
                            "delivery_fee": "0.20",
                            "total": "0.50",
                        },
                    },
                    201,
                )
            elif req.method == "GET" and path.startswith("/orders/creation-requests/"):
                receipt_reads.append(path)
                if state["receipt_status"] != 200:
                    reply({"detail": "not available"}, state["receipt_status"])
                else:
                    reply(
                        {
                            "version": 1,
                            "actor_id": OWNER,
                            "request_key": path.rsplit("/", 1)[1],
                            "order_id": OID,
                            "created_at": "2026-12-01T00:00:00Z",
                            "pricing": {
                                "version": 1,
                                "revision": 1,
                                "currency": "USD",
                                "subtotal": "0.30",
                                "delivery_fee": "0.20",
                                "total": "0.50",
                            },
                        }
                    )
            elif req.method != "GET":
                rejected.append({"method": req.method, "path": path})
                route.abort()
            elif path in ("/auth/me", "/users/me"):
                reply(
                    {
                        "id": OWNER,
                        "role": state["role"],
                        "is_active": True,
                        "email": "creation144@example.test",
                        "first_name": "Prueba",
                        "last_name": "144",
                        "created_at": "2026-11-01T00:00:00Z",
                    }
                )
            elif "notifications" in path:
                reply({"items": [], "unread_count": 0})
            else:
                reply([])

        ctx.route("**/*", intercept)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))

        def fill():
            for placeholder, value in [
                ("Ej: Juan Pérez", "Cliente 144"),
                ("Nombre y teléfono", "Contacto 144"),
                ("Calle, Número, Local", "Origen 144"),
                ("Calle, Número, Apartamento", "Destino 144"),
                ("Nombre del producto", "Producto exacto"),
            ]:
                page.get_by_placeholder(placeholder, exact=True).fill(value)
            n = page.get_by_role("spinbutton")
            for i, v in enumerate(["3", "0.10", "0.20"]):
                n.nth(i).fill(v)

        def proposal():
            page.get_by_role("button", name="Crear Orden", exact=True).click()
            d = page.get_by_role("dialog", name="Confirmar nueva orden", exact=True)
            expect(d).to_contain_text("USD 0,50")
            return d

        def closed_error():
            d = page.get_by_role(
                "dialog", name="Revisa la creación de la orden", exact=True
            )
            expect(d).to_be_visible()
            expect(d).not_to_contain_text("password")
            expect(d).not_to_contain_text("Bearer")
            d.get_by_role("button", name="Cerrar", exact=True).click()

        def marker():
            return page.evaluate(
                "Object.keys(sessionStorage).filter(k=>k.startsWith('delivery360-order-creation-review-v1:')).map(k=>sessionStorage.getItem(k))"
            )

        page.goto(
            base + "/manager/operations/orders/new", wait_until="domcontentloaded"
        )
        fill()
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            page.wait_for_function(
                "document.querySelector('aside').getBoundingClientRect().right<=1"
            )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            d = proposal()
            d.screenshot(
                path=str(a.artifacts_dir / f"creation-confirmation-{width}.png"),
                animations="disabled",
            )
            assert d.evaluate(
                "e=>{const r=e.getBoundingClientRect();return r.x>=0&&r.right<=innerWidth+1&&r.y>=0&&r.bottom<=innerHeight+1}"
            )
            d.get_by_role("button", name="Volver al formulario", exact=True).click()
        from collection_method_matrix import dialog_geometry
        for width, height in ((844, 390), (568, 320)):
            page.set_viewport_size(dict(width=width, height=height))
            d = proposal()
            dialog_geometry(page, d, d.get_by_role("button", name="Volver al formulario", exact=True))
            page.screenshot(path=str(a.artifacts_dir / f"creation-confirmation-landscape-{width}x{height}.png"), animations="disabled")
            d.get_by_role("button", name="Volver al formulario", exact=True).click()
        page.set_viewport_size(dict(width=390, height=844))
        assert not writes and not marker()
        passed(
            "exact-price confirmation fits portrait and landscape; cancellation sends nothing and preserves the colorful form"
        )
        proposal().get_by_role(
            "button", name="Confirmar y crear orden", exact=True
        ).click()
        closed_error()
        assert len(writes) == 1 and len(marker()) == 1
        stored = json.loads(marker()[0])
        assert (
            set(stored) == {"version", "owner", "request_key"}
            and stored["owner"] == OWNER
        )
        assert "Cliente" not in marker()[0] and "0.50" not in marker()[0]
        page.screenshot(
            path=str(a.artifacts_dir / "creation-pending-390.png"),
            animations="disabled",
        )
        passed(
            "simulated lost result retains only an account-bound reminder and never exposes the raw response"
        )
        page.reload(wait_until="domcontentloaded")
        expect(
            page.get_by_role(
                "region", name="Revisión de creación pendiente", exact=True
            )
        ).to_be_visible()
        expect(
            page.get_by_role("button", name="Crear Orden", exact=True)
        ).to_be_disabled()
        assert len(writes) == 1
        passed(
            "reload preserves the uncertain-result block without replaying the POST or storing customer data"
        )
        page.get_by_role(
            "button", name="Cerrar recordatorio tras revisar", exact=True
        ).click()
        d = page.get_by_role("dialog", name="Cerrar recordatorio local", exact=True)
        close = d.get_by_role(
            "button", name="Cerrar recordatorio y vaciar formulario", exact=True
        )
        expect(close).to_be_disabled()
        d.get_by_role("checkbox").check()
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            d.screenshot(
                path=str(a.artifacts_dir / f"creation-close-{width}.png"),
                animations="disabled",
            )
            assert d.evaluate(
                "e=>{const r=e.getBoundingClientRect();return r.x>=0&&r.right<=innerWidth+1&&r.y>=0&&r.bottom<=innerHeight+1}"
            )
        close.click()
        expect(page.get_by_placeholder("Ej: Juan Pérez", exact=True)).to_have_value("")
        assert not marker() and len(writes) == 1
        passed(
            "closing a local reminder requires explicit review, clears the old form and sends no business request"
        )
        state["status"] = 422
        fill()
        proposal().get_by_role(
            "button", name="Confirmar y crear orden", exact=True
        ).click()
        closed_error()
        assert len(marker()) == 1 and len(writes) == 2
        expect(page.get_by_placeholder("Ej: Juan Pérez", exact=True)).to_have_value(
            "Cliente 144"
        )
        page.get_by_role("button", name="Consultar comprobante", exact=True).click()
        closed_error()
        assert len(writes) == 2 and len(marker()) == 1 and len(receipt_reads) == 1
        page.get_by_role(
            "button", name="Cerrar recordatorio tras revisar", exact=True
        ).click()
        d = page.get_by_role("dialog", name="Cerrar recordatorio local", exact=True)
        d.get_by_role("checkbox").check()
        d.get_by_role(
            "button", name="Cerrar recordatorio y vaciar formulario", exact=True
        ).click()
        fill()
        passed(
            "rejected POST and unavailable GET retain the key until explicit manual review; GET never resends"
        )
        state["status"] = 201
        proposal().get_by_role(
            "button", name="Confirmar y crear orden", exact=True
        ).click()
        region = page.get_by_role(
            "region", name="Creación confirmada de orden", exact=True
        )
        expect(region).to_contain_text(OID)
        expect(region).to_contain_text("USD 0,50")
        region.scroll_into_view_if_needed()
        page.wait_for_timeout(1700)
        assert (
            page.url == base + "/manager/operations/orders/new"
            and len(marker()) == 1
            and len(writes) == 3
        )
        page.screenshot(
            path=str(a.artifacts_dir / "creation-success-390.png"),
            animations="disabled",
        )
        expect(
            page.locator("[data-sonner-toast]").filter(
                has_text="Orden creada y precio original confirmado."
            )
        ).to_be_visible()
        state["receipt_status"] = 200
        page.reload(wait_until="domcontentloaded")
        page.get_by_role("button", name="Consultar comprobante", exact=True).click()
        expect(
            page.get_by_role("region", name="Creación confirmada de orden", exact=True)
        ).to_contain_text(OID)
        assert len(writes) == 3 and len(receipt_reads) == 2 and len(marker()) == 1
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            page.get_by_role(
                "region", name="Creación confirmada de orden", exact=True
            ).scroll_into_view_if_needed()
            page.screenshot(
                path=str(a.artifacts_dir / f"creation-recovered-{width}.png"),
                animations="disabled",
            )
        page.get_by_role("button", name="Preparar otra orden", exact=True).click()
        expect(page.get_by_placeholder("Ej: Juan Pérez", exact=True)).to_have_value("")
        assert len(writes) == 3
        passed(
            "validated success shows the server identity and exact price with a bottom-right notice; no timer redirect or second POST"
        )
        state["role"] = "OPERADOR"
        page.goto(
            base + "/manager/operations/orders/new", wait_until="domcontentloaded"
        )
        fill()
        proposal().get_by_role(
            "button", name="Volver al formulario", exact=True
        ).click()
        assert len(writes) == 3
        passed(
            "operator retains its existing creation access without an unconfirmed request"
        )
        for role in ("CLIENTE", "AUDITOR"):
            state["role"] = role
            page.goto(
                base + "/manager/operations/orders/new", wait_until="domcontentloaded"
            )
            page.wait_for_url(re.compile(r"/(?:access-unavailable|login)$"))
            expect(
                page.get_by_role("form", name="Crear nueva orden", exact=True)
            ).to_have_count(0)
            assert len(writes) == 3
            passed(
                role
                + " cannot mount the manager creation form or create a business request"
            )
        assert not rejected and not errors
        passed(
            "only three explicitly simulated POSTs occurred; no real backend, external traffic or JavaScript errors"
        )
        (a.artifacts_dir / "results.json").write_text(
            json.dumps(
                {
                    "synthetic_api": True,
                    "actual_production_page": True,
                    "checks": checks,
                    "writes": writes,
                    "receipt_reads": receipt_reads,
                    "rejected_mutations": rejected,
                    "page_errors": errors,
                    "mobile_widths": [320, 390],
                    "landscape_viewports": [[844, 390], [568, 320]],
                },
                indent=2,
            )
        )
        browser.close()


if __name__ == "__main__":
    main()
