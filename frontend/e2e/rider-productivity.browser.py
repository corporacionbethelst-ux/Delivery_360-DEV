"""Synthetic private productivity reads, stale cuts and GET-only recovery."""
import argparse,json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-url',default='http://127.0.0.1:3133');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',required=True,type=Path);args=p.parse_args();base=args.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');args.artifacts_dir.mkdir(parents=True,exist_ok=True)
    report=json.loads((Path(__file__).resolve().parents[1]/'test-fixtures/rider-exact.json').read_text())['report'];owner=report['user_id'];rider=report['rider_id'];state={'mode':'outage','history_reads':0};writes=[];errors=[];checks=[]
    profile={'id':rider,'user_id':owner,'status':'ACTIVO','is_online':False,'level':None,'total_points':None}
    orders=[{'id':'00000000-0000-4000-a000-000000000313','status':'ENTREGADO','assigned_rider_id':rider,'created_at':None,'delivered_at':None,'sla_deadline':None}]
    def passed(message):checks.append(message);print('passed:',message,flush=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);context=browser.new_context(viewport={'width':1440,'height':1100},timezone_id='Pacific/Honolulu',service_workers='block');context.add_cookies([{'name':'auth-token','value':'synthetic-productivity','url':base}]);context.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic-productivity');localStorage.setItem('refresh_token','synthetic-refresh');");context.route_web_socket('**/*',lambda socket:None)
        def intercept(route):
            req=route.request;path=urlparse(req.url).path
            if path.endswith(('/auth/me','/users/me')):route.fulfill(json={'id':owner,'role':'REPARTIDOR','is_active':True,'email':'synthetic@example.test','first_name':'Ana','last_name':'Prueba'})
            elif req.method not in ('GET','OPTIONS'):writes.append(path);route.abort()
            elif path=='/api/v1/riders/me':route.fulfill(json=profile)
            elif path=='/api/v1/financial/riders/me/report':route.fulfill(status=503 if state['mode']=='outage' else 403 if state['mode']=='denied' else 200,json={'detail':'PRIVATE_INTERNAL_VALUE'} if state['mode'] in ('outage','denied') else report)
            elif path=='/api/v1/orders':route.fulfill(json=orders)
            elif path=='/api/v1/deliveries/my/completed':
                state['history_reads']+=1;route.fulfill(json={'version':1,'scope':'own_completed_deliveries','owner_rider_id':rider,'items':[],'total':0,'undated_count':0,'limit':10,'offset':0,'timezone':'America/Caracas','generated_at':report['generated_at']})
            elif path.startswith('/api/'):route.fulfill(json={'items':[],'unread_count':0})
            else:route.continue_()
        context.route('**/*',intercept);page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/rider/productivity',wait_until='domcontentloaded');modal=page.get_by_role('dialog',name='Productividad por confirmar',exact=True);expect(modal).to_be_visible();expect(page.get_by_role('region',name='Alcance de la productividad')).to_have_count(0);assert state['history_reads']==0;state['mode']='ready';modal.get_by_role('button',name='Consultar de nuevo',exact=True).click();scope=page.get_by_role('region',name='Alcance de la productividad');expect(scope).to_be_visible();expect(scope).to_contain_text('1 no tienen duración evaluable y 1 no tienen fecha');expect(scope).to_contain_text('no constituyen una instantánea conjunta');expect(scope.locator('time')).to_have_attribute('datetime',report['generated_at']);passed('initial outage is unknown activity and GET recovery validates ownership, unknown clocks and independent financial cutoff')
        expect(page.get_by_text('No hay entregas completadas registradas en este corte.',exact=True)).to_be_visible();initial=state['history_reads']
        for width in (1440,390,320):
            page.set_viewport_size({'width':width,'height':950});scope.scroll_into_view_if_needed();expect(page.locator('svg.recharts-surface')).to_have_count(2);assert all(svg.bounding_box()['width']>100 and svg.bounding_box()['height']>100 for svg in page.locator('svg.recharts-surface').all());assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.screenshot(path=str(args.artifacts_dir/f'productivity-{width}.png'),animations='disabled')
        passed('charts, legends, unknown clocks and exact credits fit desktop and 390/320 pixel layouts')
        state['mode']='outage';page.get_by_role('button',name='Actualizar Datos',exact=True).click();expect(modal).to_be_visible();assert state['history_reads']==initial;assert page.locator('section[aria-label="Alcance de la productividad"]').count()==1;page.screenshot(path=str(args.artifacts_dir/'productivity-error-320.png'),animations='disabled');modal.get_by_role('button',name='Volver',exact=True).click();expect(page.get_by_text('Última consulta conservada; actualización por confirmar.',exact=False)).to_be_visible();state['mode']='ready';page.get_by_role('button',name='Reintentar consulta',exact=True).click();expect(page.get_by_role('button',name='Actualizar Datos',exact=True)).to_be_enabled();assert state['history_reads']==initial;passed('transient failure keeps the previous private cut and history mounted, with explicit modal retry and no duplicate history reads')
        state['mode']='denied';page.get_by_role('button',name='Actualizar Datos',exact=True).click();expect(modal).to_be_visible();assert page.locator('section[aria-label="Alcance de la productividad"]').count()==0;assert page.locator('section[aria-label="Historial confirmado de entregas"]').count()==0;expect(page.get_by_text('PRIVATE_INTERNAL_VALUE',exact=True)).to_have_count(0);passed('forbidden refresh retires private charts and history without exposing the server error')
        state['mode']='ready';profile['user_id']=rider;modal.get_by_role('button',name='Consultar de nuevo',exact=True).click();expect(modal).to_be_visible();expect(modal.get_by_role('button',name='Consultar de nuevo',exact=True)).to_be_enabled();assert page.locator('section[aria-label="Alcance de la productividad"]').count()==0;assert not writes and not errors;passed('a contradictory owner cannot restore productivity or trigger a business write')
        context.close();browser.close()
    (args.artifacts_dir/'results.json').write_text(json.dumps({'synthetic_api':True,'real_business_writes':False,'checks':checks,'unexpected_writes':writes,'page_errors':errors},indent=2))
if __name__=='__main__':main()
