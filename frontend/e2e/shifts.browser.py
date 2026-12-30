"""Production shift screens with synthetic API; only the explicitly reviewed fixture writes are accepted."""
import argparse,json,re
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect
from native_datetime_geometry import assert_native_datetime_visible

def hit(control):
    control.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
    control.page.wait_for_function("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}",arg=control.element_handle(),timeout=5000)
    assert control.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}")

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--base-url',default='http://127.0.0.1:3091');a.add_argument('--chromium',default='/usr/bin/chromium');a.add_argument('--locale',default='en-US');a.add_argument('--artifacts-dir',required=True,type=Path);args=a.parse_args();base=args.base_url.rstrip('/');assert urlparse(base).hostname in ('127.0.0.1','localhost');args.artifacts_dir.mkdir(parents=True,exist_ok=True)
    checks=[];errors=[];rejected=[];reads=[];writes=[];native_geometry=[]
    state={'failure':200,'created':None,'receipt_status':200,'request_key':None}
    fixture={'id':'existing-135','rider_id':'rider-135','rider_name':'Turno existente','status':'PLANIFICADO','start_time':'2026-12-01T12:00:00','end_time':'2026-12-01T20:00:00','check_in_at':None,'check_out_at':None}
    def passed(t):checks.append(t);print('passed:',t,flush=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        c=browser.new_context(viewport={'width':1440,'height':1100},timezone_id='Asia/Tokyo',locale=args.locale,service_workers='block')
        c.add_cookies([{'name':'auth-token','value':'synthetic-135','url':base}]);c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic-135');localStorage.setItem('refresh_token','synthetic-refresh-135');")
        c.route_web_socket('**/*',lambda socket:None)
        def route(r):
            q=r.request;p=urlparse(q.url);path=p.path;headers={'access-control-allow-origin':base,'access-control-allow-headers':'authorization,content-type,idempotency-key','access-control-allow-methods':'GET,POST,PATCH,OPTIONS'}
            def reply(value,status=200):r.fulfill(status=status,json=value,headers=headers)
            if q.method=='OPTIONS':r.fulfill(status=204,headers=headers);return
            if path.startswith('/api/v1/'):
                if q.method=='GET':
                    reads.append(path+'?'+p.query)
                    if path.endswith(('/auth/me','/users/me')):reply({'id':'operator-135','role':'OPERADOR','is_active':True,'first_name':'Prueba','last_name':'Local','email':'shift135@example.test','created_at':'2026-01-01T00:00:00Z'})
                    elif path=='/api/v1/riders':reply([{'id':'rider-135','first_name':'Rider','last_name':'Turnos','status':'ACTIVO','is_online':False}])
                    elif path=='/api/v1/shifts':
                        if state['failure']!=200:reply({'detail':'PRIVATE_SHIFT_ERROR'},state['failure']);return
                        rows=[fixture]+([state['created']] if state['created'] else []);params=parse_qs(p.query)
                        if params.get('status'):rows=[s for s in rows if s['status']==params['status'][0]]
                        if params.get('rider_id'):rows=[s for s in rows if s['rider_id']==params['rider_id'][0]]
                        reply(rows)
                    elif path.startswith('/api/v1/shifts/creation-requests/'):
                        assert path.rsplit('/',1)[1]==state['request_key']
                        if state['receipt_status']!=200:reply({'detail':'Receipt unavailable'},state['receipt_status']);return
                        reply({'actor_id':'operator-135','request_key':state['request_key'],'shift_id':'created-135','shift':state['created']})
                    elif path=='/api/v1/shifts/created-135':reply(state['created'])
                    else:reply([] if 'alerts' in path else {'items':[],'unread_count':0})
                    return
                if q.method=='POST' and path=='/api/v1/shifts' and not state['created']:
                    assert re.fullmatch('[a-f0-9]{32}',q.header_value('idempotency-key') or '')
                    state['request_key']=q.header_value('idempotency-key')
                    body=q.post_data_json;assert body=={'rider_id':'rider-135','start_time':'2026-12-01T12:00:00.000Z','end_time':'2026-12-01T20:00:00.000Z','notes':'Ensayo UI 135'}
                    writes.append({'method':'POST','path':path});state['created']={**fixture,**body,'id':'created-135','rider_name':'Rider Turnos'};reply({'detail':'Synthetic lost acknowledgement'},503);return
                if q.method=='PATCH' and path in ('/api/v1/shifts/created-135/start','/api/v1/shifts/created-135/end'):
                    action=path.rsplit('/',1)[1];assert not any(w['path']==path for w in writes);writes.append({'method':'PATCH','path':path})
                    if action=='start':state['created'].update(status='ACTIVO',check_in_at='2026-12-01T12:00:05Z');reply({'detail':'Synthetic lost acknowledgement'},503)
                    else:state['created'].update(status='FINALIZADO',check_out_at='2026-12-01T13:00:00Z',end_time='2026-12-01T13:00:00Z');reply(state['created'])
                    return
                rejected.append({'method':q.method,'path':path});r.abort();return
            if p.netloc!=urlparse(base).netloc:r.abort();return
            r.continue_()
        c.route('**/*',route);p=c.new_page();p.on('pageerror',lambda e:errors.append(str(e)))
        assert p.evaluate('navigator.language')==args.locale
        p.goto(base+'/operator/shifts',wait_until='domcontentloaded');expect(p.get_by_role('article',name='Turno existing-135',exact=True)).to_be_visible();expect(p.get_by_text('01/12/2026, 08:00',exact=True)).to_be_visible()
        state['failure']=503;p.get_by_role('button',name='Actualizar',exact=True).click();modal=p.get_by_role('dialog',name='No se pudieron consultar los turnos',exact=True);expect(modal).to_be_visible();expect(modal).not_to_contain_text('PRIVATE_SHIFT_ERROR');assert p.locator('article').count()==1;modal.get_by_role('button',name='Cerrar',exact=True).click()
        state['failure']=403;p.get_by_role('button',name='Actualizar',exact=True).click();expect(modal).to_be_visible();expect(p.locator('article')).to_have_count(0)
        state['failure']=200;modal.get_by_role('button',name='Consultar de nuevo',exact=True).click();expect(p.get_by_role('article')).to_have_count(1)
        passed('real catalog distinguishes failure from empty data, retains a completed read and hides it after denied access')
        p.get_by_role('link',name='Nuevo turno',exact=True).click();expect(p.get_by_role('heading',name='Programar nuevo turno',exact=True)).to_be_visible()
        p.get_by_role('combobox',name='Repartidor del turno',exact=True).select_option('rider-135');p.get_by_label('Inicio en Venezuela',exact=True).fill('2026-12-01T08:00');p.get_by_label('Fin en Venezuela',exact=True).fill('2026-12-01T16:00');p.get_by_label('Notas del turno',exact=True).fill('Ensayo UI 135')
        p.screenshot(path=str(args.artifacts_dir/'shift-new-desktop.png'),full_page=True,animations='disabled')
        for width in (390,320):
            p.set_viewport_size({'width':width,'height':844});p.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
            for control in [p.get_by_role('combobox',name='Repartidor del turno'),p.get_by_label('Inicio en Venezuela',exact=True),p.get_by_label('Fin en Venezuela',exact=True),p.get_by_label('Notas del turno',exact=True),p.get_by_role('button',name='Revisar programación',exact=True)]:hit(control)
            for name in ('Inicio en Venezuela','Fin en Venezuela'):
                control=p.get_by_label(name,exact=True)
                original=control.input_value()
                for value in ('',original):
                    control.fill(value);native_geometry.append(assert_native_datetime_visible(p,control))
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1');p.screenshot(path=str(args.artifacts_dir/('shift-new-'+str(width)+'.png')),full_page=True,animations='disabled')
        p.get_by_role('button',name='Revisar programación',exact=True).click();review=p.get_by_role('dialog',name='Confirmar programación',exact=True);expect(review).to_contain_text('01/12/2026, 08:00');assert not writes
        bounds=review.bounding_box();assert abs(bounds['x']+bounds['width']/2-160)<2;hit(review.get_by_role('button',name='Enviar programación',exact=True));review.get_by_role('button',name='Enviar programación',exact=True).click()
        err=p.get_by_role('dialog',name='Revisa la programación',exact=True);expect(err).to_be_visible();err.get_by_role('button',name='Cerrar',exact=True).click();expect(p.get_by_role('region',name='Solicitud pendiente de revisión',exact=True)).to_be_visible()
        passed('new route exists, controls work at 320/390px, review is centered and Tokyo device timezone cannot change Caracas schedule')
        p.reload(wait_until='domcontentloaded');expect(p.get_by_role('region',name='Solicitud pendiente de revisión',exact=True)).to_be_visible();assert len(writes)==1
        p.goto(base+'/operator/shifts',wait_until='domcontentloaded');notice=p.get_by_role('region',name='Solicitud de turno pendiente',exact=True);expect(notice).to_be_visible()
        p.get_by_label('Buscar en esta página',exact=True).fill('phase-one-no-match');expect(p.get_by_role('article')).to_have_count(0);expect(notice).to_be_visible()
        for viewport in (dict(width=320,height=844),dict(width=390,height=844),dict(width=844,height=390)):
            p.set_viewport_size(viewport)
            hit(notice.get_by_role('link',name='Revisar solicitud de turno',exact=True));hit(notice.get_by_role('button',name='Verificar aviso de turno',exact=True))
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
        notice.get_by_role('link',name='Revisar solicitud de turno',exact=True).click();expect(p.get_by_role('region',name='Solicitud pendiente de revisión',exact=True)).to_be_visible();assert len(writes)==1
        passed('ordinary shift catalogue preserves the pending creation across filters and mobile orientations and opens review without reposting')
        assert not any('/shifts/creation-requests/' in r for r in reads)
        state['created'].update(start_time='2026-12-01T13:00:00Z',end_time='2026-12-01T21:00:00Z',notes='Programación revisada 137')
        before_catalog=sum('/api/v1/shifts?' in r for r in reads)
        p.get_by_role('button',name='Consultar resultado del envío',exact=True).click();receipt=p.get_by_role('region',name='Resultado de la solicitud',exact=True);expect(receipt).to_contain_text('Programación revisada 137');expect(receipt).to_contain_text('01/12/2026, 09:00');assert sum('/api/v1/shifts?' in r for r in reads)==before_catalog and len(writes)==1
        for width in (390,320):
            p.set_viewport_size({'width':width,'height':844});p.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
            for control in [p.get_by_role('button',name='Consultar resultado del envío',exact=True),p.get_by_role('button',name='Consultar posibles coincidencias',exact=True),p.get_by_role('button',name='Cerrar recordatorio tras revisar',exact=True),p.get_by_role('link',name='Revisar turno del comprobante',exact=True)]:hit(control)
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1');receipt.evaluate("e=>{for(let p=e.parentElement;p;p=p.parentElement){if(p.scrollHeight>p.clientHeight+1&&/(auto|scroll)/.test(getComputedStyle(p).overflowY)){p.scrollBy({top:e.getBoundingClientRect().top-88,behavior:'instant'});return;}}window.scrollBy(0,e.getBoundingClientRect().top-88);}");p.screenshot(path=str(args.artifacts_dir/('shift-receipt-'+str(width)+'.png')),full_page=True,animations='disabled')
        passed('explicit receipt GET recovers the exact changed shift without catalog inference, duplicate writes or mobile overflow')
        state['receipt_status']=404;p.get_by_role('button',name='Consultar resultado del envío',exact=True).click();error=p.get_by_role('dialog',name='Revisa la programación',exact=True);expect(error).to_contain_text('Esto no demuestra que el turno no exista');error.get_by_role('button',name='Cerrar',exact=True).click();expect(receipt).to_contain_text('No se pudo actualizar la última consulta');assert len(writes)==1
        p.get_by_role('button',name='Consultar posibles coincidencias',exact=True).click();expect(p.get_by_text(re.compile('1 coincidencia entre hasta 50'))).to_be_visible();expect(p.get_by_role('link',name='Revisar coincidencia existing-135',exact=True)).to_be_visible();expect(p.get_by_role('link',name='Revisar coincidencia created-135',exact=True)).to_have_count(0);assert len(writes)==1
        state['receipt_status']=403;p.get_by_role('button',name='Consultar resultado del envío',exact=True).click();expect(error).to_be_visible();error.get_by_role('button',name='Cerrar',exact=True).click();expect(receipt).to_have_count(0);expect(p.get_by_role('button',name='Consultar resultado del envío',exact=True)).to_be_disabled()
        p.get_by_role('button',name='Revalidar acceso',exact=True).click();expect(p.get_by_role('button',name='Consultar resultado del envío',exact=True)).to_be_enabled();state['receipt_status']=200;p.get_by_role('button',name='Consultar resultado del envío',exact=True).click();expect(receipt).to_be_visible()
        passed('404 retains blocked creation and stale evidence; 403 clears private data until explicit authorized revalidation')
        p.get_by_role('link',name='Revisar turno del comprobante',exact=True).click();expect(p.get_by_role('region',name='Turno consultado',exact=True)).to_be_visible();assert len(writes)==1
        passed('lost creation reply survives reload and explicit receipt navigation never repeats POST or uses a schedule coincidence')
        p.get_by_role('button',name='Iniciar turno',exact=True).click();p.get_by_role('dialog',name='Confirmar cambio de turno',exact=True).get_by_role('button',name='Confirmar cambio',exact=True).click();error=p.get_by_role('dialog',name='Revisa el estado del turno',exact=True);expect(error).to_be_visible();error.get_by_role('button',name='Cerrar',exact=True).click();expect(p.get_by_role('button',name='Iniciar turno',exact=True)).to_be_disabled()
        p.get_by_role('button',name='Consultar estado actual',exact=True).click();expect(p.get_by_role('button',name='Finalizar turno',exact=True)).to_be_enabled();expect(p.get_by_role('button',name='Cancelar turno',exact=True)).to_have_count(0);assert len(writes)==2
        p.get_by_role('button',name='Finalizar turno',exact=True).click();p.get_by_role('dialog',name='Confirmar cambio de turno',exact=True).get_by_role('button',name='Confirmar cambio',exact=True).click();expect(p.get_by_role('region',name='Turno consultado',exact=True)).to_contain_text('FINALIZADO');expect(p.get_by_role('button',name='Finalizar turno',exact=True)).to_have_count(0)
        p.screenshot(path=str(args.artifacts_dir/'shift-final-mobile.png'),full_page=True,animations='disabled')
        passed('lost transition reply recovers by GET, active cancellation is absent and end acknowledgement verifies attendance')
        assert len(writes)==3 and not rejected and not errors
        assert not any('/shifts/new?' in r for r in reads)
        c.close();browser.close()
    (args.artifacts_dir/'results.json').write_text(json.dumps({'synthetic_api':True,'actual_production_pages':True,'device_timezone':'Asia/Tokyo','device_locale':args.locale,'native_datetime_geometry':native_geometry,'checks':checks,'accepted_fixture_writes':writes,'rejected_mutations':rejected,'page_errors':errors},indent=2))
if __name__=='__main__':main()
