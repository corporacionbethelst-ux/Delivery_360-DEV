"""Lost registration response, fresh-page recovery and private key files."""
import argparse,json
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID,uuid4
from playwright.sync_api import sync_playwright,expect
ROUTE='/manager/fleet/vehicles/registration'

def original(actor,key,payload):
    return dict(version=1,actor_id=actor,request_key=key,vehicle_id=str(uuid4()),created_at='2026-12-24T00:00:00.123456Z',original=payload,current_state_verified=False)

def save(page,button,directory,name):
    with page.expect_download() as event:page.get_by_role('button',name=button,exact=True).click()
    d=event.value;assert d.failure() is None;path=directory/name;d.save_as(path);return path

def bounded(page):
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    dialog=page.get_by_role('dialog')
    if dialog.count():
        for b in dialog.locator('button').all():b.scroll_into_view_if_needed();assert b.evaluate('e=>{let r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight}')

def exercise(page,base,directory,actor,role,width,state):
    checks=[];downloads=[];screens=[];prefix=f'{role}-{width}'
    page.goto(base+ROUTE,wait_until='domcontentloaded');expect(page.get_by_role('heading',name='Registrar vehículo con comprobante',exact=True)).to_be_visible()
    plate='T250'+uuid4().hex[:8].upper();state['plate']=plate
    for label,value in [('Placa',plate),('Modelo','Modelo de prueba'),('Color','Azul'),('Año','2026'),('Notas','VEHICLE-TEST-NOTE')]:page.get_by_label(label,exact=True).fill(value)
    page.get_by_label('Tipo de vehículo',exact=True).select_option('MOTO');page.get_by_role('button',name='Revisar registro con clave nueva',exact=True).click();expect(page.get_by_role('dialog',name='Confirmar registro verificable',exact=True)).to_be_visible();assert not state['posts'];bounded(page)
    page.get_by_role('button',name='Confirmar envío del vehículo',exact=True).click();error=page.get_by_role('dialog',name='Revisar registro del vehículo',exact=True);expect(error).to_be_visible();bounded(page);name=f'uncertain-{prefix}.png';page.screenshot(path=str(directory/name),animations='disabled');screens.append(name);error.get_by_role('button',name='Entendido',exact=True).click();assert len(state['posts'])==1 and state['saved_before_post'];checks.append('explicit confirmed POST reserved key before send and lost response stays uncertain')
    key=state['receipt']['request_key'];page.reload(wait_until='domcontentloaded');expect(page.get_by_test_id('vehicle-creation-key')).to_have_text(key);expect(page.get_by_label('Placa',exact=True)).to_have_value('');assert len(state['posts'])==1 and not state['gets'];page.get_by_role('button',name='Consultar comprobante del vehículo',exact=True).click();receipt=page.get_by_test_id('vehicle-creation-receipt');expect(receipt).to_contain_text(plate);assert len(state['posts'])==1 and len(state['gets'])==1;checks.append('fresh page recovers original receipt by explicit GET without POST or persisted draft')
    path=save(page,'Descargar clave del vehículo',directory,f'key-{prefix}.json');keyfile=json.loads(path.read_text());assert keyfile==dict(schema='delivery360.vehicle-creation-key',version=1,actor_id=actor,request_key=key);assert plate not in path.read_text() and 'VEHICLE-TEST-NOTE' not in path.read_text();downloads.append(path.name)
    path=save(page,'Descargar comprobante original JSON',directory,f'receipt-{prefix}.json');e=json.loads(path.read_text());assert e['receipt']==state['receipt'] and e['authenticity_verified'] is e['current_state_verified'] is False;downloads.append(path.name);bounded(page);receipt.locator('h2').scroll_into_view_if_needed();name=f'receipt-{prefix}.png';page.screenshot(path=str(directory/name),animations='disabled');screens.append(name);checks.append('minimal key and original private receipt have different complete formats')
    page.get_by_role('button',name='Preparar otro registro',exact=True).click();page.get_by_role('button',name='Retirar clave confirmada',exact=True).click();expect(receipt).to_have_count(0);assert len(state['posts'])==len(state['gets'])==1
    foreign=keyfile|{'actor_id':str(uuid4())};field=page.get_by_label('Archivo de clave del vehículo',exact=True);field.set_input_files(dict(name='foreign.json',mimeType='application/json',buffer=json.dumps(foreign).encode()));error=page.get_by_role('dialog',name='Revisar archivo del vehículo',exact=True);expect(error).to_be_visible();error.get_by_role('button',name='Entendido',exact=True).click();assert len(state['posts'])==len(state['gets'])==1;checks.append('retirement requires exact receipt and foreign key import cannot overwrite or request')
    field.set_input_files(dict(name='own.json',mimeType='application/json',buffer=json.dumps(keyfile).encode()));preview=page.get_by_role('dialog',name='Revisar clave de vehículo',exact=True);expect(preview).to_be_visible();assert len(state['gets'])==1;preview.get_by_role('button',name='Aplicar clave revisada',exact=True).click();expect(page.get_by_test_id('vehicle-creation-key')).to_have_text(key);assert len(state['gets'])==1;page.get_by_role('button',name='Consultar comprobante del vehículo',exact=True).click();expect(receipt).to_contain_text(plate);assert len(state['gets'])==2 and len(state['posts'])==1;checks.append('key file applies explicitly and lookup recovers exact original identity without replay')
    page.evaluate("localStorage.removeItem('refresh_token');localStorage.removeItem('access_token');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:null}));");expect(page.get_by_test_id('vehicle-creation-receipt')).to_have_count(0);expect(page.get_by_test_id('vehicle-creation-key')).to_have_count(0);checks.append('credential withdrawal retires original registration data')
    return dict(checks=[prefix+':'+c for c in checks],downloads=downloads,screenshots=screens)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-url',default='http://127.0.0.1:3072');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);a=p.parse_args();base=a.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');a.artifacts_dir.mkdir(parents=True,exist_ok=True);checks,downloads,screens,errors,rejected=[],[],[],[],[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for role in ('SUPERADMIN','GERENTE'):
            for width in (320,390,1280):
                actor=str(uuid4());state={'posts':[],'gets':[],'receipt':None,'saved_before_post':False,'plate':None};c=browser.new_context(viewport=dict(width=width,height=844),locale='es-VE',reduced_motion='reduce',service_workers='block',accept_downloads=True);c.set_default_timeout(20000);c.add_cookies([dict(name='auth-token',value='synthetic250',url=base)]);c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic250');localStorage.setItem('refresh_token','refresh250');");c.route_web_socket('**/*',lambda _:None);page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
                def route(r):
                    q=r.request;u=urlparse(q.url);path=u.path.rstrip('/');h={'access-control-allow-origin':base,'access-control-allow-headers':'authorization,content-type,idempotency-key','access-control-allow-methods':'GET,POST,OPTIONS'}
                    if q.method=='OPTIONS':r.fulfill(status=204,headers=h)
                    elif q.method=='POST' and path=='/api/v1/vehicles/creation':
                        key=str(UUID(q.headers['idempotency-key']));payload=q.post_data_json;state['posts'].append(dict(key=key,payload=payload));saved=page.evaluate("actor=>JSON.parse(sessionStorage.getItem('delivery360.vehicle-creation.v1:'+actor))",actor);state['saved_before_post']=saved['request_key']==key and saved['actor_id']==actor;assert state['saved_before_post'];state['receipt']=original(actor,key,payload);r.abort('failed')
                    elif q.method=='GET' and path.startswith('/api/v1/vehicles/creation/'):
                        state['gets'].append(path);assert path.endswith(state['receipt']['request_key']);r.fulfill(json=state['receipt'],headers=h)
                    elif q.method not in ('GET','OPTIONS'):rejected.append(dict(method=q.method,path=path));r.abort()
                    elif path.endswith(('/auth/me','/users/me')):r.fulfill(json=dict(id=actor,role=role,is_active=True,email='vehicle@example.test',first_name='Prueba',last_name='Vehículo'),headers=h)
                    elif path.startswith('/api/v1/') or u.netloc!=urlparse(base).netloc:r.fulfill(json=dict(items=[],unread_count=0),headers=h)
                    else:r.continue_()
                c.route('**/*',route);out=exercise(page,base,a.artifacts_dir,actor,role,width,state);checks+=out['checks'];downloads+=out['downloads'];screens+=out['screenshots'];c.close()
        browser.close()
    assert len(checks)==36 and len(downloads)==12 and len(screens)==12 and not errors and not rejected
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,downloads=downloads,screenshots=screens,page_errors=errors,rejected_writes=rejected,synthetic_api=True),indent=2)+'\n');print('PASS36 vehicle receipt checks;12downloads;12captures;no legacy writes')
if __name__=='__main__':main()
