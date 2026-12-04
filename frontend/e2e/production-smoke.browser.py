"""Validate Next production routing and the Zod 4 form with synthetic API data."""

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright, expect
from rider_audit_fixture import money, envelope as exact_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.browser_layout import assert_order_controls, assert_notification_preview


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:3072")
    parser.add_argument("--artifacts-dir", default="/tmp/delivery360-production-smoke")
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    if urlparse(base).hostname not in ("localhost", "127.0.0.1"):
        raise ValueError("Only a local preview is allowed")
    artifacts = Path(args.artifacts_dir)
    artifacts.mkdir(parents=True, exist_ok=True)
    reads, writes, errors, checks = [], [], [], []
    active_role = ["GERENTE"]
    feedback_order = [False]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=args.chromium, headless=True, args=["--no-sandbox"]
        )
        geometry = browser.new_page(viewport={"width": 390, "height": 844})
        geometry.set_content("""
            <style>body{margin:0}main{overflow:hidden;width:390px}
            button,input,select{height:44px;width:110px;box-sizing:border-box}</style>
            <main><div role="group" aria-label="Acciones de órdenes">
            <button>Actualizar</button><button>Exportar consulta</button><button>Exportar página</button><button>Nueva Orden</button>
            </div><input aria-label="Buscar órdenes">
            <select aria-label="Estado de la orden"><option>Todos</option></select>
            <select aria-label="Repartidor asignado"><option>Todos</option></select></main>
        """)
        assert_order_controls(geometry)
        label = geometry.get_by_role("button", name="Exportar consulta", exact=True)
        label.evaluate("el => {el.style.whiteSpace='nowrap';el.style.fontSize='24px'}")
        try:
            assert_order_controls(geometry)
        except AssertionError:
            checks.append(
                "control_guard_rejects_text_overflow_inside_valid_button_bounds"
            )
        else:
            raise AssertionError("Overflowing button text was incorrectly accepted")
        label.evaluate("el => {el.style.whiteSpace='';el.style.fontSize=''}")
        assert_order_controls(geometry)
        geometry.get_by_role("group").evaluate(
            "el => {el.style.display='flex';el.style.width='900px';el.querySelectorAll('button').forEach(b=>b.style.flexShrink='0');el.lastElementChild.style.marginLeft='100px'}"
        )
        assert geometry.evaluate("document.documentElement.scrollWidth <= innerWidth")
        try:
            assert_order_controls(geometry)
        except AssertionError:
            checks.append(
                "control_guard_rejects_ancestor_clipping_without_global_overflow"
            )
        else:
            raise AssertionError("Clipped controls were incorrectly accepted")
        geometry.close()
        context = browser.new_context(
            viewport={"width": 1440, "height": 1000}, accept_downloads=True
        )
        context.set_default_timeout(15000)
        context.add_cookies(
            [{"name": "auth-token", "value": "synthetic-token", "url": base}]
        )
        context.add_init_script(
            """if (!localStorage.getItem('production-smoke-initialized')) {
          localStorage.setItem('app_version','1.2.1'); localStorage.setItem('access_token','synthetic-token');
          localStorage.setItem('refresh_token','synthetic-refresh'); localStorage.setItem('production-smoke-initialized','yes'); }"""
        )
        context.route_web_socket("**/*", lambda socket: None)

        def intercept(route):
            target = urlparse(route.request.url)
            path = target.path
            if path.startswith("/api/v1/") or target.netloc != urlparse(base).netloc:
                if route.request.method == "OPTIONS":
                    route.fulfill(
                        status=204,
                        headers={
                            "access-control-allow-origin": base,
                            "access-control-allow-headers": "authorization, content-type",
                            "access-control-allow-methods": "GET, OPTIONS",
                        },
                    )
                    return
                if route.request.method != "GET":
                    writes.append(path)
                    route.abort()
                    return
                reads.append(path)
                if path.endswith(("/auth/me", "/users/me")):
                    data = {
                        "id": "synthetic-user",
                        "email": "manager@example.test",
                        "role": active_role[0],
                        "is_active": True,
                        "first_name": "Prueba",
                        "last_name": "Local",
                        "created_at": "2026-11-01T00:00:00Z",
                    }
                elif path.endswith("/riders/audit/summary/exact"):
                    query = parse_qs(target.query)
                    data = {
                        "limit": int(query.get("limit", ["51"])[0]),
                        "offset": 0,
                        "total": 1,
                        "items": [
                            {
                                "money": money(),
                                "rider_id": "rider-local",
                                "user_id": "actual-user-local",
                                "full_name": "Prueba local",
                                "email": None,
                                "status": "ACTIVO",
                                "is_online": False,
                                "orders_assigned": 0,
                                "orders_delivered": 0,
                                "orders_active": 0,
                                "deliveries_total": 0,
                                "deliveries_completed": 0,
                                "deliveries_failed": 0,
                                "deliveries_in_progress": 0,
                                "sla_compliant": 0,
                                "sla_compliance_rate": 0,
                                "total_earned": 0,
                                "pending_payouts": 0,
                                "available_to_payout": 0,
                                "last_lat": 0,
                                "last_lng": 0,
                                "last_location_at": None,
                            }
                        ],
                    }
                    data = exact_envelope(data["items"], query)
                elif path.endswith("/notifications/inbox"):
                    data = {
                        "items": [
                            {
                                "id": "11111111-1111-4111-8111-111111111111",
                                "template_code": "payout_solicitado",
                                "channel": "IN_APP",
                                "status": "ENVIADO",
                                "title": "Solicitud de retiro creada",
                                "body": "La solicitud de retiro por 10.01 USD se registró.",
                                "created_at": "2026-11-22T12:00:00Z",
                                "read_at": None,
                            }
                        ],
                        "page": 1,
                        "size": 10,
                        "total": 1,
                        "pages": 1,
                        "unread_count": 1,
                    }
                elif path.endswith("/notifications/unread-count"):
                    data = {"unread_count": 1}
                elif path.endswith("/orders/my/page"):
                    query = parse_qs(target.query)
                    data = {
                        "items": [], "total": 0,
                        "limit": int(query.get("limit", ["20"])[0]),
                        "offset": int(query.get("offset", ["0"])[0]),
                        "owner_rider_id": "00000000-0000-4000-a000-000000000149",
                    }
                elif path.endswith(("/orders/page", "/orders/export-snapshot")):
                    items = []
                    if feedback_order[0]:
                        items = [
                            json.loads(
                                (
                                    Path(__file__).resolve().parents[1]
                                    / "src/__tests__/fixtures/order-assignment-response.json"
                                ).read_text()
                            )
                        ]
                    q = parse_qs(urlparse(route.request.url).query)
                    complete = path.endswith("/export-snapshot")
                    limit, offset = (
                        (1000, 0)
                        if complete
                        else (
                            int(q.get("limit", [20])[0]),
                            int(q.get("offset", [0])[0]),
                        )
                    )
                    data = {
                        "items": items[offset : offset + limit],
                        "total": len(items),
                        "limit": limit,
                        "offset": offset,
                    }
                    if complete:
                        data["scope"] = "complete_filtered_query"
                elif path.endswith(("/riders", "/orders", "/vehicles/available")):
                    data = []
                else:
                    data = [] if "alerts" in path else {"items": [], "unread_count": 0}
                route.fulfill(
                    json=data,
                    headers={
                        "access-control-allow-origin": base,
                        "access-control-allow-headers": "authorization, content-type",
                    },
                )
            else:
                route.continue_()

        context.route("**/*", intercept)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "dialog",
            lambda dialog: (
                errors.append("Native browser dialog displayed"),
                dialog.dismiss(),
            ),
        )
        page.goto(base + "/manager/fleet/riders/new", wait_until="domcontentloaded")
        expect(
            page.get_by_text("Registrar Nuevo Repartidor", exact=True)
        ).to_be_visible()
        page.get_by_label("Nombre Completo", exact=True).fill("A")
        page.get_by_label("Email", exact=True).fill("valid@example.test")
        page.get_by_label("Teléfono", exact=True).fill("12")
        page.get_by_label("CPF / Documento", exact=True).fill("123")
        page.get_by_label("Zona de Operación", exact=True).fill("Centro")
        page.get_by_label("Contraseña Temporal", exact=True).fill("a")
        page.get_by_role("button", name="Registrar Repartidor", exact=True).click()
        expect(
            page.get_by_text("El nombre completo es requerido", exact=True)
        ).to_be_visible()
        expect(page.get_by_text("Teléfono inválido", exact=True)).to_be_visible()
        expect(
            page.get_by_text(
                "La contraseña debe tener al menos 8 caracteres", exact=True
            )
        ).to_be_visible()
        assert not writes
        checks.append("zod4_resolver_validates_form_without_business_write")
        page.screenshot(
            path=str(artifacts / "registration-validation.png"), full_page=True
        )
        page.goto(
            base + "/manager/operations/rider-audit", wait_until="domcontentloaded"
        )
        expect(
            page.get_by_role("article", name="Auditoría de rider-local")
        ).to_be_visible()
        expect(
            page.get_by_text("ID usuario: actual-user-local", exact=True)
        ).to_be_visible()
        assert "/api/v1/riders/audit/summary/exact" in reads
        with page.expect_download() as event:
            page.get_by_role("button", name="Exportar página CSV", exact=True).click()
        path = artifacts / "production-csv.csv"
        event.value.save_as(str(path))
        rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))
        assert (
            len(rows) == 1
            and rows[0]["id_rider"] == "rider-local"
            and rows[0]["creditos_usd"] == "0.00"
            and rows[0]["moneda"] == "USD"
        )
        checks.append("same_origin_api_session_and_actual_csv_on_next15")
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_function(
            "document.querySelector('aside').getBoundingClientRect().right <= 1"
        )
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=str(artifacts / "production-mobile.png"), full_page=True)
        assert not writes and not errors
        checks.append("production_bundle_mobile_without_runtime_exceptions")
        page.goto(base + "/manager/operations/orders", wait_until="domcontentloaded")
        expect(
            page.get_by_role("heading", name="Gestión de Órdenes", exact=True)
        ).to_be_visible()
        expect(
            page.get_by_text("No se encontraron órdenes.", exact=True)
        ).to_be_visible()
        for width in (320, 390, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 1000})
            page.wait_for_function("""() => {
                    const r = document.querySelector('aside').getBoundingClientRect();
                    return innerWidth < 768 ? r.right <= 1 : r.left >= -1;
                }""")
            try:
                assert_order_controls(page)
            except AssertionError:
                page.screenshot(
                    path=str(
                        artifacts / ("orders-controls-failure-" + str(width) + ".png")
                    )
                )
                raise
            page.get_by_role(
                "heading", name="Gestión de Órdenes", exact=True
            ).scroll_into_view_if_needed()
            page.screenshot(
                path=str(artifacts / ("orders-controls-" + str(width) + ".png"))
            )
        checks.append("order_actions_and_filters_unclipped_at_five_viewports")
        page.get_by_role("combobox", name="Estado de la orden").select_option(
            "PENDIENTE"
        )
        page.get_by_role("textbox", name="Buscar órdenes").fill("Prueba visual")
        expect(page.get_by_role("combobox", name="Estado de la orden")).to_have_value(
            "PENDIENTE"
        )
        expect(page.get_by_role("textbox", name="Buscar órdenes")).to_have_value(
            "Prueba visual"
        )
        checks.append("order_filters_remain_operable_without_business_writes")
        page.get_by_role("button", name="Nueva Orden", exact=True).click()
        expect(page).to_have_url(base + "/manager/operations/orders/new")
        checks.append("new_order_action_navigates_to_existing_form")
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            page.wait_for_function(
                "document.querySelector('aside').getBoundingClientRect().right <= 1"
            )
            bell = page.get_by_role("button", name="Notificaciones", exact=True)
            bell.click()
            expect(
                page.get_by_text(
                    "La solicitud de retiro por 10.01 USD se registró.", exact=True
                )
            ).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert_notification_preview(page)
            page.screenshot(
                path=str(artifacts / ("payout-inbox-" + str(width) + ".png"))
            )
            bell.click()
        checks.append("durable_receipt_preview_fits_small_mobile_notification_bell")
        active_role[0] = "REPARTIDOR"
        context.add_cookies(
            [
                {
                    "name": "user-data",
                    "value": "%7B%22role%22%3A%22REPARTIDOR%22%7D",
                    "url": base,
                }
            ]
        )
        page.goto(base + "/rider/my-orders", wait_until="domcontentloaded")
        expect(
            page.get_by_role("button", name="Toggle menu", exact=True)
        ).to_be_visible()
        for width in (320, 390, 768, 1024):
            page.set_viewport_size({"width": width, "height": 844})
            page.wait_for_function("""() => {
                const r = document.querySelector('aside').getBoundingClientRect();
                return innerWidth < 768 ? r.right <= 1 : r.left >= -1;
            }""")
            bell = page.get_by_role("button", name="Notificaciones", exact=True)
            bell.click()
            expect(
                page.get_by_role("heading", name="Notificaciones", exact=True)
            ).to_be_visible()
            page.screenshot(
                path=str(artifacts / ("rider-inbox-" + str(width) + ".png"))
            )
            assert_notification_preview(page)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            bell.click()
            expect(
                page.get_by_role("heading", name="Notificaciones", exact=True)
            ).to_have_count(0)
            if width < 1024:
                menu = page.get_by_role("button", name="Toggle menu", exact=True)
                menu.click()
                bell.click()
                assert_notification_preview(page)
                page.mouse.click(width - 5, 500)
                expect(
                    page.get_by_role("heading", name="Notificaciones", exact=True)
                ).to_have_count(0)
                menu.click()
        checks.append(
            "rider_notification_heading_receipt_and_link_unobstructed_at_four_viewports"
        )
        page.set_viewport_size({"width": 1440, "height": 1000})
        for role in ("CLIENTE", "AUDITOR"):
            active_role[0] = role
            context.add_cookies(
                [
                    {
                        "name": "user-data",
                        "value": "%7B%22role%22%3A%22SUPERADMIN%22%7D",
                        "url": base,
                    }
                ]
            )
            before_orders = reads.count("/api/v1/orders/page")
            page.goto(
                base + "/manager/operations/orders", wait_until="domcontentloaded"
            )
            expect(page).to_have_url(base + "/access-unavailable")
            expect(
                page.get_by_role(
                    "heading", name="Portal pendiente de habilitación", exact=True
                )
            ).to_be_visible()
            assert reads.count("/api/v1/orders/page") == before_orders
            expect(
                page.get_by_role("heading", name="Gestión de Órdenes", exact=True)
            ).to_have_count(0)
            page.screenshot(path=str(artifacts / ("portal-" + role.lower() + ".png")))
            checks.append(
                "verified_"
                + role.lower()
                + "_cannot_mount_manager_despite_forged_role_cookie"
            )
        active_role[0] = "GERENTE"
        feedback_order[0] = True
        context.add_cookies(
            [
                {
                    "name": "user-data",
                    "value": "%7B%22role%22%3A%22GERENTE%22%7D",
                    "url": base,
                }
            ]
        )
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(base + "/manager/operations/orders", wait_until="domcontentloaded")
        page.get_by_role("button", name="RECOLECTADO", exact=True).click()
        confirmation = page.get_by_role("alertdialog")
        expect(confirmation).to_contain_text("¿Cambiar estado a RECOLECTADO?")
        assert confirmation.evaluate("""el => {
            const r=el.getBoundingClientRect();
            return Math.abs((r.left+r.right)/2-innerWidth/2)<2 && r.left>=0 && r.right<=innerWidth;
        }""")
        page.screenshot(
            path=str(artifacts / "feedback-confirmation-mobile.png"),
            animations="disabled",
        )
        confirmation.get_by_role("button", name="Cancelar", exact=True).click()
        expect(confirmation).to_have_count(0)
        assert not writes
        checks.append("centered_confirmation_cancel_preserves_order_without_mutation")
        page.set_viewport_size({"width": 1440, "height": 1000})
        with page.expect_download() as exported:
            page.get_by_role("button", name="Exportar consulta", exact=True).click()
        exported.value.save_as(str(artifacts / "feedback-export.csv"))
        for _ in range(2):
            with page.expect_download():
                page.get_by_role("button", name="Exportar consulta", exact=True).click()
        page.wait_for_function("document.querySelectorAll('[data-sonner-toast]:not([data-removed=true])').length>=2")
        stack=page.locator('[data-sonner-toaster]').evaluate("el=>[...el.querySelectorAll('[data-sonner-toast]:not([data-removed=true])')].map(n=>({front:n.getAttribute('data-front')==='true',z:Number(getComputedStyle(n).zIndex)}))")
        (artifacts / 'feedback-stack.json').write_text(json.dumps(stack,indent=2))
        fronts=[item for item in stack if item['front']]
        assert len(fronts)==1 and all(fronts[0]['z']>item['z'] for item in stack if not item['front']), 'The newest notice must remain above older cards in the stack'
        info = page.locator('[data-sonner-toast][data-front="true"]').get_by_text("Archivo CSV preparado", exact=True)
        expect(info).to_be_visible()
        assert info.evaluate("""el => {
            const r=el.getBoundingClientRect();return r.left>innerWidth/2 && r.top>innerHeight/2;
        }""")
        page.screenshot(
            path=str(artifacts / "feedback-information-bottom-right.png"),
            animations="disabled",
        )
        for width in (390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            with page.expect_download():
                page.get_by_role("button", name="Exportar consulta", exact=True).click()
            expect(page.locator('[data-sonner-toast][data-front="true"]').get_by_text("Archivo CSV preparado", exact=True)).to_be_visible()
            action=page.get_by_role("button", name="RECOLECTADO", exact=True)
            action.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
            # Keep notices active even when the short fixture ends underneath the stack.
            action.press('Enter')
            confirmation = page.get_by_role("alertdialog")
            expect(confirmation).to_be_visible()
            # Observe one frame: notices may expire between separate DOM queries.
            layer=confirmation.evaluate("el=>({dialog:{z:getComputedStyle(el).zIndex,classes:el.className},notices:[...document.querySelectorAll('[data-sonner-toaster]')].map(n=>({z:getComputedStyle(n).zIndex,style:n.getAttribute('style')}))})")
            (artifacts / f"feedback-layers-{width}.json").write_text(json.dumps(layer,indent=2))
            assert layer['notices'] and all(float(layer['dialog']['z'])>float(n['z']) for n in layer['notices']), "An informational notice must not cover a central confirmation"
            page.screenshot(path=str(artifacts / f"feedback-active-notice-{width}.png"), animations="disabled")
            confirmation.get_by_role("button", name="Cancelar", exact=True).click()
            expect(confirmation).to_have_count(0)
            assert not writes
        checks.append("informational_export_notice_appears_bottom_right")
        assert not writes and not errors
        result = {
            "checks_passed": checks,
            "feedback_modal_above_active_notices": True,
            "informational_stack_front_on_top": True,
            "active_notice_confirmation_input": "keyboard",
            "modal_review_widths": [320,390],
            "api_reads": reads,
            "write_requests": writes,
            "page_errors": errors,
        }
        (artifacts / "browser-results.json").write_text(
            json.dumps(result, indent=2) + "\n"
        )
        print(json.dumps(result), flush=True)
        browser.close()


if __name__ == "__main__":
    main()
