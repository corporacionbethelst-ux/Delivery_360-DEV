"""Actual operator shift creation/attendance, lost replies and owner reminders in the isolated laboratory."""
import argparse,json,re,sys,time
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4,UUID
from playwright.sync_api import sync_playwright,expect
from native_datetime_geometry import assert_native_datetime_visible
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery,FINANCIAL_TABLES
from scripts.local_read_benchmark import verify_target

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--chromium',default='/usr/bin/chromium');parser.add_argument('--artifacts-dir',required=True,type=Path);parser.add_argument('--wait-request-window',action='store_true');args=parser.parse_args();tool=Recovery();verify_target(tool)
    if args.wait_request_window:
        for _ in range(61):time.sleep(1)
    protected=FINANCIAL_TABLES|{'riders','shifts','check_in_out','notification_logs','notification_preferences','shift_creation_receipts','order_creation_receipts','zone_deletion_receipts'}
    before={k:v for k,v in tool.source_tables().items() if k in protected};assert len(before)==27
    owner,rider,cancel_id=str(uuid4()),str(uuid4()),str(uuid4());tag='shift137_'+uuid4().hex[:14];email=tag+'@example.test'
    base='http://localhost:'+str(tool.source['web_port']);api='http://localhost:'+str(tool.source['api_port'])+'/api/v1';account=json.loads(local_test.ACCOUNTS.read_text())['OPERADOR'];args.artifacts_dir.mkdir(parents=True,exist_ok=True)
    state={'created':None};replays=[];receipt_reads=[];writes=[];rejected=[];errors=[];checks=[];seeded=False;native_geometry=[]
    def passed(t):checks.append(t);print('passed:',t,flush=True)
    def sql(t):return tool.source_sql(t)
    try:
        sql("BEGIN; INSERT INTO users(id,email,hashed_password,is_active,is_superuser,first_name,last_name,role,created_at,updated_at) SELECT '"+owner+"'::uuid,'"+email+"',hashed_password,true,false,'Turnos','Laboratorio','REPARTIDOR',NOW() AT TIME ZONE 'UTC',NOW() AT TIME ZONE 'UTC' FROM users WHERE email='gerente.local-test@example.com'; INSERT INTO riders(id,user_id,tier,status,is_online,vehicle_type,vehicle_ownership_type,wallet_currency,created_at,updated_at) VALUES ('"+rider+"'::uuid,'"+owner+"'::uuid,'BRONCE','ACTIVO',false,'MOTO','PROPIO','USD',NOW() AT TIME ZONE 'UTC',NOW() AT TIME ZONE 'UTC'); INSERT INTO shifts(id,rider_id,shift_date,start_time,end_time,status,notes,created_at,updated_at) VALUES ('"+cancel_id+"'::uuid,'"+rider+"'::uuid,'2026-11-29 12:00:00','12:00:00','20:00:00','PROGRAMADO','"+tag+"_cancel',NOW() AT TIME ZONE 'UTC',NOW() AT TIME ZONE 'UTC'); COMMIT")
        seeded=True;assert sql("SELECT id::text FROM riders WHERE id='"+rider+"'::uuid")==rider
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--disable-dev-shm-usage']);c=b.new_context(viewport={'width':1440,'height':1100},timezone_id='Asia/Tokyo',service_workers='block')
            def guard(route):
                q=route.request;p=urlparse(q.url);path=p.path.removeprefix('/api/v1')
                if p.path.startswith('/api/v1/'):
                    if q.method=='GET' and path.startswith('/shifts/creation-requests/'):
                        assert UUID(path.rsplit('/',1)[1])==UUID(state['key'])
                        response=route.fetch(max_redirects=0,max_retries=0);assert response.status==200 and 'no-store' in response.headers.get('cache-control','')
                        data=response.json();assert data['actor_id']==state['actor_id'] and UUID(data['request_key'])==UUID(state['key']) and data['shift_id']==state['created']==data['shift']['id'] and data['shift']['rider_id']==rider
                        if not receipt_reads:assert data['shift']['start_time'].startswith('2026-11-28T13:00:00')
                        receipt_reads.append({'status':response.status,'actor_bound':True,'key_bound':True,'shift_id':data['shift_id'],'current_status':data['shift']['status']})
                        route.fulfill(response=response);return
                    if q.method in ('GET','OPTIONS') or(q.method=='POST' and path in ('/auth/login','/auth/refresh')):route.continue_();return
                    if q.method=='POST' and path=='/shifts' and state['created'] is None:
                        expected={'rider_id':rider,'start_time':'2026-11-28T12:00:00.000Z','end_time':'2026-11-28T20:00:00.000Z','notes':tag}
                        assert q.post_data_json==expected
                        key=q.header_value('idempotency-key');assert key and re.fullmatch('[a-f0-9]{32}',key)
                        state.update(key=key,payload=expected,authorization=q.header_value('authorization'))
                        response=route.fetch(max_redirects=0,max_retries=0);assert response.status==201
                        data=response.json();state['created']=str(UUID(data['id']));assert data['rider_id']==rider and data['status']=='PLANIFICADO'
                        writes.append({'method':'POST','operation':'create','id':state['created']});route.fulfill(status=503,json={'detail':'Synthetic lost creation acknowledgement'});return
                    if q.method=='PATCH':
                        allowed={f"/shifts/{state['created']}/start":'start',f"/shifts/{state['created']}/end":'end',f'/shifts/{cancel_id}/cancel':'cancel'}
                        action=allowed.get(path)
                        if action and not any(w['operation']==action for w in writes):
                            response=route.fetch(max_redirects=0,max_retries=0);assert response.status==200
                            data=response.json();assert data['rider_id']==rider
                            writes.append({'method':'PATCH','operation':action,'id':data['id']})
                            if action=='start':assert data['status']=='ACTIVO' and data['check_in_at'];route.fulfill(status=503,json={'detail':'Synthetic lost start acknowledgement'})
                            else:route.fulfill(response=response)
                            return
                    rejected.append({'method':q.method,'path':path});route.abort();return
                if p.netloc!=urlparse(base).netloc:route.abort();return
                route.continue_()
            c.route('**/*',guard);p=c.new_page();p.on('pageerror',lambda e:errors.append('browser_exception'))
            p.goto(base+'/login',wait_until='domcontentloaded');p.locator('input[type=email]').fill(account['email']);p.locator('input[type=password]').fill(account['password']);p.get_by_role('button',name=re.compile('Iniciar sesi',re.I)).click();p.wait_for_url(base+'/operator',timeout=30000)
            identity=p.evaluate("async api=>{const r=await fetch(api+'/auth/me',{headers:{Authorization:'Bearer '+localStorage.getItem('access_token')}});if(!r.ok)throw Error('Profile verification HTTP '+r.status);const v=await r.json();return {id:v.id,role:v.role};}",api);assert identity['role']=='OPERADOR';state['actor_id']=str(UUID(identity['id']))
            p.goto(base+'/operator/shifts',wait_until='domcontentloaded');p.get_by_role('link',name='Nuevo turno',exact=True).click();expect(p.get_by_role('heading',name='Programar nuevo turno',exact=True)).to_be_visible()
            p.get_by_role('combobox',name='Repartidor del turno',exact=True).select_option(rider);p.get_by_label('Inicio en Venezuela',exact=True).fill('2026-11-28T08:00');p.get_by_label('Fin en Venezuela',exact=True).fill('2026-11-28T16:00');p.get_by_label('Notas del turno',exact=True).fill(tag)
            p.get_by_role('button',name='Revisar programación',exact=True).click();modal=p.get_by_role('dialog',name='Confirmar programación',exact=True);expect(modal).to_contain_text('28/11/2026, 08:00');assert not writes;modal.get_by_role('button',name='Enviar programación',exact=True).click()
            error=p.get_by_role('dialog',name='Revisa la programación',exact=True);expect(error).to_be_visible();error.get_by_role('button',name='Cerrar',exact=True).click();assert sql("SELECT count(*) FROM shifts WHERE rider_id='"+rider+"'::uuid AND notes='"+tag+"'")=='1'
            passed('real OPERADOR schedules one exact Caracas plan after central review; committed POST is kept when its reply is lost')
            def replay(payload,expected_status,expected_state=None):
                response=c.request.post(api+'/shifts',headers={'Authorization':state['authorization'],'Idempotency-Key':state['key']},data=payload,max_redirects=0,max_retries=0)
                assert response.status==expected_status
                if expected_state:assert response.json()['id']==state['created'] and response.json()['status']==expected_state
                replays.append({'status':response.status,'same_payload':payload==state['payload']})
            replay(state['payload'],201,'PLANIFICADO')
            replay({**state['payload'],'notes':tag+'_conflict'},409)
            assert sql("SELECT count(*) FROM shifts WHERE rider_id='"+rider+"'::uuid AND notes='"+tag+"'")== '1'
            assert sql("SELECT count(*) FROM shift_creation_receipts WHERE shift_id='"+state['created']+"'::uuid")== '1'
            passed('same persisted actor/key replays the original shift, changed notes conflict and one receipt survives separate requests')
            # Revise only the dedicated disposable shift. Recovery must identify
            # its persisted receipt even though original time/notes no longer match.
            sql("UPDATE shifts SET shift_date='2026-11-28 13:00:00',start_time='13:00:00',end_time='21:00:00',notes='"+tag+"_review' WHERE id='"+state['created']+"'::uuid AND rider_id='"+rider+"'::uuid AND status='PROGRAMADO'")
            p.reload(wait_until='domcontentloaded');expect(p.get_by_role('region',name='Solicitud pendiente de revisión',exact=True)).to_be_visible();assert len(writes)==1 and not receipt_reads
            p.goto(base+'/operator/shifts',wait_until='domcontentloaded');notice=p.get_by_role('region',name='Solicitud de turno pendiente',exact=True);expect(notice).to_be_visible()
            p.get_by_label('Buscar en esta página',exact=True).fill('phase-one-no-match-'+tag);expect(p.get_by_role('article')).to_have_count(0);expect(notice).to_be_visible()
            notice.get_by_role('link',name='Revisar solicitud de turno',exact=True).click();expect(p.get_by_role('region',name='Solicitud pendiente de revisión',exact=True)).to_be_visible()
            assert len(writes)==1 and not receipt_reads
            passed('real shift catalogue discovers the scoped creation outside its filtered page and opens recovery with no extra creation or implicit receipt GET')
            p.get_by_role('button',name='Consultar resultado del envío',exact=True).click();result=p.get_by_role('region',name='Resultado de la solicitud',exact=True);expect(result).to_contain_text(tag+'_review');expect(result).to_contain_text('28/11/2026, 09:00');assert len(receipt_reads)==1
            p.get_by_role('link',name='Revisar turno del comprobante',exact=True).click();expect(p.get_by_role('region',name='Turno consultado',exact=True)).to_contain_text(tag+'_review');assert len(writes)==1
            passed('owner reminder survives reload; actor/key receipt GET identifies the original shift despite revised schedule and notes without another creation')
            p.get_by_role('button',name='Iniciar turno',exact=True).click();p.get_by_role('dialog',name='Confirmar cambio de turno',exact=True).get_by_role('button',name='Confirmar cambio',exact=True).click();error=p.get_by_role('dialog',name='Revisa el estado del turno',exact=True);expect(error).to_be_visible();error.get_by_role('button',name='Cerrar',exact=True).click();expect(p.get_by_role('button',name='Iniciar turno',exact=True)).to_be_disabled()
            p.get_by_role('button',name='Consultar estado actual',exact=True).click();expect(p.get_by_role('button',name='Finalizar turno',exact=True)).to_be_enabled();expect(p.get_by_role('button',name='Cancelar turno',exact=True)).to_have_count(0)
            assert sql("SELECT count(*) FROM check_in_out WHERE shift_id='"+state['created']+"'::uuid AND check_type='IN'")=='1'
            passed('lost start acknowledgement recovers ACTIVO by GET with one original IN event and no active cancellation action')
            p.get_by_role('button',name='Finalizar turno',exact=True).click();p.get_by_role('dialog',name='Confirmar cambio de turno',exact=True).get_by_role('button',name='Confirmar cambio',exact=True).click();expect(p.get_by_role('region',name='Turno consultado',exact=True)).to_contain_text('FINALIZADO');expect(p.get_by_role('button',name='Finalizar turno',exact=True)).to_have_count(0)
            assert sql("SELECT count(*) FROM check_in_out WHERE shift_id='"+state['created']+"'::uuid AND check_type='OUT'")=='1'
            p.goto(base+'/operator/shifts/'+cancel_id,wait_until='domcontentloaded');p.get_by_role('button',name='Cancelar turno',exact=True).click();p.get_by_role('dialog',name='Confirmar cambio de turno',exact=True).get_by_role('button',name='Confirmar cambio',exact=True).click();expect(p.get_by_role('region',name='Turno consultado',exact=True)).to_contain_text('CANCELADO')
            assert sql("SELECT count(*) FROM check_in_out WHERE rider_id='"+rider+"'::uuid")=='2'
            passed('verified end records one OUT; planned cancellation records no attendance and uses only the dedicated fixture')
            replay(state['payload'],201,'FINALIZADO')
            assert sql("SELECT count(*) FROM check_in_out WHERE rider_id='"+rider+"'::uuid")== '2'
            passed('a creation replay after completion returns the same current shift without a new plan or attendance')
            p.goto(base+'/operator/shifts/new',wait_until='domcontentloaded');expect(p.get_by_role('region',name='Solicitud pendiente de revisión',exact=True)).to_be_visible();p.get_by_role('button',name='Consultar resultado del envío',exact=True).click();result=p.get_by_role('region',name='Resultado de la solicitud',exact=True);expect(result).to_contain_text('FINALIZADO');assert len(receipt_reads)==2 and [r['current_status'] for r in receipt_reads]==['PLANIFICADO','FINALIZADO']
            for width in (390,320):
                p.set_viewport_size({'width':width,'height':844});p.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
                for control in [p.get_by_role('button',name='Consultar resultado del envío',exact=True),p.get_by_role('button',name='Consultar posibles coincidencias',exact=True),p.get_by_role('button',name='Cerrar recordatorio tras revisar',exact=True),p.get_by_role('link',name='Revisar turno del comprobante',exact=True)]:
                    control.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})");assert control.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}")
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1');result.evaluate("e=>{for(let p=e.parentElement;p;p=p.parentElement){if(p.scrollHeight>p.clientHeight+1&&/(auto|scroll)/.test(getComputedStyle(p).overflowY)){p.scrollBy({top:e.getBoundingClientRect().top-88,behavior:'instant'});return;}}window.scrollBy(0,e.getBoundingClientRect().top-88);}");p.screenshot(path=str(args.artifacts_dir/('real-shift-receipt-'+str(width)+'.png')),full_page=True,animations='disabled')
            passed('second explicit receipt GET recovers the same finalized identity; receipt controls remain usable at 320/390px without replay')
            p.get_by_role('button',name='Cerrar recordatorio tras revisar',exact=True).click();p.get_by_role('dialog',name='Cerrar recordatorio de solicitud',exact=True).get_by_role('button',name='Ya revisé; cerrar recordatorio',exact=True).click();expect(p.get_by_role('form',name='Programación de turno',exact=True)).to_be_visible()
            for width in (390,320):
                p.set_viewport_size({'width':width,'height':844});p.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
                for control in [p.get_by_role('combobox',name='Repartidor del turno'),p.get_by_label('Inicio en Venezuela',exact=True),p.get_by_label('Fin en Venezuela',exact=True),p.get_by_role('button',name='Revisar programación',exact=True)]:
                    control.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})");assert control.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}")
                for name, sample in (('Inicio en Venezuela','2026-11-28T08:00'),('Fin en Venezuela','2026-11-28T16:00')):
                    control=p.get_by_label(name,exact=True);original=control.input_value()
                    for value in (sample,original):
                        control.fill(value);native_geometry.append(assert_native_datetime_visible(p,control))
                assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1');p.screenshot(path=str(args.artifacts_dir/('real-shift-new-'+str(width)+'.png')),full_page=True,animations='disabled')
            passed('explicit reminder closure does not write again and actual 320/390px controls remain unobstructed')
            assert [w['operation'] for w in writes]==['create','start','end','cancel'] and not rejected and not errors
            c.close();b.close()
    finally:
        if seeded:sql("BEGIN; DELETE FROM shift_creation_receipts WHERE shift_id IN (SELECT id FROM shifts WHERE rider_id='"+rider+"'::uuid); DELETE FROM check_in_out WHERE rider_id='"+rider+"'::uuid; DELETE FROM shifts WHERE rider_id='"+rider+"'::uuid; DELETE FROM riders WHERE id='"+rider+"'::uuid AND user_id='"+owner+"'::uuid; DELETE FROM users WHERE id='"+owner+"'::uuid AND email='"+email+"'; COMMIT")
        after={k:v for k,v in tool.source_tables().items() if k in protected};assert before==after,'Original shifts, attendance or protected data changed'
    passed('all disposable shifts/attendance/rider/user removed; 25 original protected tables and histories remain identical')
    (args.artifacts_dir/'results.json').write_text(json.dumps({'real_api':True,'verified_role':'OPERADOR','device_timezone':'Asia/Tokyo','native_datetime_geometry':native_geometry,'checks':checks,'accepted_fixture_writes':writes,'keyed_replay_requests':replays,'receipt_reads':receipt_reads,'fixture_schedule_revised_before_recovery':True,'rejected_mutations':rejected,'page_errors':errors,'fixtures_removed':True,'original_protected_data_unchanged':True,'protected_tables':sorted(before)},indent=2))
if __name__=='__main__':main()
