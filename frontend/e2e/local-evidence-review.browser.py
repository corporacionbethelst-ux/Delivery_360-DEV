"""Review local declarations and actual dashboard files with real manager sessions."""
import argparse,importlib.util,json,sys,time
from pathlib import Path
from urllib.parse import urlparse
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES,verify_target
from playwright.sync_api import sync_playwright,expect

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);p.add_argument('--dashboard-dir',type=Path,required=True);p.add_argument('--revision',required=True);p.add_argument('--wait-request-window',action='store_true');a=p.parse_args();tool=Recovery();verify_target(tool)
    if a.wait_request_window:
        for _ in range(61):time.sleep(1)
    a.artifacts_dir.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('evidence_ui',Path(__file__).with_name('evidence-review.browser.py'));ui=importlib.util.module_from_spec(spec);spec.loader.exec_module(ui)
    source=tool.source_tables();tables=OPERATIONAL_TABLES|{'audit_logs'};assert tables<=source.keys();before={t:source[t] for t in sorted(tables)};accounts=json.loads(local_test.ACCOUNTS.read_text());base='http://localhost:'+str(tool.source['web_port']);api='http://localhost:'+str(tool.source['api_port'])+'/api/v1';checks,downloads,screens,errors,writes,rejected,capacity_downloads,coverage_downloads,retest_downloads=[],[],[],[],[],[],[],[],[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for role in ('SUPERADMIN','GERENTE'):
            operational=json.loads((a.dashboard_dir/f'report-{role}-7.json').read_text())
            for width in (320,390):
                c=browser.new_context(viewport=dict(width=width,height=844),locale='es-VE',reduced_motion='reduce',accept_downloads=True,service_workers='block');c.set_default_timeout(20000);account=accounts[role]
                r=c.request.post(api+'/auth/login',form=dict(username=account['email'],password=account['password']),max_redirects=0);assert r.status==200;pair=r.json();me=c.request.get(api+'/auth/me',headers={'Authorization':'Bearer '+pair['access_token']},max_redirects=0);assert me.status==200 and me.json()['role']==role
                c.add_cookies([dict(name='auth-token',value=pair['access_token'],url=base)]);c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"+json.dumps(pair['access_token'])+");localStorage.setItem('refresh_token',"+json.dumps(pair['refresh_token'])+");");c.route_web_socket('**/*',lambda _:None)
                def guard(route):
                    q=route.request;u=urlparse(q.url);path=u.path.rstrip('/')
                    if u.hostname not in ('localhost','127.0.0.1') or u.port not in (tool.source['web_port'],tool.source['api_port']):rejected.append('external');route.abort();return
                    if path.startswith('/api/v1/') and q.method not in ('GET','OPTIONS') and path not in ('/api/v1/auth/login','/api/v1/auth/refresh','/api/v1/auth/logout','/api/v1/notifications/read','/api/v1/notifications/read-all'):writes.append(dict(method=q.method,path=path));route.abort();return
                    route.continue_()
                c.route('**/*',guard);page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/manager/admin/review',wait_until='domcontentloaded');expect(page.get_by_role('heading',name='Revisión de evidencias locales',exact=True)).to_be_visible();out=ui.exercise(page,a.artifacts_dir,a.revision,operational,role,width);checks+=out['checks'];downloads+=out['downloads'];screens+=out['screenshots'];capacity_downloads+=out['capacity_downloads'];coverage_downloads+=out['coverage_downloads'];retest_downloads+=out['retest_downloads'];c.close()
        browser.close()
    after=tool.source_tables();assert all(after[t]==v for t,v in before.items()) and not errors and not writes and not rejected;checks.append('all28protected original tables unchanged');assert len(checks)==73 and len(downloads)==16 and len(capacity_downloads)==4 and len(coverage_downloads)==12 and len(retest_downloads)==8 and len(screens)==32
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,downloads=downloads,capacity_downloads=capacity_downloads,coverage_downloads=coverage_downloads,retest_downloads=retest_downloads,capacity_summary_source='synthetic_aggregate_ui_fixture',capacity_measurement_performed=False,screenshots=screens,page_errors=errors,business_writes=writes,rejected=rejected,real_api=True,protected_before=before,protected_after={t:after[t] for t in before},source_revision=a.revision),indent=2)+'\n');print('PASS73 real evidence review checks;16prior+4capacity+12coverage+8retest downloads;28protected tables unchanged')
if __name__=='__main__':main()
