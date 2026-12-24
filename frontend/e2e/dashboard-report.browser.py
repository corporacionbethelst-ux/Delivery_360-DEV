"""Production dashboard exports with synthetic API: coherent periods, errors and layout."""
import argparse
import csv
from datetime import date,timedelta
import io
import json
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from playwright.sync_api import sync_playwright,expect

OWNER='11111111-1111-4111-8111-111111111111'

def fixture(days=7):
    last=date(2026,12,30);first=last-timedelta(days=days-1)
    return dict(summary=dict(orders_created=days*5,completed_deliveries=days*2,cancelled_orders=0,pending_orders=3,in_progress_orders=2,active_deliveries=1,riders_online=2,available_riders=1,active_shifts=1,open_alerts=0,active_users=3,avg_delivery_minutes=None,valid_duration_count=0,sla_percent=None,sla_known_count=0,sla_unknown_count=days*2),
                series=[dict(date=(first+timedelta(days=i)).isoformat(),orders_created=5,completed_deliveries=2) for i in range(days)],
                period_start=first.isoformat()+'T04:00:00Z',period_end='2026-12-30T16:00:00Z',generated_at='2026-12-30T16:00:00Z',timezone='America/Caracas',
                pending_orders=[dict(id=OWNER,number='PRIVATE-ORDER',status='PENDIENTE',address='private-destination',priority=None)],riders_online=[],queue_truncated=False,positions_truncated=False,source='database_snapshot',financials_available=False)

def expected(snapshot):
    s=snapshot['summary']
    return dict(schema='delivery360.operational-summary',version=1,source='database_snapshot',
                period=dict(start=snapshot['period_start'],end_exclusive=snapshot['period_end'],timezone=snapshot['timezone'],generated_at=snapshot['generated_at']),
                period_cohorts={key:s[key] for key in ['orders_created','completed_deliveries','sla_percent','sla_known_count','sla_unknown_count','avg_delivery_minutes','valid_duration_count']},
                current_state={key:s[key] for key in ['pending_orders','in_progress_orders','active_deliveries','riders_online','available_riders','active_shifts','open_alerts']},
                daily_activity=snapshot['series'],financials_included=False,identities_included=False,acceptance_verified=False)

def save(page,directory,name,snapshot):
    with page.expect_download() as event:page.get_by_role('button',name='Descargar resumen JSON',exact=True).click()
    download=event.value;assert download.failure() is None;path=directory/name;download.save_as(path)
    text=path.read_text();assert json.loads(text)==expected(snapshot)
    assert 'private-destination' not in text and 'PRIVATE-ORDER' not in text and OWNER not in text
    return len(snapshot['series'])

