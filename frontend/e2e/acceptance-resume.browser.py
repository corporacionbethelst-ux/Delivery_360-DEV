"""Native file resume and per-criterion triage; all declarations remain unapproved."""
import argparse, json, sys
from pathlib import Path
from urllib.parse import urlparse
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.local_acceptance import catalog, review
from playwright.sync_api import sync_playwright, expect

OWNER='11111111-1111-4111-8111-111111111111'; SHA='a'*40
def fixture(role):
    return dict(schema=1,format='delivery360.local-acceptance',catalog_schema=1,evidence_kind='operator_declaration',acceptance_verified=False,changes_readiness=False,
        context=dict(revision=SHA,device='Laboratorio automatizado',browser='Chromium',operator_id=OWNER,operator_role=role,started_at='2026-12-23T00:00:00.000Z'),
        exported_at='2026-12-23T00:01:00.000Z',results=[dict(id=c['id'],status='blocked' if i==0 else 'not_run',note='Resultado anterior conservado' if i==0 else '') for i,c in enumerate(catalog()['cases'])],
        counts=dict(not_run=14,passed=0,failed=0,blocked=1),ready_for_review=False,baseline=dict(verified=22,total=35))

def identify(page,context):
    for label,key in [('Revisión Git (40 caracteres)','revision'),('Dispositivo','device'),('Navegador','browser')]:page.get_by_label(label,exact=True).fill(context[key])

def resume(page,path,context):
    identify(page,context);page.get_by_label('Informe de aceptación a revisar',exact=True).set_input_files(path)
    dialog=page.get_by_role('dialog',name='Revisar ronda guardada',exact=True);expect(dialog).to_be_visible()
    for button in dialog.locator('button').all():
        button.scroll_into_view_if_needed();assert button.evaluate('e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight}')
    return dialog

def save(page,directory,name,revision=SHA):
    with page.expect_download() as event:page.get_by_role('button',name='Descargar informe JSON',exact=True).click()
    download=event.value;assert download.failure() is None;path=directory/name;download.save_as(path);data=json.loads(path.read_text());result=review(data,revision)
    assert not result['acceptance_verified'] and not result['changes_readiness'] and len(data['results'])==15
    return data

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-url',default='http://127.0.0.1:3072');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);a=p.parse_args();base=a.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');a.artifacts_dir.mkdir(parents=True,exist_ok=True)
    checks,writes,errors,downloads,screens=[],[],[],[],[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for width in (320,390,1280):
            for role in ('SUPERADMIN','GERENTE'):
                for case in (('resume',) if width==1280 else ('resume','cancel','foreign','revision','duplicate','filter')):
                    c=browser.new_context(viewport=dict(width=width,height=844),locale='es-VE',reduced_motion='reduce',service_workers='block',accept_downloads=True);c.set_default_timeout(20000);c.set_default_navigation_timeout(90000)
                    c.add_cookies([dict(name='auth-token',value='synthetic213214',url=base)]);c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic213214');localStorage.setItem('refresh_token','refresh213214');")
                    c.route_web_socket('**/*',lambda ws:None)
                    def route(r):
                        q=r.request;u=urlparse(q.url);path=u.path.rstrip('/');h={'access-control-allow-origin':base,'access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'GET,OPTIONS'}
                        if q.method=='OPTIONS':r.fulfill(status=204,headers=h)
                        elif q.method!='GET':writes.append(dict(method=q.method,path=path));r.abort()
                        elif path.endswith(('/auth/me','/users/me')):r.fulfill(json=dict(id=OWNER,role=role,is_active=True,email='acceptance@example.test',first_name='Prueba',last_name='Local'),headers=h)
                        elif path.startswith('/api/v1/') or u.netloc!=urlparse(base).netloc:r.fulfill(json=dict(items=[],unread_count=0),headers=h)
                        else:r.continue_()
                    c.route('**/*',route);page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/manager/admin/acceptance',wait_until='domcontentloaded');expect(page.get_by_role('heading',name='Aceptación local',exact=True,level=1)).to_be_visible(timeout=20000)
                    value=fixture(role);identity=dict(value['context'])
                    if case=='foreign':value['context']['operator_id']='22222222-2222-4222-8222-222222222222'
                    if case=='revision':value['context']['revision']='b'*40
                    raw=json.dumps(value)
                    if case=='duplicate':raw=raw.replace('"schema": 1','"schema": 1, "schema": 1',1)
                    path=a.artifacts_dir/f'input-{case}-{role}-{width}.json';path.write_text(raw);before=path.read_bytes()
                    if case in ('foreign','revision','duplicate'):
                        identify(page,identity);page.get_by_label('Informe de aceptación a revisar',exact=True).set_input_files(path);d=page.get_by_role('dialog',name='Revisa la ronda',exact=True);expect(d).to_be_visible();expect(d).not_to_contain_text(OWNER);expect(page.get_by_role('button',name='Retomar ronda revisada',exact=True)).to_have_count(0);d.get_by_role('button',name='Entendido',exact=True).click();expect(page.get_by_role('combobox').first).to_be_disabled()
                    else:
                        d=resume(page,path,identity);name=f'preview-{case}-{role}-{width}.png';page.screenshot(path=str(a.artifacts_dir/name),animations='disabled');screens.append(name)
                        if case=='cancel':
                            d.get_by_role('button',name='Conservar formulario',exact=True).click();expect(page.get_by_role('combobox').first).to_be_disabled();page.get_by_label('Informe de aceptación a revisar',exact=True).set_input_files(path);d=page.get_by_role('dialog',name='Revisar ronda guardada',exact=True)
                        d.get_by_role('button',name='Retomar ronda revisada',exact=True).click();expect(page.get_by_role('combobox').first).to_have_value('blocked');expect(page.get_by_label('Observación: Crear una orden USD',exact=True)).to_have_value('Resultado anterior conservado')
                        if case=='filter':
                            page.get_by_role('combobox').first.select_option('failed');page.get_by_role('button',name='Fallos y bloqueos',exact=True).click();expect(page.get_by_role('combobox')).to_have_count(1)
                        name=f'resumed-{case}-{role}-{width}.json';report=save(page,a.artifacts_dir,name);assert report['context']==identity and report['counts']['not_run']==14;assert report['counts']['failed' if case=='filter' else 'blocked']==1;downloads.append(name)
                        if case=='filter':page.get_by_role('button',name='Todos los casos',exact=True).click();expect(page.get_by_role('combobox')).to_have_count(15)
                    assert path.read_bytes()==before and page.evaluate('document.documentElement.scrollWidth<=innerWidth');expect(page.get_by_role('region',name='Avance verificado')).to_contain_text('63%')
                    page.get_by_role('region',name='Resultados por criterio').scroll_into_view_if_needed();name=f'triage-{case}-{role}-{width}.png';page.screenshot(path=str(a.artifacts_dir/name),animations='disabled');screens.append(name)
                    checks.append(f'{width}:{role}:{case}; explicit file review, original identity preserved, full export and unchanged readiness');c.close()
        browser.close()
    assert len(checks)==26 and len(downloads)==14 and not writes and not errors
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,downloads=downloads,screenshots=screens,writes=writes,page_errors=errors,human_acceptance=False,synthetic_api=True),indent=2)+'\n');print('PASS26 resume/triage cases;14 full reports;no business writes')
if __name__=='__main__':main()
