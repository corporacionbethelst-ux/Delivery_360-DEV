"""Production cancellation UI against a loopback-only synthetic API; one allowed PATCH."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright, expect

ORDER = {
    "id": "order-317", "external_id": "CANCEL-317", "status": "EN_RUTA",
    "priority": "NORMAL", "customer_name": "Synthetic 317",
    "delivery_address": "Synthetic destination", "created_at": "2026-12-01T12:00:00Z",
    "currency": "USD", "total": 0, "items": [],
    "assigned_rider_id": None, "rider_id": None, "delivery": None,
}
REASON = "Cliente solicita cancelar esta entrega"
KEY = "delivery360:order-cancel:v1:manager317:order-317"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--artifacts-dir", required=True, type=Path)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    state = {"read_status": 200, "role": "GERENTE", "cancelled": False}
    writes, unexpected, errors, reads, checks = [], [], [], [], []
    def passed(label):
        checks.append(label)
        print("passed: " + label, flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 1100}, locale="es-VE", service_workers="block")
        ctx.set_default_timeout(15000)
        ctx.add_cookies([{"name": "auth-token", "value": "cancel317", "url": base}])
        ctx.add_init_script("""if(!localStorage.getItem('cancel317-init')){
          localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','cancel317');
          localStorage.setItem('refresh_token','refresh317');localStorage.setItem('cancel317-init','yes');}""")
        ctx.route_web_socket("**/*", lambda socket: None)
        def intercept(route):
            request = route.request
            url = urlparse(request.url)
            path = url.path.removeprefix("/api/v1")
            business = url.path.startswith("/api/v1/") or url.netloc != urlparse(base).netloc
            headers = {"access-control-allow-origin": base, "access-control-allow-headers": "authorization,content-type", "access-control-allow-methods": "GET,PATCH,OPTIONS"}
            def reply(body, status=200):
                route.fulfill(status=status, json=body, headers=headers)
            if request.method == "OPTIONS":
                reply({}, 204)
            elif not business:
                route.continue_()
            elif request.method == "PATCH" and path == "/orders/order-317/cancel" and not writes:
                body = request.post_data_json
                assert body == {"reason": REASON}
                state["cancelled"] = True
                writes.append({"method": "PATCH", "path": path})
                # Simulate a committed command whose trustworthy acknowledgement was lost.
                reply({"detail": "private SQL credential"}, 503)
            elif request.method != "GET":
                unexpected.append({"method": request.method, "path": path})
                route.abort()
            elif path in ("/auth/me", "/users/me"):
                reply({"id": "manager317", "role": state["role"], "is_active": True, "email": "manager317@example.test", "first_name": "Manager", "last_name": "317", "created_at": "2026-12-01T00:00:00Z"})
            elif path == "/orders/page":
                query = parse_qs(url.query)
                row = {**ORDER, **({"status": "CANCELADO", "cancellation_reason": REASON} if state["cancelled"] else {})}
                rows = [] if query.get("search") else [row]
                reply({"items": rows, "total": len(rows), "limit": int(query["limit"][0]), "offset": int(query["offset"][0])})
            elif path == "/orders/order-317":
                reads.append(state["read_status"])
                reply({**ORDER, "status": "CANCELADO", "cancellation_reason": REASON} if state["read_status"] == 200 else {"detail": "private SQL credential"}, state["read_status"])
            elif "notifications" in path:
                reply({"items": [], "unread_count": 0})
            else:
                reply([])
        ctx.route("**/*", intercept)
        page = ctx.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base + "/manager/operations/orders", wait_until="domcontentloaded")
        # Measure final production layout, independently of opening transitions.
        page.add_style_tag(content="*,*::before,*::after{animation-duration:0s!important;transition-duration:0s!important;scroll-behavior:auto!important}")
        page.get_by_role("button", name="Cancelar orden CANCEL-317", exact=True).click()
        page.get_by_label("Motivo obligatorio (8 a 500 caracteres)").fill("  " + REASON + "  ")
        page.get_by_role("button", name="Confirmar", exact=True).click()
        modal = page.get_by_role("dialog", name="Cancelación por revisar", exact=True)
        expect(modal).to_contain_text("No se pudo confirmar el resultado")
        expect(modal).to_contain_text(REASON)
        expect(modal).not_to_contain_text("private SQL credential")
        assert len(writes) == 1 and not reads
        raw = page.evaluate("(key)=>sessionStorage.getItem(key)", KEY)
        assert set(json.loads(raw)) == {"nonce", "version"} and REASON not in raw
        passed("lost acknowledgement retains the draft and minimal evidence after one bounded cancellation")

        for width in (320, 390, 1440):
            page.set_viewport_size({"width": width, "height": 1100})
            expect(modal).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            box = modal.bounding_box()
            assert box and box["x"] >= 0 and box["x"] + box["width"] <= width + 1, {"viewport": width, "dialog": box}
            assert abs(box["x"] + box["width"]/2 - width/2) < 2, {"viewport": width, "dialog": box}
            for button in modal.get_by_role("button").all():
                button.scroll_into_view_if_needed()
                button.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                button.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);if(!(e.disabled||t===e||e.contains(t)))throw Error('Obstructed cancellation control');}")
            page.screenshot(path=str(args.artifacts_dir / ("cancel-" + str(width) + ".png")), animations="disabled")
        passed("central recovery dialog and controls fit 320/390/1440px without horizontal overflow")
        modal.get_by_role("button", name="Volver", exact=True).click()
        card = page.get_by_role("article", name="Orden CANCEL-317")
        expect(card.get_by_role("button", name="ENTREGADO", exact=True)).to_have_count(0)
        expect(card.get_by_role("button", name="FALLIDO", exact=True)).to_have_count(0)
        page.reload(wait_until="domcontentloaded")
        panel = page.get_by_role("region", name="Cancelaciones por revisar", exact=True)
        expect(panel).to_contain_text("order-317")
        assert len(writes) == 1 and not reads
        page.get_by_label("Buscar órdenes").fill("not-on-this-page")
        page.get_by_role("button", name="Consultar filtros", exact=True).click()
        expect(page.get_by_text("No se encontraron órdenes.", exact=True)).to_be_visible()
        expect(panel).to_be_visible()
        panel.get_by_role("button", name="Consultar orden", exact=True).click()
        expect(modal).to_be_visible()
        expect(modal).not_to_contain_text(REASON)
        retirement = modal.get_by_role("button", name="Retirar recordatorio tras revisar", exact=True)
        expect(retirement).to_be_disabled()
        state["read_status"] = 503
        modal.get_by_role("button", name="Consultar estado actual", exact=True).click()
        expect(modal).to_contain_text("No se pudo verificar la consulta.")
        expect(retirement).to_be_disabled()
        assert page.evaluate("(key)=>sessionStorage.getItem(key)", KEY) == raw
        state["read_status"] = 200
        modal.get_by_role("button", name="Consultar estado actual", exact=True).click()
        expect(modal.get_by_role("region", name="Versión de cancelación consultada")).to_contain_text("Estado consultado: CANCELADO")
        assert page.evaluate("(key)=>sessionStorage.getItem(key)", KEY) == raw
        retirement.click()
        confirmation = page.get_by_role("dialog", name="Retirar recordatorio de cancelación", exact=True)
        expect(confirmation).to_contain_text("no prueba que fallara")
        expect(page.get_by_role("dialog")).to_have_count(1)
        confirmation.get_by_role("button", name="Ya revisé; retirar recordatorio", exact=True).click()
        expect(confirmation).to_have_count(0)
        assert page.evaluate("(key)=>sessionStorage.getItem(key)", KEY) is None
        assert len(writes) == 1 and reads == [503, 200]
        passed("reload and filtered pages preserve recovery; failed GET cannot retire evidence, successful GET still needs explicit confirmation")

        page.evaluate("(key)=>sessionStorage.setItem(key,JSON.stringify({version:1,nonce:'a'.repeat(32)}))", KEY)
        page.reload(wait_until="domcontentloaded")
        expect(panel).to_be_visible()
        panel.get_by_role("button", name="Consultar orden", exact=True).click()
        state["read_status"] = 403
        modal.get_by_role("button", name="Consultar estado actual", exact=True).click()
        denied = page.get_by_role("dialog", name="Revisa la consulta de órdenes", exact=True)
        expect(denied).to_contain_text("datos privados se retiraron")
        expect(page.get_by_role("article", include_hidden=True)).to_have_count(0)
        expect(page.get_by_text(REASON, exact=True)).to_have_count(0)
        expect(denied).not_to_contain_text("private SQL")
        assert page.evaluate("(key)=>sessionStorage.getItem(key)", KEY) is not None
        passed("denied recovery GET retires private catalogue and review state while preserving the unresolved marker")
        assert len(writes) == 1 and not unexpected and not errors
        passed("one explicitly permitted synthetic PATCH; no replay, unexpected writes or JavaScript exceptions")
        (args.artifacts_dir / "results.json").write_text(json.dumps({"synthetic_api": True, "actual_production_page": True, "checks": checks, "writes": writes, "recovery_reads": reads, "unexpected_writes": unexpected, "page_errors": errors, "widths": [320, 390, 1440]}, indent=2))
        browser.close()

if __name__ == "__main__":
    main()