def bounded(page):
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    control=page.get_by_role('button',name='Descargar resumen JSON',exact=True);control.scroll_into_view_if_needed()
    assert control.evaluate('e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.width>=40&&r.top>=0&&r.bottom<=innerHeight}')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-url',default='http://127.0.0.1:3072');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);a=p.parse_args();base=a.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');a.artifacts_dir.mkdir(parents=True,exist_ok=True)
    checks,errors,writes,downloads,screens=[],[],[],[],[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for role in ('SUPERADMIN','GERENTE','OPERADOR'):
            for width in (320,390,1280):
                mode='operator' if role=='OPERADOR' else 'manager';state={'invalid':False,'hold':False,'pending':None};reads=[]
                c=browser.new_context(viewport=dict(width=width,height=844),locale='es-VE',timezone_id='America/Caracas',reduced_motion='reduce',service_workers='block',accept_downloads=True);c.set_default_timeout(20000)
                c.add_cookies([dict(name='auth-token',value='synthetic230',url=base)]);c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic230');localStorage.setItem('refresh_token','refresh230');");c.route_web_socket('**/*',lambda _:None)
                def route(r):
                    q=r.request;u=urlparse(q.url);path=u.path.rstrip('/');headers={'access-control-allow-origin':base,'access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'GET,OPTIONS'}
                    if q.method=='OPTIONS':r.fulfill(status=204,headers=headers)
                    elif q.method!='GET':writes.append(dict(method=q.method,path=path));r.abort()
                    elif path.endswith(('/auth/me','/users/me')):r.fulfill(json=dict(id=OWNER,role=role,is_active=True,email='dashboard@example.test',first_name='Prueba',last_name='Panel'),headers=headers)
                    elif path=='/api/v1/dashboard/'+mode:
                        days=int(parse_qs(u.query)['days'][0]);reads.append(days)
                        if state['hold']:state['pending']=r;return
                        value=fixture(days)
                        if state['invalid']:
                            missing=value['series'].pop(0);value['series'][0]['orders_created']+=missing['orders_created'];value['series'][0]['completed_deliveries']+=missing['completed_deliveries']
                        r.fulfill(json=value,headers=headers)
                    elif path.startswith('/api/v1/') or u.netloc!=urlparse(base).netloc:r.fulfill(json=dict(items=[],unread_count=0),headers=headers)
                    else:r.continue_()
                c.route('**/*',route);page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/'+mode,wait_until='domcontentloaded');expect(page.get_by_test_id('Pedidos creados')).to_have_text('35')
                count=len(reads);name=f'daily-{role}-{width}-7.json';save(page,a.artifacts_dir,name,fixture());downloads.append(name);assert len(reads)==count;bounded(page)
                name=f'panel-{role}-{width}.png';page.screenshot(path=str(a.artifacts_dir/name),animations='disabled');screens.append(name);checks.append(f'{role}:{width}: displayed aggregate JSON without extra HTTP or private details')
                state['hold']=True;page.get_by_role('button',name='Actualizar',exact=True).click();expect(page.get_by_role('button',name='Descargar resumen JSON',exact=True)).to_be_disabled();expect(page.get_by_test_id('Pedidos creados')).to_have_count(0)
                page.wait_for_function('document.querySelectorAll("[role=status]").length>0')
                for _ in range(100):
                    if state['pending'] is not None:break
                    page.wait_for_timeout(20)
                assert state['pending'] is not None;state['pending'].fulfill(json=fixture(7));state['hold']=False
                expect(page.get_by_test_id('Pedidos creados')).to_have_text('35');page.get_by_label('Período',exact=True).select_option('30');expect(page.get_by_test_id('Pedidos creados')).to_have_text('150');count=len(reads);name=f'daily-{role}-{width}-30.json';save(page,a.artifacts_dir,name,fixture(30));downloads.append(name);assert len(reads)==count;checks.append(f'{role}:{width}: period replacement hides previous snapshot and exports a complete30day report')
                state['invalid']=True;page.get_by_role('button',name='Actualizar',exact=True).click();d=page.get_by_role('dialog',name='No se pudo cargar el panel',exact=True);expect(d).to_be_visible();expect(d).to_contain_text('No se pudieron consultar');name=f'error-{role}-{width}.png';page.screenshot(path=str(a.artifacts_dir/name),animations='disabled');screens.append(name)
                for button in d.locator('button').all():
                    button.scroll_into_view_if_needed();assert button.evaluate('e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight}')
                state['invalid']=False;d.get_by_role('button',name='Actualizar',exact=True).click();expect(page.get_by_test_id('Pedidos creados')).to_have_text('150');bounded(page);checks.append(f'{role}:{width}: omitted calendar day rejected with central recovery dialog');c.close()
        browser.close()
    assert len(checks)==27 and len(downloads)==18 and len(screens)==18 and not writes and not errors
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,downloads=downloads,screenshots=screens,business_writes=writes,page_errors=errors,synthetic_api=True),indent=2)+'\n');print('PASS27 report checks;18complete JSON;18captures;no business writes')
if __name__=='__main__':main()
