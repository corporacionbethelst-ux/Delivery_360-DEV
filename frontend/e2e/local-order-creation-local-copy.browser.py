"""Close real application tabs and recover actor-owned lookup keys from native IndexedDB."""
import argparse,importlib.util,json,sys,time
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES,verify_target
from playwright.sync_api import sync_playwright,expect

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);p.add_argument('--pricing-results',type=Path,required=True);p.add_argument('--wait-request-window',action='store_true');a=p.parse_args();tool=Recovery();verify_target(tool)
    if a.wait_request_window:
        for _ in range(61):time.sleep(1)
    a.artifacts_dir.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('lookup_copy_storage',Path(__file__).with_name('order-creation-local-copy.browser.py'));helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    fixture=json.loads(a.pricing_results.read_text());receipt=fixture['creation_receipt'];owner,key,oid=receipt['actor_id'],fixture['request_key'],fixture['order_id'];reference=dict(format='delivery360.order-creation-lookup',version=1,actor_id=owner,request_key=key)
    for value in (owner,key,oid):assert str(UUID(value))==value
    assert receipt['request_key']==key and receipt['order_id']==oid and receipt['pricing']['total']=='0.50'
    assert tool.source_sql(f"SELECT count(*) FROM order_creation_receipts WHERE actor_id='{owner}'::uuid AND request_key='{key}'::uuid AND order_id='{oid}'::uuid")=='1'
    tables=OPERATIONAL_TABLES|{'audit_logs'};before=tool.source_tables();assert tables<=before.keys();before={t:before[t] for t in sorted(tables)}
    accounts=json.loads(local_test.ACCOUNTS.read_text());base='http://localhost:'+str(tool.source['web_port']);api='http://localhost:'+str(tool.source['api_port'])+'/api/v1';slot='delivery360-order-creation-review-v1:'+owner;raw=json.dumps(dict(version=2,owner=owner,request_key=key));checks,errors,rejected,writes,requests,screens,records,downloads=[],[],[],[],[],[],[],[]
    def passed(s):checks.append(s);print('passed:',s,flush=True)
    passed('marked laboratory and original actor-owned creation fixture verified')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for width in (320,390):
            c=browser.new_context(viewport=dict(width=width,height=844),locale='es-VE',timezone_id='America/Caracas',reduced_motion='reduce',service_workers='block');c.set_default_timeout(20000)
            def guard(route):
                q=route.request;u=urlparse(q.url);path=u.path.rstrip('/')
                if u.hostname not in ('localhost','127.0.0.1') or u.port not in (tool.source['web_port'],tool.source['api_port']):rejected.append('external');route.abort();return
                if path.startswith('/api/v1/') and q.method not in ('GET','OPTIONS') and path not in ('/api/v1/auth/login','/api/v1/auth/refresh','/api/v1/auth/logout','/api/v1/notifications/read','/api/v1/notifications/read-all'):writes.append(dict(method=q.method,path=path));route.abort();return
                route.continue_()
            c.route('**/*',guard);c.on('request',lambda q:requests.append(dict(method=q.method,path=urlparse(q.url).path)) if urlparse(q.url).path.startswith('/api/v1/orders/creation-requests/') else None)
            headers_by_role={}
            def page_for(role=None):
                page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
                if role:
                    account=accounts[role];r=c.request.post(api+'/auth/login',form=dict(username=account['email'],password=account['password']),max_redirects=0);assert r.status==200;pair=r.json();headers={'Authorization':'Bearer '+pair['access_token']};me=c.request.get(api+'/auth/me',headers=headers,max_redirects=0);assert me.status==200 and me.json()['role']==role
                    headers_by_role[role]=headers
                    c.add_cookies([dict(name='auth-token',value=pair['access_token'],url=base)])
                    page.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"+json.dumps(pair['access_token'])+");localStorage.setItem('refresh_token',"+json.dumps(pair['refresh_token'])+");")
                    if role=='SUPERADMIN':assert me.json()['id']==owner
                    else:assert me.json()['id']!=owner
                page.goto(base+'/manager/operations/orders/new',wait_until='domcontentloaded');return page
            page=page_for('SUPERADMIN')
            current=c.request.get(api+'/orders/'+oid,headers=headers_by_role['SUPERADMIN'],max_redirects=0);assert current.status==200 and current.json()['pricing']['total']=='0.70'
            page.evaluate('v=>sessionStorage.setItem(v[0],v[1])',[slot,raw]);page.reload(wait_until='domcontentloaded');start=len(requests)
            page.get_by_role('button',name='Conservar clave en este navegador',exact=True).click();d=page.get_by_role('dialog',name='Copia local de clave',exact=True);d.get_by_role('button',name='Conservar clave local',exact=True).click();expect(d.get_by_text('Clave conservada en este navegador para esta cuenta. No confirma que la orden exista.',exact=True)).to_be_visible()
            saved=helper.storage(page,owner);assert json.loads(saved)==reference and len(requests)==start and page.evaluate('k=>sessionStorage.getItem(k)',slot)==raw;records.append(dict(width=width,record=json.loads(saved)))
            file=f'local-copy-real-saved-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file);passed(f'{width}: minimal local key saved without HTTP or reminder changes')
            page.close();page=page_for();assert page.evaluate('k=>sessionStorage.getItem(k)',slot) is None
            def query_local(page):
                start=len(requests);page.get_by_role('button',name='Buscar creación por clave',exact=True).click();outer=page.get_by_role('dialog',name='Consultar creación de orden',exact=True);outer.get_by_role('button',name='Recuperar clave de este navegador',exact=True).click();d=page.get_by_role('dialog',name='Copia local de clave',exact=True);d.get_by_role('button',name='Leer clave local',exact=True).click();expect(d.get_by_role('status',name='Clave local leída')).to_contain_text(key);assert len(requests)==start
                d.get_by_role('button',name='Usar clave local para consultar',exact=True).click();expect(outer.get_by_label('Clave de creación a consultar',exact=True)).to_have_value(key);assert len(requests)==start and page.evaluate('k=>sessionStorage.getItem(k)',slot) is None
                with page.expect_response(lambda r:r.request.method=='GET' and urlparse(r.url).path=='/api/v1/orders/creation-requests/'+key) as response:outer.get_by_role('button',name='Consultar creación',exact=True).click()
                assert response.value.status==200 and response.value.json()==receipt and len(requests)==start+1
                result=outer.get_by_role('status',name='Creación original verificada');expect(result).to_contain_text('USD 0,50');expect(result).not_to_contain_text('USD 0,70');result.get_by_text('USD 0,50',exact=True).scroll_into_view_if_needed();return outer
            outer=query_local(page);assert helper.storage(page,owner)==saved
            file=f'local-copy-real-reopened-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file);passed(f'{width}: a new tab without a reminder reads and applies locally before one explicit GET of the original receipt')
            if width==390:
                page.close();page=page_for('GERENTE');start=len(requests);page.get_by_role('button',name='Buscar creación por clave',exact=True).click();page.get_by_role('dialog',name='Consultar creación de orden',exact=True).get_by_role('button',name='Recuperar clave de este navegador',exact=True).click();d=page.get_by_role('dialog',name='Copia local de clave',exact=True);d.get_by_role('button',name='Leer clave local',exact=True).click();expect(d.get_by_text('No hay una clave conservada para esta cuenta en este navegador.',exact=True)).to_be_visible();assert len(requests)==start and helper.storage(page,owner)==saved
                file='local-copy-real-foreign-390.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file);passed('another account in the same browser cannot read or replace the original local key')
                page.close();page=page_for('SUPERADMIN');assert page.evaluate('k=>sessionStorage.getItem(k)',slot) is None;outer=query_local(page)
            outer.get_by_role('button',name='Revisar copia local de clave',exact=True).click();d=page.get_by_role('dialog',name='Copia local de clave',exact=True);d.get_by_role('button',name='Leer clave local',exact=True).click();expect(d.get_by_role('status',name='Clave local leída')).to_contain_text(key);start=len(requests);d.get_by_role('button',name='Retirar copia local verificada',exact=True).click();expect(d.get_by_text('Copia local retirada. El comprobante del servidor y el recordatorio de la pestaña se conservan.',exact=True)).to_be_visible();assert helper.storage(page,owner) is None and len(requests)==start and page.evaluate('k=>sessionStorage.getItem(k)',slot) is None and page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            file=f'local-copy-real-removed-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file);passed(f'{width}: only the local key matching the complete receipt is retired without HTTP or reminder writes')
            if width==320:
                reviewed_key=str(__import__('uuid').uuid4());reviewed_reference={**reference,'request_key':reviewed_key};reviewed_raw=json.dumps(dict(version=2,owner=owner,request_key=reviewed_key));page.evaluate('v=>sessionStorage.setItem(v[0],v[1])',[slot,reviewed_raw]);page.reload(wait_until='domcontentloaded');start=len(requests)
                page.get_by_role('button',name='Conservar clave en este navegador',exact=True).click();d=page.get_by_role('dialog',name='Copia local de clave',exact=True);d.get_by_role('button',name='Conservar clave local',exact=True).click();expect(d.get_by_text('Clave conservada en este navegador para esta cuenta. No confirma que la orden exista.',exact=True)).to_be_visible();d.get_by_role('button',name='Cerrar clave local',exact=True).click()
                page.get_by_role('button',name='Buscar creación por clave',exact=True).click();page.get_by_role('dialog',name='Consultar creación de orden',exact=True).get_by_role('button',name='Recuperar clave de este navegador',exact=True).click();d=page.get_by_role('dialog',name='Copia local de clave',exact=True);d.get_by_role('button',name='Leer clave local',exact=True).click();expect(d.get_by_role('status',name='Clave local leída')).to_contain_text(reviewed_key)
                with page.expect_download() as event:d.get_by_role('button',name='Guardar archivo de clave local',exact=True).click()
                item=event.value;assert item.failure() is None and item.suggested_filename==f'delivery360-clave-creacion-{reviewed_key}.json';target=a.artifacts_dir/'reviewed-local-key-320.json';item.save_as(target);assert json.loads(target.read_text())==reviewed_reference;downloads.append(dict(file=target.name,filename=item.suggested_filename,sha256=__import__('hashlib').sha256(target.read_bytes()).hexdigest(),reference=reviewed_reference))
                expect(d.get_by_role('button',name='Retirar referencia local tras revisar',exact=True)).to_be_disabled();d.get_by_role('checkbox',name='He guardado el archivo y revisado el resultado con un responsable.',exact=True).check();d.get_by_role('button',name='Retirar referencia local tras revisar',exact=True).click();expect(d.get_by_text('Referencia local retirada tras tu revisión. No confirma ni cancela una creación; el recordatorio de la pestaña se conserva.',exact=True)).to_be_visible();assert helper.storage(page,owner) is None and len(requests)==start and page.evaluate('k=>sessionStorage.getItem(k)',slot)==reviewed_raw
                file='local-copy-real-reviewed-320.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file);passed('manual reference retirement requires a real saved file and express review; no receipt query, cancellation or reminder clearing')
            c.close()
        browser.close()
    after=tool.source_tables();assert all(after[t]==v for t,v in before.items());assert not errors and not rejected and not writes and len(requests)==3 and all(q['method']=='GET' for q in requests)
    passed('all protected original table hashes remain unchanged with zero business writes')
    assert len(checks)==10 and len(screens)==8 and len(records)==2
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,screenshots=screens,records=records,downloads=downloads,observed_creation_requests=requests,page_errors=errors,rejected_writes=rejected,business_writes=writes,receipt_actor_id=owner,request_key=key,order_id=oid,original_total='0.50',current_total='0.70',fresh_tab_without_marker=True,import_never_reserves_or_queries=True,real_indexeddb=True,original_snapshot_before=before,original_snapshot_after={t:after[t] for t in before},protected_table_count=len(before),real_api=True),indent=2)+'\n')
if __name__=='__main__':main()
