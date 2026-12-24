"""Real lost-response registration, tombstone replay and retained recovery evidence."""
import argparse,importlib.util,json,sys,time
from pathlib import Path
from uuid import UUID
from urllib.parse import urlparse
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES,verify_target
from playwright.sync_api import sync_playwright

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);p.add_argument('--wait-request-window',action='store_true');a=p.parse_args();tool=Recovery();verify_target(tool)
    if a.wait_request_window:
        for _ in range(61):time.sleep(1)
    a.artifacts_dir.mkdir(parents=True,exist_ok=True);spec=importlib.util.spec_from_file_location('vehicle_ui',Path(__file__).with_name('vehicle-registration.browser.py'));ui=importlib.util.module_from_spec(spec);spec.loader.exec_module(ui)
    tables=OPERATIONAL_TABLES|{'audit_logs'};all_before=tool.source_tables();before={t:all_before[t] for t in sorted(tables)};accounts=json.loads(local_test.ACCOUNTS.read_text());base='http://localhost:'+str(tool.source['web_port']);api='http://localhost:'+str(tool.source['api_port'])+'/api/v1';checks,downloads,screens,errors,rejected,receipts=[],[],[],[],[],[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for role in ('SUPERADMIN','GERENTE'):
            c=browser.new_context(viewport=dict(width=320,height=844),locale='es-VE',reduced_motion='reduce',service_workers='block',accept_downloads=True);c.set_default_timeout(20000);account=accounts[role]
            def login():
                r=c.request.post(api+'/auth/login',form=dict(username=account['email'],password=account['password']),max_redirects=0);assert r.status==200;return r.json()
            pair=login();h={'Authorization':'Bearer '+pair['access_token']};me=c.request.get(api+'/auth/me',headers=h,max_redirects=0);assert me.status==200 and me.json()['role']==role;actor=me.json()['id']
            c.add_cookies([dict(name='auth-token',value=pair['access_token'],url=base)]);c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"+json.dumps(pair['access_token'])+");localStorage.setItem('refresh_token',"+json.dumps(pair['refresh_token'])+");");c.route_web_socket('**/*',lambda _:None);page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)));state={'posts':[],'gets':[],'receipt':None,'saved_before_post':False,'plate':None}
            def guard(route):
                q=route.request;u=urlparse(q.url);path=u.path.rstrip('/')
                if u.hostname not in ('localhost','127.0.0.1') or u.port not in (tool.source['api_port'],tool.source['web_port']):rejected.append('external');route.abort();return
                if q.method=='POST' and path=='/api/v1/vehicles/creation':
                    key=str(UUID(q.headers['idempotency-key']));payload=q.post_data_json;assert payload['plate']==state['plate'] and payload['plate'].startswith('T250');saved=page.evaluate("actor=>JSON.parse(sessionStorage.getItem('delivery360.vehicle-creation.v1:'+actor))",actor);state['saved_before_post']=saved['request_key']==key and saved['actor_id']==actor;assert state['saved_before_post'];state['posts'].append(dict(key=key,payload=payload));r=route.fetch(max_redirects=0);assert r.status==201;state['receipt']=r.json();assert state['receipt']['actor_id']==actor and state['receipt']['original']==payload;route.abort('failed');return
                if q.method=='GET' and path.startswith('/api/v1/vehicles/creation/'):state['gets'].append(path)
                if path.startswith('/api/v1/') and q.method not in ('GET','OPTIONS') and path not in ('/api/v1/auth/refresh','/api/v1/auth/logout','/api/v1/notifications/read','/api/v1/notifications/read-all'):rejected.append(dict(method=q.method,path=path));route.abort();return
                route.continue_()
            c.route('**/*',guard)
            try:
                out=ui.exercise(page,base,a.artifacts_dir,actor,role,320,state);checks+=out['checks'];downloads+=out['downloads'];screens+=out['screenshots']
            finally:
                if state['receipt']:
                    # Only the UUID allocated by this fixture and its own plate may be removed.
                    vid=str(UUID(state['receipt']['vehicle_id']));plate=state['plate'];assert plate.startswith('T250') and plate.isalnum()
                    assert tool.source_sql("SELECT plate FROM vehicles WHERE id='"+vid+"'").strip()==plate
                    tool.source_sql("DELETE FROM vehicles WHERE id='"+vid+"' AND plate='"+plate+"'")
                    tool.source_sql("DELETE FROM audit_logs WHERE resource_type='Vehicle' AND resource_id='"+vid+"'")
            pair=login();h={'Authorization':'Bearer '+pair['access_token'],'Idempotency-Key':state['receipt']['request_key']};r=c.request.post(api+'/vehicles/creation',headers=h,data=state['receipt']['original'],max_redirects=0);assert r.status==201 and r.json()==state['receipt'];assert tool.source_sql("SELECT count(*) FROM vehicles WHERE id='"+vid+"'").strip()=='0';receipts.append(state['receipt']);c.close()
        browser.close()
    after=tool.source_tables();assert all(after[t]==v for t,v in before.items()) and not errors and not rejected;assert after['vehicle_creation_receipts']['rows']==all_before['vehicle_creation_receipts']['rows']+2;checks+=['all28original protected tables unchanged','two original receipts retained after fixture deletion without recreation'];assert len(checks)==14 and len(downloads)==4 and len(screens)==4
    (a.artifacts_dir/'retained-receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,downloads=downloads,screenshots=screens,page_errors=errors,rejected=rejected,real_api=True,protected_before=before,protected_after={t:after[t] for t in before},retained_receipts=2,receipt_table_before=all_before['vehicle_creation_receipts'],receipt_table_after=after['vehicle_creation_receipts']),indent=2)+'\n');print('PASS14 real vehicle receipt checks;4downloads;28tables unchanged;2retained tombstones')
if __name__=='__main__':main()
