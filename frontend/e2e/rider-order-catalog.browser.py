"""Actual rider page, explicitly simulated API, no business writes."""
import argparse, json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from order_read_control_browser import exercise as exercise_read_control, exercise_wait as exercise_read_wait
from playwright.sync_api import sync_playwright, expect


def fixture(i):
    return dict(id=f"order-{i}", external_id=f"OP-{i}", customer_name=f"Client {i}",
        delivery_address=f"Destination {i}", status="EN_RECOLECCION" if i == 201 else "PENDIENTE",
        priority="NORMAL", created_at="2026-11-29T02:15:00", currency="USD", items=[],
        subtotal=.30, delivery_fee=.01, total=.31, total_amount=.31,
        assigned_rider_id="00000000-0000-4000-a000-000000000149", rider_id="00000000-0000-4000-a000-000000000149", delivery=None,
        pricing=dict(version=1, revision=3, currency="USD", subtotal="0.30", delivery_fee="0.01", total="0.31",
                     items=[dict(quantity="3", unit_price="0.10", subtotal="0.30")]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:3096")
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    args = p.parse_args(); base = args.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    rows = [fixture(i) for i in range(1,2048)]
    rows[0].update(pricing=None, currency=None, total=98765, total_amount=98765)
    rows[1].update(assigned_rider_id="00000000-0000-4000-a000-000000000149", rider_id="rider-b")
    rows[2].update(subtotal=0, delivery_fee=0, total=0, total_amount=0,
                   pricing=dict(version=1, revision=1, currency="USD", subtotal="0.00", delivery_fee="0.00", total="0.00", items=[]))
    state = dict(status=200, invalid=False, role="REPARTIDOR", rows=rows)
    reads, writes, errors, checks = [], [], [], []
    def passed(t): checks.append(t); print("passed:",t,flush=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, args=["--no-sandbox","--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport=dict(width=1440,height=1100), timezone_id="Asia/Tokyo", service_workers="block")
        ctx.set_default_timeout(15000)
        ctx.add_cookies([dict(name="auth-token",value="rider149",url=base)])
        ctx.add_init_script("if(!localStorage.getItem('op149-init')){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','rider149');localStorage.setItem('refresh_token','rider149-refresh');localStorage.setItem('op149-init','yes');}")
        ctx.route_web_socket("**/*", lambda socket: None)
        def intercept(route):
            req=route.request;u=urlparse(req.url);path=u.path.removeprefix('/api/v1')
            if not u.path.startswith('/api/v1/'):
                if u.netloc != urlparse(base).netloc: route.abort()
                else: route.continue_()
                return
            def reply(body,status=200):
                route.fulfill(status=status,json=body,headers={
                    'access-control-allow-origin':base,
                    'access-control-allow-headers':'authorization,content-type',
                    'access-control-allow-methods':'GET,OPTIONS'})
            if req.method == 'OPTIONS': reply({},204);return
            if req.method != 'GET': writes.append(dict(method=req.method,path=path));route.abort();return
            if path in ('/auth/me','/users/me'):
                reply(dict(id='rider149',role=state['role'],is_active=True,email='rider149@example.test',first_name='Rider',last_name='149',created_at='2026-11-01T00:00:00Z'))
            elif path == '/orders/my/page':
                q=parse_qs(u.query);offset=int(q['offset'][0]);limit=int(q['limit'][0]);selected=state['rows']
                if q.get('search'):
                    term=q['search'][0].lower();selected=[r for r in selected if any(term in str(r.get(k,'')).lower() for k in ['id','external_id','customer_name','delivery_address'])]
                if q.get('status'):selected=[r for r in selected if r['status']==q['status'][0]]
                reads.append(dict(offset=offset,limit=limit,search=q.get('search',[''])[0],filter_status=q.get('status',['ALL'])[0],status=state['status']))
                body=dict(items=selected[offset:offset+limit],total=len(selected),offset=offset,limit=limit,owner_rider_id="00000000-0000-4000-a000-000000000149")
                if state['invalid']:body['total']='private database detail'
                reply(body if state['status']==200 else {'detail':'private database password'},state['status'])
            elif path.startswith('/orders/order-'):reply(fixture(int(path.rsplit('-',1)[1])))
            elif 'notifications' in path:reply(dict(items=[],unread_count=0))
            else:reply([])
        ctx.route('**/*',intercept)
        page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(base+'/rider/my-orders',wait_until='domcontentloaded')
        scope=page.get_by_role('region',name='Consulta confirmada',exact=True)
        expect(scope).to_contain_text('2047 órdenes en la consulta');expect(page.get_by_role('article')).to_have_count(20)
        assert len(reads)==1 and reads[-1]['offset']==0
        passed('one bounded server GET displays 20 of 2047 orders')
        expect(page.get_by_role('article',name='Orden OP-1',exact=True)).to_contain_text('Precio no disponible')
        expect(page.get_by_role('article',name='Orden OP-1',exact=True)).not_to_contain_text('98765')
        expect(page.get_by_role('article',name='Orden OP-2',exact=True)).to_contain_text('Los vínculos de repartidor no coinciden')
        expect(page.get_by_role('article',name='Orden OP-3',exact=True)).to_contain_text('USD 0,00')
        expect(page.get_by_role('article',name='Orden OP-4',exact=True)).to_contain_text('28/11/2026, 22:15')
        expect(page.get_by_role('article',name='Orden OP-4',exact=True)).to_contain_text('Destination 4')
        passed('destination address, original exact prices, legacy exclusions, assignment review and Caracas dates remain distinct')
        headers=page.get_by_text('Orden',exact=True).first.locator('..').locator(':scope > span').all()
        first=page.get_by_role('article',name='Orden OP-1',exact=True)
        fields=first.locator(':scope > div').all()+[first.get_by_role('button',name='Ver detalle OP-1',exact=True)]
        assert len(headers)==len(fields)==6
        for label,field in zip(headers,fields):
            assert abs(label.bounding_box()['x']-field.bounding_box()['x'])<=2, 'Desktop column header is not aligned with its field'
        page.screenshot(path=str(args.artifacts_dir/'rider-desktop.png'),animations='disabled')
        page.get_by_role('button',name='Última',exact=True).click();expect(scope).to_contain_text('Mostrando 2041–2047 de 2047')
        assert reads[-1]['offset']==2040 and len(reads)==2
        passed('server navigation reaches seven rows at offset2040 without loading the full catalog')
        search=page.get_by_label('Búsqueda en el servidor',exact=True)
        n=len(reads);search.fill('Destination 201');page.get_by_label('Estado en el servidor',exact=True).select_option('EN_RECOLECCION')
        expect(scope).to_contain_text('Búsqueda consultada: Sin búsqueda');assert len(reads)==n
        page.get_by_role('button',name='Consultar filtros',exact=True).click();expect(scope).to_contain_text('1 orden en la consulta')
        expect(page.get_by_role('article',name='Orden OP-201',exact=True)).to_be_visible()
        assert reads[-1]['search']=='Destination 201' and reads[-1]['filter_status']=='EN_RECOLECCION' and reads[-1]['offset']==0
        passed('draft filters do not relabel old results; explicit query searches server addresses and all states')
        state['status']=503;page.get_by_role('button',name='Actualizar',exact=True).click()
        modal=page.get_by_role('dialog',name='Revisa la consulta de órdenes',exact=True)
        expect(modal).to_contain_text('Se conserva');expect(modal).not_to_contain_text('password')
        modal.get_by_role('button',name='Cerrar',exact=True).click();expect(page.get_by_role('article')).to_have_count(1)
        expect(page.get_by_role('button',name='Ver detalle OP-201',exact=True)).to_be_disabled()
        state['status']=200;page.get_by_role('button',name='Reintentar',exact=True).click();expect(page.get_by_role('button',name='Ver detalle OP-201',exact=True)).to_be_enabled()
        passed('transient failure preserves verified query and recovers through explicit GET with sanitized central error')
        state['invalid']=True;page.get_by_role('button',name='Actualizar',exact=True).click();expect(modal).to_be_visible();expect(modal).not_to_contain_text('private database')
        page.set_viewport_size(dict(width=320,height=844))
        box=modal.bounding_box();assert box and abs(box['x']+box['width']/2-160)<2
        page.screenshot(path=str(args.artifacts_dir/'rider-error-320.png'),animations='disabled')
        modal.get_by_role('button',name='Cerrar',exact=True).click();state['invalid']=False
        page.get_by_role('button',name='Reintentar',exact=True).click();expect(page.get_by_role('button',name='Ver detalle OP-201',exact=True)).to_be_enabled()
        passed('HTTP200 invalid page is refused without partial data and the error modal is centered at320px')
        state['status']=403;page.get_by_role('button',name='Actualizar',exact=True).click();expect(modal).to_contain_text('Acceso no confirmado')
        modal.get_by_role('button',name='Cerrar',exact=True).click();expect(page.get_by_role('article')).to_have_count(0);expect(scope).to_contain_text('Sin consulta confirmada')
        state['status']=200;page.get_by_role('button',name='Reintentar',exact=True).click();expect(page.get_by_role('article')).to_have_count(1)
        passed('access denial removes private rows and is never labelled as an empty successful query')
        state['rows']=[dict(fixture(201), assigned_rider_id="00000000-0000-4000-a000-000000000999")]
        page.get_by_role('button',name='Actualizar',exact=True).click();expect(modal).to_be_visible()
        modal.get_by_role('button',name='Cerrar',exact=True).click();expect(page.get_by_role('article')).to_have_count(1)
        # A contradictory owner never replaces the previously verified page.
        expect(page.get_by_role('button',name='Ver detalle OP-201',exact=True)).to_be_disabled()
        state['rows']=rows;page.get_by_role('button',name='Reintentar',exact=True).click();expect(page.get_by_role('button',name='Ver detalle OP-201',exact=True)).to_be_enabled()
        passed('foreign canonical assignment in HTTP200 is rejected without enabling its detail')

        search.fill('');page.get_by_label('Estado en el servidor',exact=True).select_option('ALL');page.get_by_role('button',name='Consultar filtros',exact=True).click();expect(scope).to_contain_text('2047 órdenes')
        state['rows']=[fixture(1)];n=len(reads);page.get_by_role('button',name='Última',exact=True).click();expect(scope).to_contain_text('1 orden')
        assert len(reads)==n+2 and [r['offset'] for r in reads[-2:]]==[2040,0]
        passed('one corrective GET recovers an offset invalidated by a smaller server total')
        for width in (320,390):
            page.set_viewport_size(dict(width=width,height=844))
            page.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
            for control in [page.get_by_role('button',name=n,exact=True) for n in ['Actualizar','Consultar filtros','Primera','Anterior','Siguiente','Última','Ver detalle OP-1']] + [page.get_by_label(n,exact=True) for n in ['Búsqueda en el servidor','Estado en el servidor','Filas por página']]:
                control.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                assert control.evaluate("""e=>{const r=e.getBoundingClientRect(),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.left>=0&&r.right<=innerWidth+1&&r.width>0&&e.scrollWidth<=e.clientWidth+1&&(e.disabled||hit===e||e.contains(hit));}""")
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            page.get_by_role('button',name='Actualizar',exact=True).evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
            page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
            page.screenshot(path=str(args.artifacts_dir/f'rider-controls-{width}.png'),animations='disabled')
            page.get_by_role('article').evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
            page.screenshot(path=str(args.artifacts_dir/f'rider-card-{width}.png'),animations='disabled')
        passed('responsive cards and complete controls remain operable at320/390px without horizontal overflow')
        warning_key='delivery360-rider-transition-v1:rider149:order-2047'
        warning=json.dumps(dict(version=1,owner='rider149',order='order-2047',delivery='pending-delivery',target='COMPLETADA',key='a'*32),separators=(',',':'))
        page.evaluate("([key,value])=>{sessionStorage.setItem(key,value);window.dispatchEvent(new Event('focus'));}",[warning_key,warning])
        pending=page.get_by_role('region',name='Envíos de entrega pendientes',exact=True);expect(pending).to_be_visible()
        for viewport in (dict(width=320,height=844),dict(width=390,height=844),dict(width=844,height=390)):
            page.set_viewport_size(viewport)
            for control in (pending.get_by_role('button',name='Revisar envío de order-2047',exact=True),pending.get_by_role('button',name='Verificar avisos de entrega',exact=True)):
                control.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                page.wait_for_function("e=>{const r=e.getBoundingClientRect(),h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.left>=0&&r.right<=innerWidth+1&&(h===e||e.contains(h));}",arg=control.element_handle())
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            page.screenshot(path=str(args.artifacts_dir/f"rider-pending-{viewport['width']}x{viewport['height']}.png"),animations='disabled')
        passed('account-scoped delivery warning controls fit portrait and landscape without exposing their body or writing')
        search.fill('phase-one-no-match');page.get_by_role('button',name='Consultar filtros',exact=True).click();expect(page.get_by_text('No se encontraron órdenes',exact=True)).to_be_visible();expect(pending).to_be_visible()
        state['status']=403;page.get_by_role('button',name='Actualizar',exact=True).click();expect(modal).to_be_visible();modal.get_by_role('button',name='Cerrar',exact=True).click();expect(pending).to_have_count(0)
        assert page.evaluate('(key)=>sessionStorage.getItem(key)',warning_key)==warning
        state['status']=503;page.get_by_role('button',name='Reintentar',exact=True).click();expect(modal).to_be_visible();modal.get_by_role('button',name='Cerrar',exact=True).click();expect(pending).to_have_count(0)
        state['status']=200;page.get_by_role('button',name='Reintentar',exact=True).click();expect(pending).to_be_visible()
        pending.get_by_role('button',name='Revisar envío de order-2047',exact=True).click();page.wait_for_url(base+'/rider/my-orders/order-2047')
        expect(page.get_by_role('heading',name='Esperando confirmación',exact=True)).to_be_visible();assert page.evaluate('(key)=>sessionStorage.getItem(key)',warning_key)==warning
        passed('filtered-out warning survives denial and reload; only a fresh authorized page restores it and review navigates without replay')
        page.goto(base+'/rider/my-orders',wait_until='domcontentloaded');expect(page.get_by_role('button',name='Ver detalle OP-1',exact=True)).to_be_enabled()
        page.get_by_role('button',name='Ver detalle OP-1',exact=True).click();page.wait_for_url(base+'/rider/my-orders/order-1')
        expect(page.get_by_role('heading',name='Esperando confirmación',exact=True)).to_be_visible()
        passed('detail navigation opens the canonical order identity')
        checks.extend(exercise_read_control(page, base, "/rider/my-orders", "/orders/my/page", args.artifacts_dir, "rider"))
        checks.extend(exercise_read_wait(page, base, "/rider/my-orders", "/orders/my/page", args.artifacts_dir, "rider"))
        n=len(reads);state['role']='CLIENTE';page.goto(base+'/rider/my-orders',wait_until='domcontentloaded')
        page.wait_for_function("!location.pathname.startsWith('/rider/my-orders')")
        assert len(reads)==n
        passed('verified Cliente cannot mount the rider catalog despite a retained auth cookie')
        assert not writes and not errors
        (args.artifacts_dir/'results.json').write_text(json.dumps(dict(synthetic_api=True,actual_production_page=True,
            checks=checks,reads=reads,business_writes=writes,page_errors=errors,mobile_widths=[320,390],
            server_total=2047,last_page_offset=2040,desktop_columns_aligned=True,destination_address_preserved=True,real_api=False),indent=2))
        ctx.close();browser.close()

if __name__=='__main__':main()
