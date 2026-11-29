"""Exercise the production delivery catalog using intercepted, synthetic reads.

Only local previews are accepted. Business traffic and WebSockets are intercepted;
mutations are rejected and reported. No credentials or production data are used.
"""

import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

RIDER = "00000000-0000-0000-0000-000000000100"


def envelope(query):
    limit = int(query.get("limit", ["20"])[0])
    offset = int(query.get("offset", ["0"])[0])
    total = 0 if query.get("unassigned") == ["true"] else 45
    rider = query.get("rider_id", [RIDER])[0]
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": f"delivery-{index}",
                "order_id": f"order-{index}",
                "external_id": None,
                "customer_name": "José Cliente",
                "rider_id": rider,
                "rider": {"id": rider, "first_name": "Ana", "last_name": "Rider"},
                "status": query.get("status", ["EN_ROUTE"])[0],
                "started_at": "2026-11-07T10:00:00",
                "completed_at": None,
                "total_time": 0,
                "sla_compliant": False,
            }
            for index in range(offset + 1, min(offset + limit, total) + 1)
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:3072")
    parser.add_argument("--artifacts-dir", default="/tmp/delivery360-delivery-catalog")
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--operator",action="store_true")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    if urlparse(base).hostname not in ("localhost", "127.0.0.1"):
        raise ValueError("Use a local preview, never production")
    artifacts = Path(args.artifacts_dir)
    artifacts.mkdir(parents=True, exist_ok=True)
    requests, writes, errors, checks = [], [], [], []
    state = {"failure": False, "detail_status": 200, "order_status": 503}

    def passed(name):
        checks.append(name)
        print("passed: " + name, flush=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=args.chromium, headless=True, args=["--no-sandbox"]
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 1100},
            locale="es-VE", timezone_id="Asia/Tokyo",
            service_workers="block",
        )
        context.set_default_timeout(10000)
        context.add_cookies(
            [{"name": "auth-token", "value": "synthetic-token", "url": base}]
        )
        context.add_init_script(
            """if (!localStorage.getItem('delivery-catalog-browser-initialized')) {
            localStorage.setItem('app_version', '1.2.1');
            localStorage.setItem('access_token', 'synthetic-token');
            localStorage.setItem('refresh_token', 'synthetic-refresh');
            localStorage.setItem('delivery-catalog-browser-initialized', 'yes'); }"""
        )
        context.route_web_socket("**/*", lambda socket: None)

        def intercept(route):
            target = urlparse(route.request.url)
            path, query = target.path, parse_qs(target.query)
            business = target.netloc != urlparse(base).netloc or path.startswith(
                "/api/v1/"
            )
            headers = {
                "access-control-allow-origin": base,
                "access-control-allow-headers": "authorization, content-type",
                "access-control-allow-methods": "GET, OPTIONS",
            }
            if route.request.method == "OPTIONS":
                route.fulfill(status=204, headers=headers)
            elif business and route.request.method != "GET":
                writes.append(path)
                route.abort()
            elif path.endswith("/deliveries/page"):
                requests.append(query)
                route.fulfill(
                    status=503 if state["failure"] else 200,
                    json=(
                        {"detail": "Synthetic failure"}
                        if state["failure"]
                        else envelope(query)
                    ),
                    headers=headers,
                )
            elif business and path.endswith("/deliveries/delivery-1"):
                item=envelope({})['items'][0]
                item.update(pickup_address="Origen 138",delivery_address="Destino 138",current_latitude=0,current_longitude=0,last_location_update="2026-11-07T10:00:00",total_amount=999)
                route.fulfill(status=state['detail_status'],json=item if state['detail_status']==200 else {'detail':'Synthetic detail failure'},headers=headers)
            elif business and path.endswith("/orders/order-1"):
                item={'id':'order-1','external_id':'ORDER-139','status':'ASIGNADO','customer_name':'Cliente 139','created_at':'2026-11-29T02:00:00','pickup_address':'Origen 139','delivery_address':'Destino 139','assigned_rider_id':RIDER,'assigned_rider':{'id':RIDER,'full_name':'Rider 139'},'delivery':{'id':'delivery-1','order_id':'order-1','rider_id':RIDER,'status':'EN_ROUTE'},'pricing':None,'total':999}
                route.fulfill(status=state['order_status'],json=item if state['order_status']==200 else {'detail':'Synthetic independent price failure'},headers=headers)
            elif path.endswith(("/auth/me", "/users/me")):
                route.fulfill(
                    json={
                        "id": "browser-manager",
                        "email": "catalog@example.test",
                        "role": "OPERADOR" if args.operator else "GERENTE",
                        "is_active": True,
                        "first_name": "Prueba",
                        "last_name": "Local",
                        "created_at": "2026-11-01T00:00:00Z",
                    },
                    headers=headers,
                )
            elif business:
                route.fulfill(
                    json=[] if "alerts" in path else {"items": [], "unread_count": 0},
                    headers=headers,
                )
            else:
                route.continue_()

        context.route("**/*", intercept)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(
            base + ("/operator/deliveries" if args.operator else "/manager/operations/deliveries"), wait_until="domcontentloaded"
        )
        confirmed = page.get_by_role("region", name="Consulta de entregas confirmada")
        expect(confirmed).to_contain_text("Total de la consulta: 45. Página 1: 20")
        row = page.get_by_role("row", name="Entrega delivery-1", exact=True)
        expect(row).to_contain_text("Referencia no informada")
        expect(row).to_contain_text("0 min")
        expect(row).to_contain_text("Fuera de SLA")
        expect(row.get_by_role("link")).to_have_attribute(
            "href", "/operator/deliveries/delivery-1" if args.operator else "/manager/operations/orders/order-1"
        )
        passed("actual identities, missing reference, zero duration and false SLA")

        search = page.get_by_label("Buscar solo en esta página")
        count = len(requests)
        search.fill("delivery-19")
        expect(
            page.get_by_role("row", name="Entrega delivery-19", exact=True)
        ).to_be_visible()
        expect(row).to_have_count(0)
        assert len(requests) == count
        search.fill("")
        passed("page-local search does not issue business requests")

        page.get_by_role("button", name="Siguiente", exact=True).click()
        expect(confirmed).to_contain_text("Página 2: 20")
        assert requests[-1] == {"limit": ["20"], "offset": ["20"]}
        expect(
            page.get_by_role("row", name="Entrega delivery-21", exact=True)
        ).to_be_visible()
        page.get_by_role("button", name="Anterior", exact=True).click()
        expect(confirmed).to_contain_text("Página 1: 20")
        passed("confirmed server pagination uses exact offsets")

        page.get_by_label("Estado en el servidor").select_option("FALLIDA")
        expect(confirmed).to_contain_text("Todos los estados")
        state["failure"] = True
        page.get_by_role("button", name="Aplicar filtros", exact=True).click()
        expect(page.get_by_role("dialog",name="Revisa la consulta de entregas",exact=True)).to_be_visible()
        page.get_by_role("button",name="Cerrar",exact=True).click()
        retry = page.get_by_role("button", name="Reintentar consulta", exact=True)
        expect(retry).to_be_visible()
        expect(confirmed).to_contain_text("Todos los estados")
        expect(row).to_contain_text("En ruta")
        failed = requests[-1]
        state["failure"] = False
        retry.click()
        expect(confirmed).to_contain_text("estado Fallida")
        expect(row).to_contain_text("Fallida")
        assert requests[-1] == failed
        passed("failed filters preserve confirmed data and retry the exact request")

        page.get_by_label("Asignación en el servidor").select_option("unassigned")
        expect(page.get_by_label("ID repartidor (opcional)")).to_be_disabled()
        page.get_by_role("button", name="Aplicar filtros", exact=True).click()
        expect(confirmed).to_contain_text("Total de la consulta: 0")
        expect(
            page.get_by_text("No hay entregas en esta página de la consulta.")
        ).to_be_visible()
        expect(
            page.get_by_role("button", name="Siguiente", exact=True)
        ).to_be_disabled()
        passed("empty registered-delivery result is explicit, with no invented orders")

        page.get_by_role("button", name="Restablecer filtros", exact=True).click()
        expect(confirmed).to_contain_text("Total de la consulta: 45")
        page.screenshot(
            path=str(artifacts / "deliveries-desktop.png"),
            full_page=True,
            animations="disabled",
        )
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_function(
            "document.querySelector('aside').getBoundingClientRect().right <= 1"
        )
        expect(row).to_be_visible()
        assert page.evaluate(
            "document.documentElement.scrollWidth <= innerWidth"
        ), "The document overflows on mobile"
        assert page.get_by_role("table").evaluate(
            "table => table.parentElement.scrollWidth > table.parentElement.clientWidth"
        ), "Only the table should scroll horizontally"
        page.wait_for_function(
            """Array.from(document.querySelectorAll('form, select, input')).every(
            el => el.getBoundingClientRect().right <= innerWidth)"""
        )
        page.screenshot(
            path=str(artifacts / "deliveries-mobile.png"),
            full_page=False,
            animations="disabled",
        )
        passed("desktop and mobile render with table-local horizontal scrolling")
        scroll = page.get_by_role(
            "region", name="Tabla de entregas, desplazamiento horizontal", exact=True
        )
        scroll.focus()
        expect(scroll).to_be_focused()
        page.keyboard.press("ArrowRight")
        page.wait_for_function(
            "document.querySelector('[aria-label=\"Tabla de entregas, desplazamiento horizontal\"]').scrollLeft > 0"
        )
        scroll.evaluate(
            "el => el.scrollIntoView({behavior: 'instant', block: 'start'})"
        )
        page.evaluate(
            "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
        )
        page.screenshot(
            path=str(artifacts / "deliveries-mobile-table.png"),
            full_page=False,
            animations="disabled",
        )
        passed("delivery table supports horizontal scrolling from the keyboard")
        if args.operator:
            page.goto(base+'/operator/deliveries/delivery-1',wait_until='domcontentloaded')
            detail=page.get_by_role('region',name='Entrega consultada',exact=True)
            expect(detail).to_contain_text('Destino 138');expect(detail).to_contain_text('0 min');expect(detail).to_contain_text('Fuera de SLA');expect(detail).to_contain_text('06:00')
            expect(detail.get_by_role('link',name='Abrir ubicación informada',exact=True)).to_have_attribute('href','https://www.google.com/maps?q=0,0')
            expect(page.get_by_text('No se pudo confirmar el precio de la orden vinculada.',exact=False)).to_be_visible()
            expect(detail).not_to_contain_text('999')
            expect(detail).to_contain_text('delivery-1');expect(detail).to_contain_text('order-1')
            expect(detail.get_by_role('heading',name='Tiempos y servicio',exact=True)).to_be_visible()
            passed('operator detail validates canonical identity, zero GPS, zero minutes and false SLA, with Caracas time on a Tokyo device and independent failed price')
            for width in (390,320):
                page.set_viewport_size({'width':width,'height':844})
                for control in [page.get_by_role('button',name='Actualizar entrega',exact=True),page.get_by_role('link',name='Volver al listado',exact=True),page.get_by_role('link',name='Abrir ubicación informada',exact=True)]:
                    control.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                    assert control.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}")
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                detail.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                page.screenshot(path=str(artifacts/('operator-detail-'+str(width)+'.png')),full_page=True,animations='disabled')
            passed('operator detail links and refresh are usable at 320/390px without document overflow')
            for status in (503,403):
                state['detail_status']=status
                page.get_by_role('button',name='Actualizar entrega',exact=True).click()
                dialog=page.get_by_role('dialog',name='Revisa la consulta de entregas',exact=True);expect(dialog).to_be_visible()
                rect=dialog.bounding_box();assert rect and abs(rect['x']+rect['width']/2-page.viewport_size['width']/2)<3
                dialog.get_by_role('button',name='Cerrar',exact=True).click()
                if status==503:expect(detail).to_contain_text('Destino 138')
                else:expect(detail).to_have_count(0)
                state['detail_status']=200
                with page.expect_response(lambda response: urlparse(response.url).path.endswith('/deliveries/delivery-1') and response.request.resource_type in ('fetch','xhr')) as recovered:
                    page.get_by_role('button',name='Reintentar consulta',exact=True).click()
                assert recovered.value.status==200
                expect(page.get_by_role('button',name='Actualizar entrega',exact=True)).to_be_enabled()
                expect(dialog).to_have_count(0)
                expect(detail).to_contain_text('Destino 138')
            passed('central errors preserve confirmed detail on 503 and clear private detail on 403; recovery is explicit GET')
        if args.operator:
            state['order_status']=200
            page.goto(base+'/operator/orders/order-1',wait_until='domcontentloaded')
            order=page.get_by_role('region',name='Orden consultada',exact=True)
            expect(order).to_contain_text('28/11/2026, 22:00');expect(order).to_contain_text('Orden en proceso operativo.');expect(order).to_contain_text('Cliente 139')
            expect(order.get_by_role('link',name='Consultar mapa operativo',exact=True)).to_have_attribute('href','/operator/live-map')
            expect(order.get_by_role('link',name='Ver entrega vinculada',exact=True)).to_have_attribute('href','/operator/deliveries/delivery-1')
            expect(page.get_by_role('link',name='Ver Perfil',exact=True)).to_have_count(0);expect(order).not_to_contain_text('999')
            passed('operator order confirms assignment and delivery links, replaces missing profile route and uses Caracas calendar on Tokyo device')
            for width in (390,320):
                page.set_viewport_size({'width':width,'height':844})
                for control in [page.get_by_role('button',name='Actualizar orden',exact=True),page.get_by_role('link',name='Ver entrega vinculada',exact=True)]:
                    control.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                    assert control.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}")
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                page.screenshot(path=str(artifacts/('operator-order-'+str(width)+'.png')),full_page=True,animations='disabled')
            passed('operator order refresh and linked delivery remain usable at 320/390px without overflow')
            for status in (503,403):
                state['order_status']=status;page.get_by_role('button',name='Actualizar orden',exact=True).click()
                dialog=page.get_by_role('dialog',name='Revisa la consulta de órdenes',exact=True);expect(dialog).to_be_visible();dialog.get_by_role('button',name='Cerrar',exact=True).click()
                if status==503:expect(order).to_contain_text('Cliente 139')
                else:expect(order).to_have_count(0)
                state['order_status']=200
                with page.expect_response(lambda r: urlparse(r.url).path.endswith('/orders/order-1') and r.request.resource_type in ('fetch','xhr')) as response:
                    page.get_by_role('button',name='Reintentar',exact=True).click()
                assert response.value.status==200;expect(page.get_by_role('button',name='Actualizar orden',exact=True)).to_be_enabled();expect(dialog).to_have_count(0);expect(order).to_contain_text('Cliente 139')
            passed('operator order preserves marked data on 503, clears private data on 403 and recovers by explicit GET')
        assert writes == [], writes
        assert errors == [], errors
        passed("zero business mutations and zero browser exceptions")
        (artifacts / "results.json").write_text(
            json.dumps(
                {
                    "checks": checks,
                    "requests": requests,
                    "writes": writes,
                    "errors": errors,
                },
                indent=2,
            )
            + "\n"
        )
        browser.close()


if __name__ == "__main__":
    main()
