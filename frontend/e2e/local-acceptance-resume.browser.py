"""Resume real actor-owned declarations and consolidate them; no business writes."""
import argparse,importlib.util,json,sys,time
from pathlib import Path
from urllib.parse import urlparse
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES,verify_target
from scripts.local_acceptance import review,revision
from scripts.acceptance_matrix import matrix,write_matrix
from playwright.sync_api import sync_playwright,expect

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);p.add_argument('--fixture-dir',type=Path,required=True);p.add_argument('--revision',required=True);p.add_argument('--wait-request-window',action='store_true');a=p.parse_args();revision(a.revision)
    tool=Recovery();verify_target(tool)
    if a.wait_request_window:
        for _ in range(61):time.sleep(1)
    a.artifacts_dir.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('resume_ui',Path(__file__).with_name('acceptance-resume.browser.py'));ui=importlib.util.module_from_spec(spec);spec.loader.exec_module(ui)
    tables=OPERATIONAL_TABLES|{'audit_logs'};before=tool.source_tables();assert tables<=before.keys();before={t:before[t] for t in sorted(tables)}
    accounts=json.loads(local_test.ACCOUNTS.read_text());base='http://localhost:'+str(tool.source['web_port']);api='http://localhost:'+str(tool.source['api_port'])+'/api/v1'
    checks,errors,rejected,writes,downloads,screens,reports=[],[],[],[],[],[],[];originals={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for role in ('SUPERADMIN','GERENTE'):
            source=a.fixture_dir/f'declaration-{role}.json';raw=source.read_bytes();originals[str(source)]=raw;original=json.loads(raw);review(original,a.revision)
            c=browser.new_context(viewport=dict(width=320,height=844),locale='es-VE',timezone_id='America/Caracas',reduced_motion='reduce',service_workers='block',accept_downloads=True);c.set_default_timeout(20000)
            account=accounts[role];r=c.request.post(api+'/auth/login',form=dict(username=account['email'],password=account['password']),max_redirects=0);assert r.status==200;pair=r.json()
            me=c.request.get(api+'/auth/me',headers={'Authorization':'Bearer '+pair['access_token']},max_redirects=0);assert me.status==200 and me.json()['role']==role and me.json()['id']==original['context']['operator_id']
            c.add_cookies([dict(name='auth-token',value=pair['access_token'],url=base)]);c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"+json.dumps(pair['access_token'])+");localStorage.setItem('refresh_token',"+json.dumps(pair['refresh_token'])+");")
            def guard(route):
                q=route.request;u=urlparse(q.url);path=u.path.rstrip('/')
                if u.hostname not in ('localhost','127.0.0.1') or u.port not in (tool.source['web_port'],tool.source['api_port']):rejected.append('external');route.abort();return
                if path.startswith('/api/v1/') and q.method not in ('GET','OPTIONS') and path not in ('/api/v1/auth/login','/api/v1/auth/refresh','/api/v1/auth/logout','/api/v1/notifications/read','/api/v1/notifications/read-all'):
                    writes.append(dict(method=q.method,path=path));route.abort();return
                route.continue_()
            c.route('**/*',guard);page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/manager/admin/acceptance',wait_until='domcontentloaded');expect(page.get_by_role('heading',name='Aceptación local',exact=True,level=1)).to_be_visible(timeout=20000)
            d=ui.resume(page,source,original['context']);file=f'resume-preview-{role}-320.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file)
            d.get_by_role('button',name='Retomar ronda revisada',exact=True).click();expect(page.get_by_role('combobox').first).to_have_value('blocked')
            if role=='SUPERADMIN':page.get_by_role('combobox').first.select_option('failed')
            page.get_by_role('button',name='Fallos y bloqueos',exact=True).click();expect(page.get_by_role('combobox')).to_have_count(1)
            file=f'resumed-{role}.json';report=ui.save(page,a.artifacts_dir,file,a.revision);assert report['context']==original['context'] and report['counts']['not_run']==14;assert report['counts']['failed' if role=='SUPERADMIN' else 'blocked']==1
            reports.append(report);downloads.append(dict(file=file,role=role,context_preserved=True))
            page.get_by_role('region',name='Resultados por criterio').scroll_into_view_if_needed();file=f'resume-triage-{role}-320.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file)
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');checks.append(role+': original identity, notes and15cases retained after explicit resume and filtered export');c.close()
        browser.close()
    result=matrix(reports,a.revision);write_matrix(result,a.artifacts_dir/'matrix');assert result['report_count']==2 and result['declared_operator_count']==2 and result['cases'][0]['state']=='failed' and not result['changes_readiness'] and not result['acceptance_verified']
    checks.append('two real actor declarations consolidated without masking failure or granting acceptance')
    assert all(Path(path).read_bytes()==raw for path,raw in originals.items());after=tool.source_tables();assert all(after[t]==v for t,v in before.items());assert not errors and not writes and not rejected
    checks.append('all original files and28protected tables unchanged')
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,downloads=downloads,screenshots=screens,page_errors=errors,writes=writes,rejected=rejected,protected_before=before,protected_after={t:after[t] for t in before},source_revision=a.revision,real_accounts=True,human_acceptance=False,changes_readiness=False),indent=2)+'\n');print('PASS real resume/triage/matrix;original files and28tables unchanged')
if __name__=='__main__':main()
