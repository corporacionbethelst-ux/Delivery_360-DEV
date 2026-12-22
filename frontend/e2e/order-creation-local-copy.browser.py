"""Native IndexedDB across tabs with intercepted APIs; zero business writes."""
import argparse,json,re
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect

DB="delivery360-creation-lookup-v1"
def storage(page,owner,raw=None,write=False):
    return page.evaluate("""v=>new Promise((resolve,reject)=>{const r=indexedDB.open(v.db,1);r.onupgradeneeded=()=>r.result.createObjectStore('keys');r.onerror=()=>reject(Error('storage'));r.onsuccess=()=>{const db=r.result,t=db.transaction('keys',v.write?'readwrite':'readonly'),s=t.objectStore('keys'),q=v.write?s.put(v.raw,v.owner):s.get(v.owner);let value=null;q.onsuccess=()=>{value=q.result??null};t.oncomplete=()=>{db.close();resolve(value)};t.onerror=()=>{db.close();reject(Error('storage'))}}})""",dict(db=DB,owner=owner,raw=raw,write=write))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-url',default='http://127.0.0.1:3072');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);a=p.parse_args();base=a.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');a.artifacts_dir.mkdir(parents=True,exist_ok=True)
    owner='11111111-1111-4111-8111-111111111111';key='abcdefab-cdef-4abc-8abc-abcdefabcdef';other='22222222-2222-4222-8222-222222222222';slot='delivery360-order-creation-review-v1:'+owner;raw=json.dumps(dict(version=2,owner=owner,request_key=key));reference=json.dumps(dict(format='delivery360.order-creation-lookup',version=1,actor_id=owner,request_key=key));checks,reads,writes,errors,screens,records,downloads=[],[],[],[],[],[],[]
    cases=('confirmed','superadmin','gerente','operador','occupied','damaged','empty','archive','archive-failure','legacy','replaced','quota','foreign','race','different')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for width in (320,390):
            for case in cases:
                role={'gerente':'GERENTE','operador':'OPERADOR'}.get(case,'SUPERADMIN');actor=other if case=='foreign' else owner
                c=browser.new_context(viewport=dict(width=width,height=844),locale='es-VE',reduced_motion='reduce',service_workers='block');c.set_default_timeout(15000);c.set_default_navigation_timeout(90000)
                c.add_cookies([dict(name='auth-token',value='synthetic211',url=base)]);c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic211');localStorage.setItem('refresh_token','refresh211');")
                if case=='archive-failure':c.add_init_script("URL.createObjectURL=()=>{throw Error('private211')}")
                if case=='quota':c.add_init_script("indexedDB.open=()=>{throw Error('private211')} ")
                c.route_web_socket('**/*',lambda ws:None)
                def route(r):
                    q=r.request;u=urlparse(q.url);path=u.path.rstrip('/');h={'access-control-allow-origin':base,'access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'GET,OPTIONS'}
                    if q.method=='OPTIONS':r.fulfill(status=204,headers=h)
                    elif q.method!='GET':writes.append(dict(method=q.method,path=path));r.abort()
                    elif path.endswith(('/auth/me','/users/me')):r.fulfill(json=dict(id=actor,role=role,is_active=True,email='local211@example.test',first_name='Prueba',last_name='Local'),headers=h)
                    elif path=='/api/v1/orders/creation-requests/'+key:
                        reads.append(dict(case=case,width=width,method='GET',path=path));r.fulfill(json=dict(version=1,actor_id=actor,request_key=key,order_id=other,created_at='2026-12-22T00:00:00Z',pricing=dict(version=1,revision=1,currency='USD',subtotal='0.30',delivery_fee='0.20',total='0.50')),headers=h)
                    elif path.startswith('/api/v1/') or u.netloc!=urlparse(base).netloc:r.fulfill(json=dict(items=[],unread_count=0),headers=h)
                    else:r.continue_()
                c.route('**/*',route)
                def new_page():
                    page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/manager/operations/orders/new',wait_until='domcontentloaded');return page
                page=new_page();start=len(reads);initial=None
                if case in ('confirmed','superadmin','gerente','operador','occupied','damaged','replaced','quota','race'):
                    initial=raw;page.evaluate('v=>sessionStorage.setItem(v[0],v[1])',[slot,raw]);page.reload(wait_until='domcontentloaded')
                if case=='legacy':
                    initial=json.dumps(dict(version=1,owner=owner,nonce=other));page.evaluate('v=>sessionStorage.setItem(v[0],v[1])',[slot,initial]);page.reload(wait_until='domcontentloaded');expect(page.get_by_role('button',name='Conservar clave en este navegador',exact=True)).to_have_count(0)
                if case in ('damaged','legacy','foreign','different','archive','archive-failure'):storage(page,owner,'private211 damaged' if case=='damaged' else reference.replace(key,other) if case=='different' else reference,True)
                def modal(page):return page.get_by_role('dialog',name='Copia local de clave',exact=True)
                if case=='race':
                    second=new_page();second.evaluate('v=>sessionStorage.setItem(v[0],v[1])',[slot,raw.replace(key,other)]);second.reload(wait_until='domcontentloaded')
                    for tab in (page,second):
                        tab.get_by_role('button',name='Conservar clave en este navegador',exact=True).click()
                        tab.evaluate("() => { window.copyRace211=new BroadcastChannel('copy-race-211');copyRace211.onmessage=()=>Array.from(document.querySelectorAll('button')).find(b=>b.textContent==='Conservar clave local').click(); }")
                    assert storage(page,owner) is None and len(reads)==start
                    page.evaluate("{const c=new BroadcastChannel('copy-race-211');c.postMessage('save');c.close()}")
                    for tab in (page,second):expect(modal(tab).get_by_text(re.compile('^(Clave conservada en este navegador|No se pudo confirmar la acción)'))).to_be_visible()
                    winner=json.loads(storage(page,owner));assert winner in (json.loads(reference),json.loads(reference.replace(key,other)));assert sum(modal(t).get_by_role('alert').count() for t in (page,second))==1
                    records.append(dict(case=case,width=width,record=winner))
                    assert page.evaluate('k=>sessionStorage.getItem(k)',slot)==raw and second.evaluate('k=>sessionStorage.getItem(k)',slot)==raw.replace(key,other) and len(reads)==start
                    for number,tab in enumerate((page,second)):
                        file=f'local-copy-race-{number}-{width}.png';tab.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file)
                    checks.append(f'{width}: {case}; native copy is explicit, actor-owned and never replaces reminders or business data');c.close();continue
                if case in ('confirmed','superadmin','gerente','operador','occupied','damaged','replaced','quota','race'):
                    page.get_by_role('button',name='Conservar clave en este navegador',exact=True).click();d=modal(page)
                    if case=='replaced':initial=raw.replace(key,other);page.evaluate('v=>sessionStorage.setItem(v[0],v[1])',[slot,initial])
                    d.get_by_role('button',name='Conservar clave local',exact=True).click()
                    if case in ('damaged','replaced','quota'):
                        expect(d.get_by_role('alert')).not_to_contain_text('private211')
                        if case=='damaged':assert storage(page,owner)=='private211 damaged'
                        if case=='replaced':assert storage(page,owner) is None
                    else:
                        expect(d.get_by_text('Clave conservada en este navegador para esta cuenta. No confirma que la orden exista.',exact=True)).to_be_visible();assert json.loads(storage(page,owner))==json.loads(reference);records.append(dict(case=case,width=width,record=json.loads(storage(page,owner))))
                        if case=='occupied':d.get_by_role('button',name='Conservar clave local',exact=True).click();expect(d.get_by_role('alert')).to_be_visible();assert json.loads(storage(page,owner))==json.loads(reference)
                    assert len(reads)==start and page.evaluate('k=>sessionStorage.getItem(k)',slot)==initial
                    file=f'local-copy-save-{case}-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file)
                    d.get_by_role('button',name='Cerrar clave local',exact=True).click()
                    if case in ('superadmin','gerente','operador','occupied'):page.close();page=new_page();initial=None;assert page.evaluate('k=>sessionStorage.getItem(k)',slot) is None
                if case=='confirmed':
                    page.get_by_role('button',name='Consultar comprobante',exact=True).click();result=page.get_by_role('region',name='Creación confirmada de orden',exact=True);expect(result).to_contain_text('USD 0,50');result.get_by_role('button',name='Revisar copia local de clave',exact=True).click();d=modal(page);d.get_by_role('button',name='Leer clave local',exact=True).click();expect(d.get_by_role('status',name='Clave local leída')).to_contain_text(key);d.get_by_role('button',name='Retirar copia local verificada',exact=True).click();expect(d.get_by_text('Copia local retirada. El comprobante del servidor y el recordatorio de la pestaña se conservan.',exact=True)).to_be_visible();assert storage(page,owner) is None and page.evaluate('k=>sessionStorage.getItem(k)',slot)==raw and len(reads)==start+1
                    file=f'local-copy-confirmed-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file);checks.append(f'{width}: {case}; native copy is explicit, actor-owned and never replaces reminders or business data');c.close();continue
                if case not in ('replaced','race'):
                    page.get_by_role('button',name='Buscar creación por clave',exact=True).click();outer=page.get_by_role('dialog',name='Consultar creación de orden',exact=True)
                    if case=='different':
                        outer.get_by_label('Clave de creación a consultar',exact=True).fill(key);outer.get_by_role('button',name='Consultar creación',exact=True).click();expect(outer.get_by_role('status',name='Creación original verificada')).to_contain_text('USD 0,50');outer.get_by_role('button',name='Revisar copia local de clave',exact=True).click()
                    else:outer.get_by_role('button',name='Recuperar clave de este navegador',exact=True).click()
                    d=modal(page);d.get_by_role('button',name='Leer clave local',exact=True).click()
                    if case in ('damaged','quota'):expect(d.get_by_role('alert')).not_to_contain_text('private211')
                    elif case in ('empty','foreign'):
                        expect(d.get_by_text('No hay una clave conservada para esta cuenta en este navegador.',exact=True)).to_be_visible();expect(d.get_by_role('button',name='Usar clave local para consultar',exact=True)).to_have_count(0)
                        if case=='foreign':assert json.loads(storage(page,owner))==json.loads(reference)
                    elif case in ('archive','archive-failure'):
                        expect(d.get_by_role('status',name='Clave local leída')).to_contain_text(key);expect(d.get_by_role('button',name='Retirar referencia local tras revisar',exact=True)).to_have_count(0)
                        if case=='archive-failure':
                            d.get_by_role('button',name='Guardar archivo de clave local',exact=True).click();expect(d.get_by_role('alert')).not_to_contain_text('private211');expect(d.get_by_role('checkbox')).to_have_count(0);assert json.loads(storage(page,owner))==json.loads(reference)
                        else:
                            with page.expect_download() as event:d.get_by_role('button',name='Guardar archivo de clave local',exact=True).click()
                            item=event.value;assert item.failure() is None and item.suggested_filename==f'delivery360-clave-creacion-{key}.json';target=a.artifacts_dir/f'local-copy-reviewed-{width}.json';item.save_as(target);assert json.loads(target.read_text())==json.loads(reference);downloads.append(dict(width=width,file=target.name,filename=item.suggested_filename,sha256=__import__('hashlib').sha256(target.read_bytes()).hexdigest()))
                            expect(d.get_by_role('button',name='Retirar referencia local tras revisar',exact=True)).to_be_disabled();d.get_by_role('checkbox',name='He guardado el archivo y revisado el resultado con un responsable.',exact=True).check();d.get_by_role('button',name='Retirar referencia local tras revisar',exact=True).click();expect(d.get_by_text('Referencia local retirada tras tu revisión. No confirma ni cancela una creación; el recordatorio de la pestaña se conserva.',exact=True)).to_be_visible();assert storage(page,owner) is None
                    elif case=='different':
                        expect(d.get_by_role('status',name='Clave local leída')).to_contain_text(other);expect(d.get_by_role('button',name='Retirar copia local verificada',exact=True)).to_be_disabled();assert json.loads(storage(page,owner))==json.loads(reference.replace(key,other))
                    else:
                        expect(d.get_by_role('status',name='Clave local leída')).to_contain_text(key);assert len(reads)==start;d.get_by_role('button',name='Usar clave local para consultar',exact=True).click();expect(outer.get_by_label('Clave de creación a consultar',exact=True)).to_have_value(key);assert len(reads)==start and page.evaluate('k=>sessionStorage.getItem(k)',slot)==initial
                        outer.get_by_role('button',name='Consultar creación',exact=True).click();result=outer.get_by_role('status',name='Creación original verificada');expect(result).to_contain_text('USD 0,50');expect(result).to_contain_text('No confirma un cobro');result.get_by_text('USD 0,50',exact=True).scroll_into_view_if_needed()
                        file=f'local-copy-recovered-{case}-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file)
                        outer.get_by_role('button',name='Revisar copia local de clave',exact=True).click();d=modal(page);d.get_by_role('button',name='Leer clave local',exact=True).click();expect(d.get_by_role('status',name='Clave local leída')).to_contain_text(key);d.get_by_role('button',name='Retirar copia local verificada',exact=True).click();expect(d.get_by_text('Copia local retirada. El comprobante del servidor y el recordatorio de la pestaña se conservan.',exact=True)).to_be_visible();assert storage(page,owner) is None
                assert page.evaluate('k=>sessionStorage.getItem(k)',slot)==initial and page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                expected=1 if case in ('superadmin','gerente','operador','occupied','legacy','different') else 0;assert len(reads)-start==expected
                file=f'local-copy-{case}-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file);checks.append(f'{width}: {case}; native copy is explicit, actor-owned and never replaces reminders or business data');c.close()
        browser.close()
    assert len(checks)==30 and len(reads)==14 and len(downloads)==2 and not writes and not errors
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,reads=reads,writes=writes,page_errors=errors,screenshots=screens,records=records,downloads=downloads,real_indexeddb=True,synthetic_api=True,real_business_writes=0),indent=2)+'\n');print('PASS30 native IndexedDB cases,2files,14explicitGET and zeroPOST')
if __name__=='__main__':main()
