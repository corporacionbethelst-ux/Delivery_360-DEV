"""Actual production catalog, synthetic bounded reads, zero business writes."""

import argparse, csv, io, json, subprocess, sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from order_read_control_browser import exercise as exercise_read_control, exercise_wait as exercise_read_wait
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
    rows = [fixture(i) for i in range(1, 1028)]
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
            elif path in ("/orders/page", "/orders/export-snapshot"):
                q = parse_qs(u.query)
                complete = path.endswith("export-snapshot")
                offset, limit = (
                    (0, 1000) if complete else (int(q["offset"][0]), int(q["limit"][0]))
                )
                selected = rows
                if q.get("search"):
                    term = q["search"][0].lower()
                    selected = [
                        r
                        for r in selected
                        if any(
                            term in str(r.get(k, "")).lower()
                            for k in (
                                "id",
                                "external_id",
                                "customer_name",
                                "delivery_address",
                            )
                        )
                    ]
                if q.get("status"):
                    selected = [r for r in selected if r["status"] == q["status"][0]]
                status = state["status"]
                if status == 200 and complete and len(selected) > 1000:
                    status = 409
                reads.append(
                    {
                        "offset": offset,
                        "limit": limit,
                        "path": path,
                        "search": q.get("search", [""])[0],
                        "status": status,
                    }
                )
                body = {
                    "items": selected[offset : offset + limit],
                    "total": len(selected),
                    "offset": offset,
                    "limit": limit,
                }
                if complete:
                    body["scope"] = "complete_filtered_query"
                reply(
                    (
                        body
                        if status == 200
                        else {"detail": "SELECT private_password FROM secret"}
                    ),
                    status,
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
        expect(scope).to_contain_text("1027 órdenes en la consulta")
        expect(page.get_by_role("article")).to_have_count(20)
        assert len(reads) == 1 and reads[0]["offset"] == 0
        passed(
            "one server page renders 20 of 1027 orders despite a separate rider failure"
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
        page.get_by_role("button", name="Última", exact=True).click()
        expect(
            page.get_by_role("article", name="Orden CATALOG-1021", exact=True)
        ).to_be_visible()
        expect(page.get_by_role("article")).to_have_count(7)
        assert len(reads) == 2 and reads[-1]["offset"] == 1020
        with page.expect_download() as dl:
            page.get_by_role("button", name="Exportar página", exact=True).click()
        page_csv = args.artifacts_dir / "orders-last-page.csv"
        dl.value.save_as(page_csv)
        partial = list(
            csv.DictReader(io.StringIO(page_csv.read_text(encoding="utf-8-sig")))
        )
        assert len(partial) == 7 and all(
            r["Alcance"] == "Página consultada" and r["Total_consulta"] == "1027"
            for r in partial
        )
        assert len(reads) == 2
        passed(
            "server navigation reaches offset 1020 and page CSV explicitly labels its seven of 1027 rows"
        )
        page.get_by_role("button", name="Exportar consulta", exact=True).click()
        modal = page.get_by_role(
            "dialog", name="Revisa la consulta de órdenes", exact=True
        )
        expect(modal).to_contain_text("supera 1.000")
        expect(modal).not_to_contain_text("password")
        modal.get_by_role("button", name="Cerrar", exact=True).click()
        expect(page.get_by_role("article")).to_have_count(7)
        passed(
            "complete export above 1000 is refused without a partial file or lost current page"
        )
        search = page.get_by_role("textbox", name="Buscar órdenes", exact=True)
        before = len(reads)
        search.fill("CATALOG-201")
        expect(
            page.get_by_role("button", name="Exportar consulta", exact=True)
        ).to_be_disabled()
        assert len(reads) == before
        page.get_by_role("button", name="Consultar filtros", exact=True).click()
        expect(page.get_by_role("article")).to_have_count(1)
        expect(scope).to_contain_text("1 orden en la consulta")
        assert reads[-1]["offset"] == 0 and reads[-1]["search"] == "CATALOG-201"
        passed(
            "draft search causes no reads until explicit query, then searches server rows and resets offset"
        )
        search.fill("")
        page.get_by_role(
            "combobox", name="Estado de la orden", exact=True
        ).select_option("EN_RECOLECCION")
        page.get_by_role("button", name="Consultar filtros", exact=True).click()
        expect(scope).to_contain_text("1 orden en la consulta")
        with page.expect_download() as dl:
            page.get_by_role("button", name="Exportar consulta", exact=True).click()
        path = args.artifacts_dir / "orders-exact.csv"
        dl.value.save_as(path)
        exported = list(
            csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig")))
        )
        assert (
            len(exported) == 1
            and exported[0]["Total_precio"] == "0.31"
            and exported[0]["Revision_precio"] == "3"
        )
        assert (
            exported[0]["Alcance"] == "Consulta filtrada completa"
            and exported[0]["Total_consulta"] == "1"
        )
        assert (
            exported[0]["Zona_horaria"] == "America/Caracas"
            and "Total" not in exported[0]
        )
        passed(
            "one complete server read exports every filtered row with explicit scope and exact recorded price"
        )
        page.get_by_role(
            "combobox", name="Estado de la orden", exact=True
        ).select_option("ALL")
        search.fill("CATALOG-2")
        page.get_by_role("button", name="Consultar filtros", exact=True).click()
        bad = page.get_by_role("article", name="Orden CATALOG-2", exact=True)
        expect(bad).to_contain_text("Asignación por revisar")
        expect(bad.get_by_role("button")).to_have_count(1)
        bad.get_by_role("button", name="Ver", exact=True).click()
        modal = page.get_by_role("dialog", name="Revisión de asignación", exact=True)
        expect(modal).to_contain_text("rider-a")
        expect(modal).to_contain_text("rider-b")
        modal.get_by_role("button", name="Cerrar revisión", exact=True).click()
        search.fill("")
        page.get_by_role("button", name="Consultar filtros", exact=True).click()
        passed(
            "conflicting assignment references remain visible in review while their business actions stay blocked"
        )
        nav = page.get_by_role("navigation", name="Páginas de órdenes", exact=True)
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
        expect(
            page.get_by_role("button", name="Exportar consulta", exact=True)
        ).to_be_disabled()
        state["status"] = 403
        page.get_by_role("button", name="Reintentar", exact=True).click()
        expect(modal).to_contain_text("datos privados se retiraron")
        modal.get_by_role("button", name="Cerrar", exact=True).click()
        expect(page.get_by_role("article")).to_have_count(0)
        expect(scope).to_have_count(0)
        state["status"] = 200
        state["rider_error"] = False
        page.get_by_role("button", name="Reintentar", exact=True).click()
        expect(scope).to_contain_text("1027 órdenes en la consulta")
        passed(
            "transient reads preserve labeled stale cards, denied reads retire private data and explicit GET restores access without exposing raw server bodies"
        )
        checks.extend(exercise_read_control(page, base, "/manager/operations/orders", "/orders/page", args.artifacts_dir, "manager", export=True))
        checks.extend(exercise_read_wait(page, base, "/manager/operations/orders", "/orders/page", args.artifacts_dir, "manager", export=True))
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
                    "csv_rows": 1,
                    "page_csv_rows": 7,
                    "query_total": 1027,
                    "mobile_widths": [320, 390],
                },
                indent=2,
            )
        )
        browser.close()
    subprocess.run([sys.executable, str(Path(__file__).with_name("order-cancellation.browser.py")), "--base-url", base, "--chromium", args.chromium, "--artifacts-dir", str(args.artifacts_dir / "cancellation")], check=True)

    subprocess.run([sys.executable, str(Path(__file__).with_name("order-assignment-catalog.browser.py")), "--base-url", base, "--chromium", args.chromium, "--artifacts-dir", str(args.artifacts_dir / "assignment")], check=True)


if __name__ == "__main__":
    main()
