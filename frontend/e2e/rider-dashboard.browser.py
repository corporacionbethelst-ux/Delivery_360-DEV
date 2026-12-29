"""Synthetic dashboard reads, independent cuts and private recovery without GPS writes."""
import argparse,json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-url',default='http://127.0.0.1:3143');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',required=True,type=Path);args=p.parse_args();base=args.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');args.artifacts_dir.mkdir(parents=True,exist_ok=True)
    fixture=json.loads((Path(__file__).resolve().parents[1]/'test-fixtures/rider-exact.json').read_text());report=fixture['report'];balance=fixture['balance'];owner=report['user_id'];rider=report['rider_id'];state={'mode':'ready','held':None,'report_reads':0};writes=[];errors=[];checks=[]
    profile={'id':rider,'user_id':owner,'status':'ACTIVO','is_online':True}
    next_order={'id':'00000000-0000-4000-a000-000000000314','status':'ASIGNADO','assigned_rider_id':rider,'external_id':'PANEL-314-'+'A'*80,'delivery_address':'Dirección de prueba '+'C'*180,'currency':'USD','total_amount':10}
    overview={'schema':1,'scope':'own_operational_orders','owner_rider_id':rider,'active_count':1,'delivered_today_count':2,'next_order':next_order,'timezone':'America/Caracas','period_start':report['generated_at'],'period_end':report['generated_at'],'generated_at':report['generated_at']}
    def passed(message):checks.append(message);print('passed:',message,flush=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);context=browser.new_context(viewport={'width':1440,'height':1100},timezone_id='Pacific/Honolulu',service_workers='block');context.add_cookies([{'name':'auth-token','value':'synthetic-panel','url':base}]);context.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic-panel');localStorage.setItem('refresh_token','synthetic-refresh');window.__gpsCalls=0;Object.defineProperty(navigator,'geolocation',{configurable:true,value:{getCurrentPosition(){window.__gpsCalls++},watchPosition(){window.__gpsCalls++;return 0},clearWatch(){}}});");context.route_web_socket('**/*',lambda socket:None)
        def intercept(route):
            req=route.request;path=urlparse(req.url).path
            if path.endswith(('/auth/me','/users/me')):route.fulfill(json={'id':owner,'role':'REPARTIDOR','is_active':True,'email':'synthetic@example.test','first_name':'Ana','last_name':'Prueba'})
            elif req.method not in ('GET','OPTIONS'):writes.append(path);route.abort()
            elif path=='/api/v1/riders/me':route.fulfill(status=503 if state['mode']=='profile_down' else 403 if state['mode']=='denied' else 200,json={'detail':'PRIVATE_INTERNAL_VALUE'} if state['mode'] in ('profile_down','denied') else profile)
            elif path=='/api/v1/financial/riders/me/report':
                state['report_reads']+=1
                if state['mode']=='holding':state['held']=route
                else:route.fulfill(status=503 if state['mode']=='report_down' else 200,json={'detail':'PRIVATE_INTERNAL_VALUE'} if state['mode']=='report_down' else report)
            elif path=='/api/v1/payouts/balance/exact':route.fulfill(json=balance)
            elif path=='/api/v1/orders/my/overview':route.fulfill(json=overview)
            elif path.startswith('/api/'):route.fulfill(json={'items':[],'unread_count':0})
            else:route.continue_()
        context.route('**/*',intercept);page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/rider',wait_until='domcontentloaded');scope=page.get_by_role('region',name='Cortes de las consultas del panel');expect(scope).to_be_visible();expect(scope.locator('time').nth(0)).to_have_attribute('datetime',report['generated_at']);expect(scope.locator('time').nth(1)).to_have_attribute('datetime',balance['generated_at']);expect(page.get_by_text('En línea; ubicación pausada',exact=True)).to_be_visible();assert page.evaluate('window.__gpsCalls')==0 and not writes;passed('owner-scoped dashboard keeps exact independent report/balance clocks and observing online never requests GPS')
        for width in (1440,390,320):
            page.set_viewport_size({'width':width,'height':950});scope.scroll_into_view_if_needed();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.screenshot(path=str(args.artifacts_dir/f'panel-{width}.png'),animations='disabled')
        passed('colored cards, separate cuts and long next-order references fit 1440/390/320 pixel layouts')
        initial=state['report_reads'];state['mode']='holding';page.evaluate("() => {const b=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='Actualizar');b.click();b.click();}");expect(page.get_by_role('button',name='Ver Ruta',exact=True)).to_be_disabled();
        for _ in range(60):
            if state['held'] is not None:break
            page.wait_for_timeout(50)
        assert state['report_reads']==initial+1 and state['held'] is not None;assert scope.locator('time').count()==2;state['mode']='ready';state['held'].fulfill(json=report);expect(page.get_by_role('button',name='Actualizar',exact=True)).to_be_enabled();expect(page.get_by_role('button',name='Ver Ruta',exact=True)).to_be_enabled();passed('one admitted refresh keeps the visible panel and disables the previous route while its result is pending')
        state['mode']='report_down';page.get_by_role('button',name='Actualizar',exact=True).click();modal=page.get_by_role('dialog',name='Cifras USD por confirmar',exact=True);expect(modal).to_be_visible();assert page.locator('[role=dialog]').count()==1;assert page.locator('section[aria-label="Cortes de las consultas del panel"] time').count()==1;page.screenshot(path=str(args.artifacts_dir/'panel-money-error-320.png'),animations='disabled');state['mode']='ready';modal.get_by_role('button',name='Reintentar',exact=True).click();expect(modal).to_have_count(0);expect(scope.locator('time')).to_have_count(2);passed('a missing financial report is not zero; one centered dialog recovers with GET while the independent balance remains confirmed')
        state['mode']='profile_down';page.get_by_role('button',name='Actualizar',exact=True).click();modal=page.get_by_role('dialog',name='Panel por confirmar',exact=True);expect(modal).to_be_visible();assert page.locator('section[aria-label="Cortes de las consultas del panel"] time').count()==2;modal.get_by_role('button',name='Volver',exact=True).click();expect(page.get_by_role('button',name='Ver Ruta',exact=True)).to_be_disabled();expect(page.get_by_text('En línea; ubicación pausada',exact=True)).to_be_visible();assert page.evaluate('window.__gpsCalls')==0;state['mode']='ready';page.get_by_role('button',name='Reintentar consulta',exact=True).click();expect(page.get_by_role('button',name='Ver Ruta',exact=True)).to_be_enabled();passed('a transient profile failure marks the last cut as stale without resetting the local location intent or reopening GPS')
        state['mode']='denied';page.get_by_role('button',name='Actualizar',exact=True).click();modal=page.get_by_role('dialog',name='Panel por confirmar',exact=True);expect(modal).to_be_visible();assert page.locator('section[aria-label="Cortes de las consultas del panel"] time').count()==0;assert page.locator('button').filter(has_text='Ver Ruta').count()==0;expect(page.get_by_text('PRIVATE_INTERNAL_VALUE',exact=True)).to_have_count(0);expect(page.get_by_text('Desconectado',exact=True)).to_have_count(0);assert not writes and not errors and page.evaluate('window.__gpsCalls')==0;passed('forbidden profile read retires private values and GPS identity without claiming a server disconnect or issuing a write')
        context.close();browser.close()
    (args.artifacts_dir/'results.json').write_text(json.dumps({'synthetic_api':True,'real_business_writes':False,'checks':checks,'unexpected_writes':writes,'page_errors':errors},indent=2))
if __name__=='__main__':main()
