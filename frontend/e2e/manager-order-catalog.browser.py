"""Actual production catalog, synthetic bounded reads, zero business writes."""

import argparse, csv, io, json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright, expect


def fixture(i):
    price = {
        "version": 1,
        "currency": "USD",
        "revision": 3,
        "subtotal": "0.30",
        "delivery_fee": "0.01",
        "total": "0.31",
        "items": [{"quantity": "3", "unit_price": "0.10", "subtotal": "0.30"}],
    }
    return {
        "id": "order-" + str(i),
        "external_id": "CATALOG-" + str(i),
        "status": "EN_RECOLECCION" if i == 201 else "PENDIENTE",
        "priority": "NORMAL",
        "customer_name": "Client " + str(i),
        "delivery_address": "Destination " + str(i),
        "created_at": "2026-11-29T02:15:00",
        "currency": "USD",
        "subtotal": 0.30,
        "delivery_fee": 0.01,
        "total": 0.31,
        "total_amount": 0.31,
        "pricing": price,
        "assigned_rider_id": None,
        "rider_id": None,
        "delivery": None,
        "items": [],
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:3095")
    p.add_argument("--artifacts-dir", required=True, type=Path)
    p.add_argument("--chromium", default="/usr/bin/chromium")
    args = p.parse_args()
    base = args.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    rows = [fixture(i) for i in range(1, 202)]
    rows[0].update(pricing=None, total=98765, total_amount=98766, currency=None)
    rows[1].update(assigned_rider_id="rider-a", rider_id="rider-b")
    rows[2].update(
        subtotal=0,
        delivery_fee=0,
        total=0,
        total_amount=0,
        pricing={
            **rows[2]["pricing"],
            "subtotal": "0.00",
            "delivery_fee": "0.00",
            "total": "0.00",
            "items": [],
        },
    )
    state = {"status": 200, "rider_error": True}
    reads = []
    writes = []
    errors = []
    checks = []

    def passed(t):
        checks.append(t)
        print("passed: " + t, flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        ctx = browser.new_context(
            viewport={"width": 1440, "height": 1100},
            locale="es-VE",
            timezone_id="Asia/Tokyo",
            accept_downloads=True,
            service_workers="block",
        )
        ctx.set_default_timeout(15000)
        ctx.add_cookies([{"name": "auth-token", "value": "catalog141", "url": base}])
        ctx.add_init_script(
            "if(!localStorage.getItem('catalog141-init')){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','catalog141');localStorage.setItem('refresh_token','catalog141-refresh');localStorage.setItem('catalog141-init','yes');}"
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
                "access-control-allow-methods": "GET,OPTIONS",
            }

            def reply(value, status=200):
                route.fulfill(status=status, json=value, headers=headers)

            if req.method == "OPTIONS":
                reply({}, 204)
            elif not business:
                route.continue_()
            elif req.method != "GET":
                writes.append({"method": req.method, "path": path})
                route.abort()
            elif path in ("/auth/me", "/users/me"):
                reply(
                    {
                        "id": "manager141",
                        "role": "GERENTE",
                        "is_active": True,
                        "email": "manager141@example.test",
                        "first_name": "Manager",
                        "last_name": "141",
                        "created_at": "2026-11-01T00:00:00Z",
                    }
                )
            elif path == "/orders":
                q = parse_qs(u.query)
                offset = int(q["offset"][0])
                limit = int(q["limit"][0])
                reads.append(
                    {"offset": offset, "limit": limit, "status": state["status"]}
                )
                reply(
                    (
                        rows[offset : offset + limit]
                        if state["status"] == 200
                        else {"detail": "SELECT private_password FROM secret"}
                    ),
                    state["status"],
                )
            elif path == "/riders":
                reply(
                    {"detail": "SELECT rider_password"} if state["rider_error"] else [],
                    503 if state["rider_error"] else 200,
                )
            elif "notifications" in path:
                reply({"items": [], "unread_count": 0})
            else:
                reply([])

        ctx.route("**/*", intercept)
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base + "/manager/operations/orders", wait_until="domcontentloaded")
        scope = page.get_by_role(
            "region", name="Alcance de la consulta de órdenes", exact=True
        )
        expect(scope).to_contain_text("201 órdenes cargadas")
        expect(page.get_by_role("article")).to_have_count(20)
        assert [r["offset"] for r in reads] == [0, 100, 200]
        passed(
            "three bounded API pages produce 201 loaded rows and only 20 display cards despite a separate rider failure"
        )
        first = page.get_by_role("article", name="Orden CATALOG-1", exact=True)
        expect(first).to_contain_text("Precio no disponible")
        expect(first).not_to_contain_text("98765")
        expect(
            page.get_by_role("article", name="Orden CATALOG-3", exact=True)
        ).to_contain_text("USD 0,00")
        expect(first).to_contain_text("28/11/2026")
        expect(first).to_contain_text("22:15")
        passed(
            "legacy money remains unavailable, exact zero is preserved and Caracas dates are correct on a Tokyo device"
        )
        page.get_by_role("button", name="Siguiente", exact=True).click()
        expect(
            page.get_by_role("article", name="Orden CATALOG-21", exact=True)
        ).to_be_visible()
        assert len(reads) == 3
        search = page.get_by_role("textbox", name="Buscar órdenes", exact=True)
        search.fill("CATALOG-201")
        expect(page.get_by_role("article")).to_have_count(1)
        expect(page.get_by_role("button", name="Anterior", exact=True)).to_be_disabled()
        assert len(reads) == 3
        passed(
            "display navigation and full-loaded-result search reach rows beyond 100 without extra API calls"
        )
        search.fill("")
        page.get_by_role(
            "combobox", name="Estado de la orden", exact=True
        ).select_option("EN_RECOLECCION")
        expect(page.get_by_role("article")).to_have_count(1)
        expect(scope).to_contain_text("1 resultados filtrados")
        page.get_by_role(
            "combobox", name="Estado de la orden", exact=True
        ).select_option("ALL")
        with page.expect_download() as dl:
            page.get_by_role("button", name="Exportar", exact=True).click()
        path = args.artifacts_dir / "orders-exact.csv"
        dl.value.save_as(path)
        exported = list(
            csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig")))
        )
        assert (
            len(exported) == 201
            and exported[0]["Total_precio"] == ""
            and exported[0]["Estado_precio"] == "No disponible"
        )
        assert (
            exported[2]["Total_precio"] == "0.00"
            and exported[-1]["Total_precio"] == "0.31"
            and exported[-1]["Revision_precio"] == "3"
        )
        assert all(
            r["Zona_horaria"] == "America/Caracas" and "Total" not in r
            for r in exported
        )
        passed(
            "the actual CSV download contains all 201 filtered rows, exact decimal prices and revisions with explicit historical exclusions"
        )
        search.fill("CATALOG-2")
        bad = page.get_by_role("article", name="Orden CATALOG-2", exact=True)
        expect(bad).to_contain_text("Asignación por revisar")
        expect(bad.get_by_role("button")).to_have_count(1)
        bad.get_by_role("button", name="Ver", exact=True).click()
        modal = page.get_by_role("dialog", name="Revisión de asignación", exact=True)
        expect(modal).to_contain_text("rider-a")
        expect(modal).to_contain_text("rider-b")
        modal.get_by_role("button", name="Cerrar revisión", exact=True).click()
        search.fill("")
        passed(
            "conflicting assignment references remain visible in review while their business actions stay blocked"
        )
        nav = page.get_by_role(
            "navigation", name="Páginas de órdenes cargadas", exact=True
        )
        for width in (390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            page.wait_for_function(
                "document.querySelector('aside').getBoundingClientRect().right<=1"
            )
            for control in nav.locator("button,select").all():
                control.evaluate(
                    "e=>e.scrollIntoView({block:'center',behavior:'instant'})"
                )
                try:
                    page.wait_for_function(
                        "e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&r.top>=64&&r.bottom<=innerHeight&&(e.disabled||t===e||e.contains(t));}",
                        arg=control.element_handle(),
                    )
                except Exception:
                    page.screenshot(
                        path=str(
                            args.artifacts_dir / ("hit-failure-" + str(width) + ".png")
                        ),
                        animations="disabled",
                    )
                    print(
                        control.evaluate(
                            "e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return {text:e.textContent,rect:r.toJSON(),hit:t?.outerHTML};}"
                        ),
                        flush=True,
                    )
                    raise
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            nav.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
            page.screenshot(
                path=str(args.artifacts_dir / ("catalog-" + str(width) + ".png")),
                animations="disabled",
            )
        passed(
            "catalog navigation and page-size controls remain visible and unobstructed at 320/390px"
        )
        state["status"] = 503
        page.get_by_role("button", name="Actualizar", exact=True).click()
        modal = page.get_by_role(
            "dialog", name="Revisa la consulta de órdenes", exact=True
        )
        expect(modal).to_be_visible()
        expect(modal).not_to_contain_text("password")
        page.screenshot(
            path=str(args.artifacts_dir / "error-320.png"), animations="disabled"
        )
        modal.get_by_role("button", name="Cerrar", exact=True).click()
        expect(page.get_by_role("article")).to_have_count(20)
        expect(page.get_by_role("button", name="Exportar", exact=True)).to_be_disabled()
        state["status"] = 403
        page.get_by_role("button", name="Reintentar", exact=True).click()
        expect(modal).to_contain_text("datos privados se retiraron")
        modal.get_by_role("button", name="Cerrar", exact=True).click()
        expect(page.get_by_role("article")).to_have_count(0)
        expect(scope).to_have_count(0)
        state["status"] = 200
        state["rider_error"] = False
        page.get_by_role("button", name="Reintentar", exact=True).click()
        expect(scope).to_contain_text("201 órdenes cargadas")
        passed(
            "transient reads preserve labeled stale cards, denied reads retire private data and explicit GET restores access without exposing raw server bodies"
        )
        assert not writes and not errors
        passed("zero business writes, external traffic or JavaScript exceptions")
        (args.artifacts_dir / "results.json").write_text(
            json.dumps(
                {
                    "synthetic_api": True,
                    "actual_production_pages": True,
                    "device_timezone": "Asia/Tokyo",
                    "checks": checks,
                    "reads": reads,
                    "writes": writes,
                    "page_errors": errors,
                    "csv_rows": 201,
                    "mobile_widths": [320, 390],
                },
                indent=2,
            )
        )
        browser.close()


if __name__ == "__main__":
    main()
