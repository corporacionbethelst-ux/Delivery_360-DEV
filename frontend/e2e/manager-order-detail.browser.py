"""Production manager order UI with synthetic acknowledgements; no external API or data."""
import argparse,copy,json,re,subprocess,sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect
OID='00000000-0000-4000-8000-000000000140';RID='00000000-0000-4000-8000-000000000141';ACTOR='00000000-0000-4000-8000-000000000142';DID='00000000-0000-4000-8000-000000000143'
def fixture():
    pricing={'version':1,'currency':'USD','revision':4,'subtotal':'0.30','delivery_fee':'0.01','total':'0.31','items':[{'product_name':'Exact product 140','quantity':'3','unit_price':'0.10','subtotal':'0.30'}]}
    return {'id':OID,'external_id':'MANAGER-140','status':'PENDIENTE','assigned_rider_id':None,'assigned_rider':None,'delivery':None,'customer_name':'Client 140','customer_phone':'+584120000000','pickup_address':'Origin 140','delivery_address':'Destination 140','pickup_lat':0,'pickup_lng':0,'created_at':'2026-11-29T02:00:00','currency':'USD','pricing':pricing,'subtotal':0.30,'delivery_fee':0.01,'total':0.31,'items':[{'product_name':'Wrong compatibility product','quantity':2,'unit_price':444}]}
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--base-url',default='http://127.0.0.1:3072');parser.add_argument('--chromium',default='/usr/bin/chromium');parser.add_argument('--artifacts-dir',required=True,type=Path);args=parser.parse_args();base=args.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');args.artifacts_dir.mkdir(parents=True,exist_ok=True)
    state={'row':fixture(),'rider_error':True,'order_status':200,'collection_status':200};writes=[];errors=[];rejected=[];reads=[];checks=[]
    def passed(t):checks.append(t);print('passed:',t,flush=True)
    def assigned():state['row'].update(status='ASIGNADO',assigned_rider_id=RID,assigned_rider={'id':RID,'full_name':'Server Rider 140'},delivery={'id':DID,'order_id':OID,'rider_id':RID,'status':'INICIADA'})
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--disable-dev-shm-usage']);context=browser.new_context(viewport={'width':1440,'height':1100},timezone_id='Asia/Tokyo',service_workers='block');context.set_default_timeout(15000)
        context.add_cookies([{'name':'auth-token','value':'synthetic-140','url':base}]);context.add_init_script("if(!localStorage.getItem('manager140-initialized')){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic-140');localStorage.setItem('refresh_token','synthetic-refresh-140');localStorage.setItem('manager140-initialized','yes');}")
        context.route_web_socket('**/*',lambda socket:None)
        def guard(route):
            req=route.request;p=urlparse(req.url);business=p.path.startswith('/api/v1/') or p.netloc!=urlparse(base).netloc;path=p.path.removeprefix('/api/v1');headers={'access-control-allow-origin':base,'access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'GET,OPTIONS,PATCH,POST'}
            def reply(data,status=200):route.fulfill(status=status,json=data,headers=headers)
            if req.method=='OPTIONS':reply({},204);return
            if not business:route.continue_();return
            if req.method=='GET':
                if path in ('/auth/me','/users/me'):reply({'id':ACTOR,'role':'GERENTE','is_active':True,'email':'manager140@example.test','first_name':'Manager','last_name':'140','created_at':'2026-11-01T00:00:00Z'})
                elif path=='/orders/'+OID:reads.append({'path':path,'status':state['order_status']});reply(state['row'] if state['order_status']==200 else {'detail':'Synthetic denied read'},state['order_status'])
                elif path=='/riders':reply({'detail':'Synthetic catalog unavailable'} if state['rider_error'] else [{'id':RID,'status':'ACTIVO','is_online':False,'first_name':'Catalog Rider','last_name':'140'}],503 if state['rider_error'] else 200)
                elif path=='/customer-collections/orders/'+OID:
                    row=state['row']
                    reply({'order_id':OID,'pricing':row['pricing'],'order_status':row['status'],'currency':'USD','collection_revision':0,'price_locked':False,'today':'2026-11-28','summary':{'currency':'USD','total_usd':'0.31','pending_usd':'0.00','verified_usd':'0.00','due_usd':'0.31','available_to_declare_usd':'0.31','refund_due_usd':'0.00','state':'SIN_COBROS','declaration_count':0,'review_count':0},'collections':[],'has_more':False,'ves_quotes':[],'scope':'manual_customer_collections','bank_integration_available':False} if state['collection_status']==200 else {'detail':'Synthetic collection read unavailable'},state['collection_status'])
                elif 'notifications' in path:reply({'items':[],'unread_count':0})
                elif 'alerts' in path:reply([])
                else:reply({'detail':'Synthetic optional financial section unavailable'},503)
                return
            if req.method=='PATCH' and path=='/orders/'+OID+'/assign':
                assert not writes and req.post_data_json=={'rider_id':RID};writes.append({'method':'PATCH','path':path});assigned();reply({'detail':'Synthetic lost acknowledgement'},503);return
            if req.method=='POST' and path=='/orders/'+OID+'/assign-auto':
                assert len(writes)==1;writes.append({'method':'POST','path':path});assigned();reply({'order_id':OID,'message':'Synthetic ACK','assigned_rider':{'id':RID,'name':'Do not infer this ACK name','distance_km':0},'other_candidates':0});return
            rejected.append({'method':req.method,'path':path});route.abort()
        context.route('**/*',guard);page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/manager/operations/orders/'+OID,wait_until='domcontentloaded')
        failure=page.get_by_role('dialog',name='Revisa la asignación',exact=True);expect(failure).to_be_visible();failure.get_by_role('button',name='Cerrar',exact=True).click()
        order=page.get_by_role('region',name='Orden consultada',exact=True);expect(order).to_contain_text('Client 140');expect(order).to_contain_text('USD 0,31');expect(order).to_contain_text('Exact product 140');expect(page.get_by_text('Wrong compatibility product',exact=True)).to_have_count(0)
        expect(page.get_by_text('Coordenadas de recogida: 0, 0',exact=True)).to_be_visible();assert not writes
        passed('manager order, exact products and zero coordinates remain available after an independent rider read failure')
        state['rider_error']=False;page.get_by_role('button',name='Reintentar repartidores',exact=True).click();select=page.get_by_role('combobox',name='Seleccionar Repartidor',exact=True);expect(select).to_be_enabled();select.select_option(RID)
        card=page.get_by_role('region',name='Gestión verificada de asignación',exact=True)
        def shot(name):
            for width in (390,320):
                page.set_viewport_size({'width':width,'height':844});page.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
                for control in card.get_by_role('button').all():
                    control.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                    assert control.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}")
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                card.evaluate("e=>{for(let p=e.parentElement;p;p=p.parentElement){if(p.scrollHeight>p.clientHeight+1&&/(auto|scroll)/.test(getComputedStyle(p).overflowY)){p.scrollBy({top:e.getBoundingClientRect().top-88,behavior:'instant'});return;}}}")
                page.screenshot(path=str(args.artifacts_dir/(name+'-'+str(width)+'.png')),full_page=True,animations='disabled')
        shot('manager-assignment');passed('manager assignment controls fit 320/390px and remain unobstructed')
        page.get_by_role('button',name='Revisar asignación',exact=True).click();modal=page.get_by_role('dialog',name='Confirmar asignación',exact=True);expect(modal).to_be_visible();assert not writes
        box=modal.bounding_box();assert box and abs(box['x']+box['width']/2-page.viewport_size['width']/2)<3
        page.screenshot(path=str(args.artifacts_dir/'manager-confirmation-320.png'),full_page=False,animations='disabled')
        modal.get_by_role('button',name='Confirmar asignación',exact=True).click();failure=page.get_by_role('dialog',name='Revisa la asignación',exact=True);expect(failure).to_be_visible();failure.get_by_role('button',name='Cerrar',exact=True).click();expect(page.get_by_role('region',name='Asignación pendiente de revisión',exact=True)).to_be_visible();assert len(writes)==1
        passed('central explicit confirmation sends one PATCH and preserves the local marker after a lost committed reply')
        page.reload(wait_until='domcontentloaded');pending=page.get_by_role('region',name='Asignación pendiente de revisión',exact=True);expect(pending).to_be_visible();close=page.get_by_role('button',name='Cerrar recordatorio tras revisar',exact=True);expect(close).to_be_disabled();assert len(writes)==1
        with page.expect_response(lambda r:urlparse(r.url).path.endswith('/orders/'+OID) and r.request.method=='GET') as response:page.get_by_role('button',name='Consultar asignación actual',exact=True).click()
        assert response.value.status==200;expect(close).to_be_enabled();expect(order).to_contain_text('Server Rider 140');shot('manager-pending');assert len(writes)==1
        passed('reload and explicit GET recover the current assignment without repeating the PATCH')
        close.click();modal=page.get_by_role('dialog',name='Cerrar recordatorio de asignación',exact=True);modal.get_by_role('button',name='Ya revisé; cerrar recordatorio',exact=True).click();expect(pending).to_have_count(0);select=page.get_by_role('combobox',name='Seleccionar Repartidor',exact=True);select.select_option(RID);expect(page.get_by_role('button',name='Revisar reasignación',exact=True)).to_be_disabled();assert len(writes)==1
        passed('explicit local closure never mutates the order and cannot reassign the already selected rider')
        state['row']=fixture();page.reload(wait_until='domcontentloaded');expect(page.get_by_role('button',name='Revisar asignación automática',exact=True)).to_be_enabled();before=len(reads);page.get_by_role('button',name='Revisar asignación automática',exact=True).click();page.get_by_role('dialog',name='Confirmar asignación',exact=True).get_by_role('button',name='Confirmar asignación',exact=True).click();expect(page.get_by_role('dialog',name='Confirmar asignación',exact=True)).to_have_count(0);expect(order).to_contain_text('Server Rider 140');expect(page.get_by_role('region',name='Asignación pendiente de revisión',exact=True)).to_have_count(0);assert len(reads)>before and len(writes)==2;expect(page.get_by_text('Do not infer this ACK name',exact=True)).to_have_count(0)
        passed('automatic ACK is followed by a validated GET and displays canonical rider data without optimistic reconstruction')
        state['order_status']=403;page.get_by_role('button',name='Actualizar orden',exact=True).click();modal=page.get_by_role('dialog',name='Revisa la consulta de órdenes',exact=True);expect(modal).to_be_visible();modal.get_by_role('button',name='Cerrar',exact=True).click();expect(order).to_have_count(0);expect(page.get_by_role('region',name='Precio registrado de la orden',exact=True)).to_have_count(0);assert len(writes)==2
        state['order_status']=200;page.get_by_role('button',name='Reintentar',exact=True).click();expect(order).to_contain_text('Server Rider 140');passed('denied order reads retire private order and price until an explicit authorized query')
        # Keep optional financial data healthy while testing assignment errors.
        # Then fail only that financial read and verify its new central dialog.
        state['collection_status']=503
        page.get_by_role('button',name='Actualizar cobros',exact=True).click()
        financial_error=page.get_by_role('dialog',name='Revisa el cobro',exact=True)
        expect(financial_error).to_be_visible()
        expect(financial_error.get_by_role('alert')).to_contain_text('Synthetic collection read unavailable')
        page.wait_for_function("() => {const e=[...document.querySelectorAll('[role=dialog]')].find(e=>e.textContent.includes('Revisa el cobro'));if(!e)return false;const r=e.getBoundingClientRect();return Math.abs(r.x+r.width/2-innerWidth/2)<3;}")
        page.screenshot(path=str(args.artifacts_dir/'manager-financial-error-320.png'),animations='disabled')
        financial_error.get_by_role('button',name='Cerrar aviso de cobros',exact=True).click()
        assert len(writes)==2
        state['collection_status']=200
        page.get_by_role('button',name='Actualizar cobros',exact=True).click()
        expect(page.get_by_role('heading',name='Declarar un abono recibido',exact=True)).to_be_visible()
        assert len(writes)==2
        passed('independent collection outage is centered and recovers explicitly without affecting assignment or sending another mutation')
        assert not errors and not rejected and [w['method'] for w in writes]==['PATCH','POST'];passed('only the two allowed synthetic assignment writes occurred; no external traffic or browser exceptions')
        (args.artifacts_dir/'results.json').write_text(json.dumps({'synthetic_api':True,'actual_production_pages':True,'device_timezone':'Asia/Tokyo','checks':checks,'writes':writes,'rejected_mutations':rejected,'page_errors':errors},indent=2));browser.close()
    subprocess.run([sys.executable,str(Path(__file__).with_name('order-edit.browser.py')),'--base-url',base,'--chromium',args.chromium,'--artifacts-dir',str(args.artifacts_dir/'edit')],check=True)
if __name__=='__main__':main()
