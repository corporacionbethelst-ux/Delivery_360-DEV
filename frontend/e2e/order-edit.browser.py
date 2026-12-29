"""Order editing confirmation and uncertain acknowledgements against a synthetic loopback API."""
import argparse
import copy
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

OID = '00000000-0000-4000-8000-000000000315'
ACTOR = '00000000-0000-4000-8000-000000000316'


def fixture():
    return dict(id=OID, external_id='EDIT-315', status='PENDIENTE', currency='USD',
                customer_name='Cliente de prueba', customer_phone='0123',
                pickup_address='Recogida inicial', pickup_name='Local inicial', pickup_phone='0456',
                delivery_address='Destino inicial', delivery_reference='Referencia inicial',
                delivery_instructions='Instrucciones iniciales', priority='NORMAL', collection_locked=False,
                subtotal=0.3, delivery_fee=0.2, total=0.5,
                pricing=dict(version=1, currency='USD', revision=4, subtotal='0.30', delivery_fee='0.20', total='0.50',
                             items=[dict(product_name='Producto exacto', quantity='3', unit_price='0.10', subtotal='0.30')]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:3153')
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    parser.add_argument('--artifacts-dir', required=True, type=Path)
    args = parser.parse_args()
    base = args.base_url.rstrip('/')
    assert urlparse(base).hostname in ('127.0.0.1', 'localhost')
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    state = dict(row=fixture(), mode='lost', read_status=200)
    writes, rejected, errors, checks = [], [], [], []

    def passed(text):
        checks.append(text)
        print('passed:', text, flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, args=['--no-sandbox', '--disable-dev-shm-usage'])
        context = browser.new_context(viewport=dict(width=1440, height=1100), service_workers='block', timezone_id='America/Caracas')
        context.set_default_timeout(15000)
        context.add_cookies([dict(name='auth-token', value='synthetic-315', url=base)])
        context.add_init_script("if(!localStorage.getItem('edit315-initialized')){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic-315');localStorage.setItem('refresh_token','synthetic-refresh-315');localStorage.setItem('edit315-initialized','yes');}")
        context.route_web_socket('**/*', lambda socket: None)

        def guard(route):
            req = route.request
            parsed = urlparse(req.url)
            path = parsed.path.removeprefix('/api/v1')
            headers = {'access-control-allow-origin': base, 'access-control-allow-headers': 'authorization,content-type', 'access-control-allow-methods': 'GET,PATCH,OPTIONS'}

            def reply(data, status=200):
                route.fulfill(json=data, status=status, headers=headers)
            if req.method == 'OPTIONS':
                reply({}, 204)
            elif not parsed.path.startswith('/api/v1/') and parsed.netloc == urlparse(base).netloc:
                route.continue_()
            elif req.method == 'GET':
                if path in ('/auth/me', '/users/me'):
                    reply(dict(id=ACTOR, role='SUPERADMIN', is_active=True, email='edit315@example.test', first_name='Responsable', last_name='Prueba'))
                elif path == '/orders/' + OID:
                    reply(state['row'] if state['read_status'] == 200 else dict(detail='PRIVATE_INTERNAL_VALUE'), state['read_status'])
                elif 'notifications' in path:
                    reply(dict(items=[], unread_count=0))
                elif 'alerts' in path:
                    reply([])
                else:
                    reply(dict(detail='Synthetic optional section unavailable'), 503)
            elif req.method == 'PATCH' and path == '/orders/' + OID:
                body = req.post_data_json
                assert set(body) <= {'pickup_address', 'pickup_contact', 'pickup_phone', 'delivery_address', 'delivery_reference', 'delivery_instructions', 'priority', 'currency', 'items', 'subtotal', 'delivery_fee', 'total', 'expected_pricing_revision'}
                writes.append(copy.deepcopy(body))
                if state['mode'] == 'conflict':
                    reply(dict(detail='PRIVATE_INTERNAL_VALUE'), 412)
                    return
                state['row'].update({('pickup_name' if k == 'pickup_contact' else k): v for k, v in body.items() if k not in ('items', 'expected_pricing_revision', 'subtotal', 'delivery_fee', 'total')})
                # Synthetic saves in this scenario change metadata only; exact prices stay 0.50.
                if 'items' in body:
                    assert (body['subtotal'], body['delivery_fee'], body['total']) == ('0.30', '0.20', '0.50')
                    state['row']['pricing'].update(items=body['items'], revision=5)
                reply(dict(detail='PRIVATE_INTERNAL_VALUE') if state['mode'] == 'lost' else state['row'], 503 if state['mode'] == 'lost' else 200)
            else:
                rejected.append(dict(method=req.method, path=path))
                route.abort()

        context.route('**/*', guard)
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        edit_url = base + '/manager/operations/orders/' + OID + '/edit'
        page.goto(edit_url, wait_until='domcontentloaded')
        address = page.get_by_label('Dirección de entrega *', exact=True)
        save = page.get_by_role('button', name='Guardar Cambios', exact=True)
        expect(address).to_have_value('Destino inicial')
        expect(page.get_by_label('Costo de envío', exact=True)).to_have_value('0.20')

        def shot(name):
            for width in (1440, 390, 320):
                page.set_viewport_size(dict(width=width, height=1000))
                page.wait_for_function('() => document.documentElement.scrollWidth <= innerWidth')
                page.screenshot(path=str(args.artifacts_dir / f'{name}-{width}.png'), full_page=True, animations='disabled')

        shot('order-edit')
        address.fill('Destino del borrador')
        save.click()
        modal = page.get_by_role('dialog', name='Confirmar cambios de la orden', exact=True)
        expect(modal).to_be_visible()
        assert not writes
        modal.get_by_role('button', name='Volver al borrador', exact=True).click()
        expect(address).to_have_value('Destino del borrador')
        assert not writes
        save.click()
        page.wait_for_function("() => {const r=document.querySelector('[role=dialog]').getBoundingClientRect();return Math.abs(r.x+r.width/2-innerWidth/2)<3 && Math.abs(r.y+r.height/2-innerHeight/2)<3;}")
        page.screenshot(path=str(args.artifacts_dir / 'order-edit-confirmation-320.png'), full_page=False, animations='disabled')
        passed('exact prices and accessible editable fields fit desktop and both mobile widths; confirmation is central and cancellable before any PATCH')
        modal.get_by_role('button', name='Confirmar cambios', exact=True).click()
        error = page.get_by_role('dialog', name='Resultado del guardado por confirmar', exact=True)
        expect(error).to_be_visible()
        assert len(writes) == 1 and writes[0]['expected_pricing_revision'] == 4
        expect(page.get_by_text('PRIVATE_INTERNAL_VALUE', exact=True)).to_have_count(0)
        error.get_by_role('button', name='Volver', exact=True).click()
        expect(address).to_have_value('Destino del borrador')
        expect(save).to_be_disabled()
        marker = f'delivery360:order-edit-pending:v1:{ACTOR}:{OID}'
        assert page.evaluate('(key)=>sessionStorage.getItem(key)', marker) == '{"version":1}'
        shot('order-edit-pending')
        passed('one committed synthetic PATCH with lost acknowledgement preserves the draft and a payload-free marker; new writes remain blocked')
        page.reload(wait_until='domcontentloaded')
        expect(address).to_have_value('Destino del borrador')
        expect(save).to_be_disabled()
        assert len(writes) == 1
        state['read_status'] = 503
        page.get_by_role('button', name='Consultar estado actual', exact=True).click()
        error = page.get_by_role('dialog', name='Orden por confirmar', exact=True)
        expect(error).to_be_visible()
        error.get_by_role('button', name='Volver', exact=True).click()
        expect(page.get_by_role('button', name='Revisar versión consultada', exact=True)).to_be_disabled()
        expect(save).to_be_disabled()
        passed('reload never repeats the PATCH; a failed GET invalidates the review and cannot remove the reminder or enable saving')
        state['read_status'] = 200
        state['row']['delivery_address'] = 'Destino consultado después'
        page.get_by_role('button', name='Consultar estado actual', exact=True).click()
        review = page.get_by_role('button', name='Revisar versión consultada', exact=True)
        expect(review).to_be_enabled()
        expect(address).to_have_value('Destino del borrador')
        expect(page.get_by_text('Entrega consultada: Destino consultado después', exact=True)).to_be_visible()
        review.click()
        page.get_by_role('dialog', name='Usar la versión consultada', exact=True).get_by_role('button', name='Conservar borrador', exact=True).click()
        expect(save).to_be_disabled()
        assert page.evaluate('(key)=>sessionStorage.getItem(key)', marker) is not None
        review.click()
        page.get_by_role('dialog', name='Usar la versión consultada', exact=True).get_by_role('button', name='Cargar versión y retirar aviso', exact=True).click()
        expect(address).to_have_value('Destino consultado después')
        expect(save).to_be_enabled()
        assert page.evaluate('(key)=>sessionStorage.getItem(key)', marker) is None and len(writes) == 1
        passed('GET preserves the visible draft; explicit adoption loads the queried version and clears only this tab reminder without another mutation')
        state['mode'] = 'conflict'
        address.fill('Borrador en conflicto')
        save.click()
        page.get_by_role('dialog', name='Confirmar cambios de la orden', exact=True).get_by_role('button', name='Confirmar cambios', exact=True).click()
        error = page.get_by_role('dialog', name='Precio por revisar', exact=True)
        expect(error).to_be_visible()
        error.get_by_role('button', name='Volver', exact=True).click()
        expect(address).to_have_value('Borrador en conflicto')
        expect(save).to_be_disabled()
        assert len(writes) == 2
        passed('a 412 price conflict preserves the draft and never retries the write automatically')
        # Independent new tab: a previous tab marker is not distributed idempotency.
        page.close()
        context.close()
        state.update(mode='success', row=fixture())
        state['row']['collection_locked'] = True
        context = browser.new_context(viewport=dict(width=390, height=1000), service_workers='block')
        context.add_cookies([dict(name='auth-token', value='synthetic-315', url=base)])
        context.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic-315');localStorage.setItem('refresh_token','synthetic-refresh-315');")
        context.route_web_socket('**/*', lambda socket: None)
        context.route('**/*', guard)
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(edit_url, wait_until='domcontentloaded')
        expect(page.get_by_label('Costo de envío', exact=True)).to_be_disabled()
        page.get_by_label('Referencia de entrega', exact=True).fill('')
        page.get_by_label('Dirección de entrega *', exact=True).fill('Destino confirmado')
        page.get_by_role('button', name='Guardar Cambios', exact=True).click()
        page.get_by_role('dialog', name='Confirmar cambios de la orden', exact=True).get_by_role('button', name='Confirmar cambios', exact=True).click()
        page.wait_for_url(base + '/manager/operations/orders/' + OID)
        assert len(writes) == 3 and writes[-1]['delivery_reference'] == ''
        assert not set(writes[-1]) & {'items', 'subtotal', 'total', 'delivery_fee', 'currency', 'expected_pricing_revision'}
        assert page.evaluate('(key)=>sessionStorage.getItem(key)', marker) is None
        passed('a verified metadata-only acknowledgement navigates successfully and clears an optional field while collection-locked prices stay untouched')
        assert not errors and not rejected
        passed('only three allowlisted synthetic PATCH requests occurred; no unrelated mutations or browser exceptions')
        context.close()
        browser.close()
    (args.artifacts_dir / 'results.json').write_text(json.dumps(dict(synthetic_api=True, production_pages=True, checks=checks, writes=writes, rejected_mutations=rejected, page_errors=errors), indent=2))


if __name__ == '__main__':
    main()
