"""Staff assignment route, shared recovery and catalogue fences on a synthetic loopback API."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright, expect

ORDER = {"id": "order-318", "external_id": "ASSIGN-318", "status": "PENDIENTE", "priority": "NORMAL",
         "customer_name": "Synthetic customer", "delivery_address": "Synthetic destination", "pickup_lat": 0, "pickup_lng": 0,
         "created_at": "2026-12-01T12:00:00Z", "items": [], "currency": "USD", "total": 0,
         "assigned_rider_id": None, "rider_id": None, "delivery": None}
KEY = "delivery360-manager-assignment-v1:staff318:order-318"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--operator-entry", action="store_true")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--artifacts-dir", required=True, type=Path)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    state = {"assigned": False, "read_status": 200}
    writes, unexpected, errors, checks, reads = [], [], [], [], []
    def row():
        return {**ORDER, **({"status": "ASIGNADO", "assigned_rider_id": "r", "rider_id": "r", "assigned_rider": {"id": "r", "first_name": "Ana"},
                "delivery": {"id": "d", "order_id": ORDER["id"], "rider_id": "r", "status": "INICIADA"}} if state["assigned"] else {})}
    def passed(label):
        checks.append(label)
        print("passed: " + label, flush=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 1100}, locale="es-VE", service_workers="block")
        ctx.set_default_timeout(15000)
        ctx.add_cookies([{"name": "auth-token", "value": "staff318-token", "url": base}])
        ctx.add_init_script("""if(!localStorage.getItem('staff318-init')){
          localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','staff318-token');
          localStorage.setItem('refresh_token','staff318-refresh');localStorage.setItem('staff318-init','yes');}""")
        ctx.route_web_socket("**/*", lambda socket: None)
        def intercept(route):
            req, u = route.request, urlparse(route.request.url)
            path = u.path.removeprefix("/api/v1")
            business = u.path.startswith("/api/v1/") or u.netloc != urlparse(base).netloc
            headers = {"access-control-allow-origin": base, "access-control-allow-headers": "authorization,content-type", "access-control-allow-methods": "GET,PATCH,POST,OPTIONS"}
            def reply(body, status=200):
                route.fulfill(status=status, json=body, headers=headers)
            if req.method == "OPTIONS":
                reply({}, 204)
            elif not business:
                route.continue_()
            elif req.method == "PATCH" and path == "/orders/order-318/assign" and not writes:
                assert req.post_data_json == {"rider_id": "r"}
                writes.append({"method": "PATCH", "path": path})
                state["assigned"] = True
                reply({"detail": "private SQL detail"}, 503)
            elif req.method == "POST" and path == "/orders/order-318/assign-auto" and len(writes) == 1:
                writes.append({"method": "POST", "path": path})
                state["assigned"] = True
                reply({"order_id": ORDER["id"], "message": "Asignación confirmada", "assigned_rider": {"id": "r", "name": "Ana", "distance_km": 0}, "other_candidates": 0})
            elif req.method != "GET":
                unexpected.append({"method": req.method, "path": path})
                route.abort()
            elif path in ("/auth/me", "/users/me"):
                reply({"id": "staff318", "role": "OPERADOR", "is_active": True, "email": "staff318@example.test", "first_name": "Staff", "last_name": "318", "created_at": "2026-12-01T00:00:00Z"})
            elif path == "/orders/page":
                q = parse_qs(u.query)
                items = [] if q.get("search") else [row()]
                reply({"items": items, "total": len(items), "offset": int(q["offset"][0]), "limit": int(q["limit"][0])})
            elif path == "/orders/order-318":
                reads.append(state["read_status"])
                reply(row() if state["read_status"] == 200 else {"detail": "private SQL detail"}, state["read_status"])
            elif path == "/riders":
                reply([{"id": "r", "user_id": "r-user", "status": "ACTIVO", "first_name": "Ana", "last_name": "Synthetic", "is_online": True}])
            elif "notifications" in path:
                reply({"items": [], "unread_count": 0})
            else:
                reply([])
        ctx.route("**/*", intercept)
        page = ctx.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        catalog = base + ("/operator/orders" if args.operator_entry else "/manager/operations/orders")
        assignment = base + "/manager/operations/orders/order-318/assignment"
        page.goto(catalog, wait_until="domcontentloaded")
        page.get_by_role("button", name="Asignar orden ASSIGN-318" if args.operator_entry else "Asignar", exact=True).click()
        page.wait_for_url(assignment)
        if args.operator_entry:
            expect(page.get_by_role("combobox", name="Seleccionar Repartidor", exact=True)).to_be_visible()
            assert not writes
            page.goto(catalog, wait_until="domcontentloaded")
            page.get_by_role("button", name="Ver detalle ASSIGN-318", exact=True).click()
            page.wait_for_url(base + "/operator/orders/order-318")
            expect(page.get_by_role("region", name="Orden consultada", exact=True)).to_contain_text("ASSIGN-318")
            page.get_by_role("button", name="Gestionar asignación", exact=True).click()
            page.wait_for_url(assignment)
            passed("natural operator catalogue and detail both open the verified assignment route without a business write")
        select = page.get_by_role("combobox", name="Seleccionar Repartidor", exact=True)
        expect(select).to_be_visible()
        assert not writes
        select.select_option("r")
        page.get_by_role("button", name="Revisar asignación", exact=True).click()
        modal = page.get_by_role("dialog", name="Confirmar asignación", exact=True)
        expect(modal).to_contain_text("ASSIGN-318")
        expect(page.get_by_role("link", name="Editar Orden", exact=True)).to_have_count(0)
        page.add_style_tag(content="*,*::before,*::after{animation-duration:0s!important;transition-duration:0s!important;scroll-behavior:auto!important}")
        for width in (320, 390, 1440):
            page.set_viewport_size({"width": width, "height": 1100})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            box = modal.bounding_box()
            assert box and box["x"] >= 0 and box["x"]+box["width"] <= width+1, {"width": width, "box": box}
            assert abs(box["x"]+box["width"]/2-width/2) < 2
            for button in modal.get_by_role("button").all():
                button.scroll_into_view_if_needed()
                button.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);if(!(e.disabled||t===e||e.contains(t)))throw Error('Obstructed assignment control');}")
            page.screenshot(path=str(args.artifacts_dir / ("assignment-" + str(width) + ".png")), animations="disabled")
        passed("operator uses the verified staff route and central confirmation fits 320/390/1440px before any write")
        n = len(reads)
        modal.get_by_role("button", name="Confirmar asignación", exact=True).click()
        error = page.get_by_role("dialog", name="Revisa la asignación", exact=True)
        expect(error).to_contain_text("La orden puede haberse asignado")
        expect(error).not_to_contain_text("private SQL")
        error.get_by_role("button", name="Cerrar", exact=True).click()
        assert len(writes) == 1 and len(reads) == n
        raw = page.evaluate("(key)=>sessionStorage.getItem(key)", KEY)
        assert raw and json.loads(raw)["rider"] == "r"
        page.reload(wait_until="domcontentloaded")
        pending = page.get_by_role("region", name="Asignación pendiente de revisión", exact=True)
        expect(pending).to_be_visible()
        expect(pending.get_by_role("button", name="Cerrar recordatorio tras revisar", exact=True)).to_be_disabled()
        assert len(writes) == 1
        passed("one manual PATCH preserves the existing shared reminder after a committed lost response and survives reload without replay")
        page.goto(catalog, wait_until="domcontentloaded")
        notice = page.get_by_role("region", name="Asignaciones por revisar", exact=True)
        expect(notice).to_contain_text(ORDER["id"])
        expect(page.get_by_role("button", name="Reasignar", exact=True)).to_have_count(0)
        expect(page.get_by_role("button", name="RECOLECTADO", exact=True)).to_have_count(0)
        page.get_by_label("Búsqueda en el servidor" if args.operator_entry else "Buscar órdenes", exact=True).fill("absent")
        page.get_by_role("button", name="Consultar filtros", exact=True).click()
        expect(page.get_by_text("No se encontraron órdenes" if args.operator_entry else "No se encontraron órdenes.", exact=True)).to_be_visible()
        expect(notice).to_be_visible()
        notice.get_by_role("button", name="Revisar asignación", exact=True).click()
        page.wait_for_url(assignment)
        expect(pending).to_be_visible()
        state["read_status"] = 503
        pending.get_by_role("button", name="Consultar asignación actual", exact=True).click()
        read_error = page.get_by_role("dialog", name="Revisa la consulta de órdenes", exact=True)
        expect(read_error).to_be_visible()
        read_error.get_by_role("button", name="Cerrar", exact=True).click()
        expect(pending.get_by_role("button", name="Cerrar recordatorio tras revisar", exact=True)).to_be_disabled()
        assert page.evaluate("(key)=>sessionStorage.getItem(key)", KEY) == raw
        state["read_status"] = 200
        pending.get_by_role("button", name="Consultar asignación actual", exact=True).click()
        close = pending.get_by_role("button", name="Cerrar recordatorio tras revisar", exact=True)
        expect(close).to_be_enabled()
        close.click()
        retire = page.get_by_role("dialog", name="Cerrar recordatorio de asignación", exact=True)
        expect(retire).to_contain_text("no cancela una petición ya iniciada")
        retire.get_by_role("button", name="Ya revisé; cerrar recordatorio", exact=True).click()
        expect(retire).to_have_count(0)
        assert page.evaluate("(key)=>sessionStorage.getItem(key)", KEY) is None and len(writes) == 1
        passed("catalogue blocks pending-order commands across filters and recovers through explicit GET plus local confirmation")
        state["assigned"] = False
        page.goto(assignment, wait_until="domcontentloaded")
        expect(select).to_be_visible()
        page.get_by_role("button", name="Revisar asignación automática", exact=True).click()
        page.get_by_role("dialog", name="Confirmar asignación", exact=True).get_by_role("button", name="Confirmar asignación", exact=True).click()
        expect(page.get_by_role("region", name="Asignación consultada")).to_contain_text("Ana")
        expect(page.get_by_role("region", name="Asignación pendiente de revisión", exact=True)).to_have_count(0)
        assert page.evaluate("(key)=>sessionStorage.getItem(key)", KEY) is None
        assert [w["method"] for w in writes] == ["PATCH", "POST"]
        passed("one automatic selection is followed by a canonical GET before its reminder is retired")
        page.evaluate("sessionStorage.setItem('delivery360:order-cancel:v1:staff318:order-318',JSON.stringify({version:1,nonce:'a'.repeat(32)}))")
        page.reload(wait_until="domcontentloaded")
        expect(page.get_by_role("region", name="Cancelación pendiente antes de asignar", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Revisar reasignación", exact=True)).to_have_count(0)
        if args.operator_entry:
            page.goto(base + "/operator/orders/order-318", wait_until="domcontentloaded")
            expect(page.get_by_role("region", name="Acceso a asignación de la orden", exact=True)).to_contain_text("cancelación pendiente de revisión")
            expect(page.get_by_role("button", name="Gestionar asignación", exact=True)).to_have_count(0)
        assert len(writes) == 2 and not unexpected and not errors
        passed("cancellation reminders also fence the shared assignment flow; two permitted synthetic writes, zero replay or JavaScript exceptions")
        (args.artifacts_dir / "results.json").write_text(json.dumps({"synthetic_api": True, "actual_production_pages": True, "operator_entry": args.operator_entry, "role": "OPERADOR", "checks": checks, "writes": writes, "unexpected_writes": unexpected, "page_errors": errors, "order_reads": reads, "widths": [320, 390, 1440]}, indent=2))
        browser.close()

if __name__ == "__main__":
    main()
