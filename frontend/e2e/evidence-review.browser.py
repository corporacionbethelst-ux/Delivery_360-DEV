"""Local-file review UI against a production build; declarations never approve acceptance."""
import argparse,copy,csv,hashlib,importlib.util,io,json,subprocess,sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect

OWNER='11111111-1111-4111-8111-111111111111'
OTHER='22222222-2222-4222-8222-222222222222'
ROOT=Path(__file__).resolve().parents[2]
CAPACITY=json.loads((ROOT/'frontend/e2e/capacity-summary.fixture.json').read_text())
CATALOG=json.loads((ROOT/'frontend/src/data/production-acceptance.json').read_text())

def declaration(revision,actor,state):
    return dict(schema=1,format='delivery360.local-acceptance',catalog_schema=1,evidence_kind='operator_declaration',acceptance_verified=False,changes_readiness=False,
        context=dict(revision=revision,device='Equipo de revisión',browser='Navegador de revisión',operator_id=actor,operator_role='GERENTE',started_at='2026-12-23T00:00:00.000Z'),exported_at='2026-12-23T00:01:00.000Z',
        results=[dict(id=c['id'],status=state,note='PRIVATE-OBSERVATION' if state=='failed' else '') for c in CATALOG['cases']],counts={s:15 if s==state else 0 for s in ('passed','failed','blocked','not_run')},ready_for_review=state=='passed',baseline=dict(verified=22,total=35))

def retest_pair(revision):
    before=declaration('c'*40,OWNER,'passed');after=declaration(revision,OTHER,'passed')
    after['context']['started_at']='2026-12-23T00:02:00.000Z';after['exported_at']='2026-12-23T00:03:00.000Z'
    for data,patch in ((before,{'op.create':'failed','fin.cash':'blocked'}),(after,{'ui.mobile':'failed'})):
        for row in data['results']:
            if row['id'] in patch:row.update(status=patch[row['id']],note='PRIVATE-RETEST')
        data['counts']={state:sum(row['status']==state for row in data['results']) for state in ('not_run','passed','failed','blocked')}
        data['ready_for_review']=False
    return before,after

def upload(value):return dict(name='local.json',mimeType='application/json',buffer=json.dumps(value).encode())
def save(page,button,directory,name):
    with page.expect_download() as event:page.get_by_role('button',name=button,exact=True).click()
    d=event.value;assert d.failure() is None;target=directory/name;d.save_as(target);return target

def dismiss_info(page,message):
    notice=page.get_by_text(message,exact=True)
    expect(notice.first).to_be_visible()
    notice.first.locator('xpath=ancestor::li[@data-sonner-toast][1]').locator('button[data-close-button]').click()
    expect(notice).to_have_count(0)

def bounded(page):
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    dialog=page.get_by_role('dialog')
    if dialog.count():
        for control in dialog.locator('button').all():
            control.scroll_into_view_if_needed();assert control.evaluate('e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight}')

def exercise(page,directory,revision,operational,role,width):
    prefix=f'{role}-{width}';checks=[];downloads=[];screens=[];capacity_downloads=[];coverage_downloads=[];retest_downloads=[]
    page.get_by_label('Revisión Git de los informes',exact=True).fill(revision)
    field=page.get_by_label('Seleccionar informes de aceptación',exact=True)
    field.set_input_files([upload(declaration(revision,OWNER,'passed')),upload(declaration(revision,OTHER,'failed'))])
    preview=page.get_by_role('dialog',name='Revisar selección de aceptación',exact=True);expect(preview).to_contain_text('15 contradicciones');bounded(page)
    preview.get_by_role('button',name='Mostrar matriz revisada',exact=True).click();matrix=page.get_by_test_id('acceptance-matrix');expect(matrix).to_contain_text('Declaraciones contradictorias');checks.append('reviewed complete selection and retained all15conflicts')
    page.get_by_role('button',name='Cobertura incompleta',exact=True).click();expect(matrix).to_contain_text('0 de 15 casos visibles')
    path=save(page,'Descargar matriz JSON',directory,f'matrix-{prefix}.json');value=json.loads(path.read_text());assert len(value['cases'])==15 and all(c['state']=='failed' and c['conflicting_declarations'] for c in value['cases']);assert value['acceptance_verified'] is value['authenticity_verified'] is value['changes_readiness'] is False
    assert all(secret not in path.read_text() for secret in (OWNER,OTHER,'PRIVATE-OBSERVATION','Equipo de revisión'));downloads.append(path.name)
    path=save(page,'Descargar matriz CSV',directory,f'matrix-{prefix}.csv');assert len(list(csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig')))))==15;downloads.append(path.name);checks.append('filtered view still exports all15cases without private metadata')
    page.get_by_role('button',name='Todos los casos',exact=True).click();matrix.locator('summary',has_text='Declaraciones por informe').first.click();expect(matrix).to_contain_text('Informe 2: Falló');matrix.locator('summary',has_text='Procedencia declarada').click();expect(matrix).to_contain_text('Equipo de revisión');bounded(page);name=f'matrix-{prefix}.png';matrix.locator('div').first.scroll_into_view_if_needed();page.screenshot(path=str(directory/name),animations='disabled');screens.append(name);checks.append('origin indices trace conflicts without notes or account identifiers')
    coverage=page.get_by_role('region',name='Cobertura de aceptación local',exact=True)
    coverage.locator('summary',has_text='Planificar cobertura local').click()
    coverage.get_by_label('Dispositivo esperado',exact=True).fill('Equipo de revisión')
    coverage.get_by_label('Navegador esperado',exact=True).fill('Navegador de revisión')
    coverage.get_by_role('button',name='Agregar objetivo de cobertura',exact=True).click()
    expect(coverage.get_by_test_id('coverage-matched')).to_contain_text('1/1')
    coverage.get_by_label('Criterio de cobertura',exact=True).select_option('frontend.devices')
    coverage.get_by_label('Dispositivo esperado',exact=True).fill('Equipo faltante')
    coverage.get_by_role('button',name='Agregar objetivo de cobertura',exact=True).click()
    expect(coverage.get_by_test_id('coverage-matched')).to_contain_text('1/2')
    expect(coverage.get_by_test_id('coverage-ready')).to_contain_text('0/2')
    expect(coverage.get_by_test_id('coverage-outside')).to_contain_text('10')
    expect(coverage.get_by_text('Sin informe compatible',exact=True)).to_be_visible()
    expect(coverage).to_contain_text('66%');bounded(page)
    name=f'coverage-{prefix}.png';coverage.screenshot(path=str(directory/name),animations='disabled');screens.append(name)
    checks.append('coverage: explicit missing device and outside-plan incidents remain visible without readiness change')
    plan_path=save(page,'Descargar plan de cobertura',directory,f'coverage-plan-{prefix}.json');coverage_downloads.append(plan_path.name)
    dismiss_info(page,'Plan preparado: contiene dispositivos y navegadores declarados; consérvalo privado.')
    expected_plan=json.loads(plan_path.read_text());assert expected_plan['revision']==revision and len(expected_plan['targets'])==2
    json_path=save(page,'Descargar cobertura JSON',directory,f'coverage-{prefix}.json');coverage_downloads.append(json_path.name)
    dismiss_info(page,'Cobertura JSON preparada sin notas, cuentas ni equipos. La aceptación sigue pendiente.')
    model=json.loads(json_path.read_text());assert model['target_count']==2 and model['covered_target_count']==1 and len(model['outside_plan_incidents'])==10
    assert model['ready_for_responsible_review'] is model['acceptance_verified'] is model['authenticity_verified'] is model['changes_readiness'] is False
    md_path=save(page,'Descargar cobertura Markdown',directory,f'coverage-{prefix}.md');coverage_downloads.append(md_path.name)
    dismiss_info(page,'Cobertura Markdown preparada sin notas, cuentas ni equipos. La aceptación sigue pendiente.')
    for secret in (OWNER,OTHER,'PRIVATE-OBSERVATION','Equipo de revisión','Navegador de revisión','Equipo faltante'):
        assert secret not in json_path.read_text()+md_path.read_text()
    original_paths=[]
    for i,(actor,state) in enumerate(((OWNER,'passed'),(OTHER,'failed')),1):
        original=directory/f'coverage-input-{prefix}-{i}.json';original.write_text(json.dumps(declaration(revision,actor,state)));original_paths.append(original)
    digest=lambda path:'sha256:'+hashlib.sha256(path.read_bytes()).hexdigest()
    command=[sys.executable,str(ROOT/'scripts/acceptance_coverage.py'),'--plan',str(plan_path),'--expected-plan-sha256',digest(plan_path),'--expected-revision',revision,'--output-dir',str(directory/f'coverage-review-{prefix}')]
    for original in original_paths:command+=['--expected-report-sha256',digest(original)]
    command += [str(original) for original in original_paths]
    reviewed=subprocess.run(command,capture_output=True,text=True)
    assert reviewed.returncode==0,'Offline coverage review rejected; private payload omitted'
    assert json.loads((directory/f'coverage-review-{prefix}'/'coverage.json').read_text())==model
    assert (directory/f'coverage-review-{prefix}'/'coverage.md').read_text()==md_path.read_text()
    checks.append('coverage: private plan and sanitized complete summaries match independent Python review of original bytes')
    invalid=copy.deepcopy(expected_plan);invalid['revision']='b'*40
    coverage.get_by_label('Importar plan de cobertura',exact=True).set_input_files(upload(invalid))
    coverage_error=page.get_by_role('dialog',name='No se pudo revisar la cobertura',exact=True)
    expect(coverage_error).to_be_visible();bounded(page)
    coverage_error.get_by_role('button',name='Entendido',exact=True).click()
    expect(coverage.get_by_test_id('coverage-matched')).to_contain_text('1/2')
    coverage.get_by_label('Importar plan de cobertura',exact=True).set_input_files(str(plan_path))
    plan_dialog=page.get_by_role('dialog',name='Revisar plan de cobertura',exact=True);expect(plan_dialog).to_contain_text('2 objetivos');bounded(page)
    plan_dialog.get_by_role('button',name='Aplicar plan revisado',exact=True).click()
    dismiss_info(page,'Plan de cobertura aplicado. La aceptación sigue pendiente.')
    expect(coverage.get_by_test_id('coverage-matched')).to_contain_text('1/2')
    checks.append('coverage: invalid import retains current plan and whole replacement requires explicit central confirmation')
    retest=page.get_by_role('region',name='Revisar correcciones de aceptación',exact=True)
    retest.locator('summary',has_text='Comparar dos rondas de aceptación').click()
    before_round,after_round=retest_pair(revision)
    retest.get_by_label('Revisión Git anterior',exact=True).fill('c'*40);retest.get_by_label('Revisión Git posterior',exact=True).fill(revision)
    retest.get_by_label('Ronda anterior JSON',exact=True).set_input_files(upload(before_round));retest.get_by_label('Ronda posterior JSON',exact=True).set_input_files(upload(after_round))
    retest.get_by_role('button',name='Revisar dos rondas',exact=True).click()
    retest_dialog=page.get_by_role('dialog',name='Revisar corrección declarada',exact=True)
    expect(retest_dialog).to_contain_text('2 correcciones declaradas');bounded(page)
    retest_dialog.get_by_role('button',name='Mostrar correcciones revisadas',exact=True).click()
    expect(retest.get_by_test_id('retest-recovered')).to_contain_text('2');expect(retest.get_by_test_id('retest-regressions')).to_contain_text('1')
    expect(retest.locator('[data-retest-case]')).to_have_count(15)
    retest.get_by_role('button',name='Pendientes de nueva revisión',exact=True).click()
    expect(retest.locator('[data-retest-case]')).to_have_count(1);expect(retest).to_contain_text('66%');bounded(page)
    name=f'retest-{prefix}.png';retest.screenshot(path=str(directory/name),animations='disabled');screens.append(name)
    checks.append('retest: two declared corrections and one regression retain original references and complete15case scope')
    retest_json=save(page,'Descargar correcciones JSON',directory,f'retest-{prefix}.json');retest_downloads.append(retest_json.name)
    dismiss_info(page,'Correcciones JSON preparadas sin notas, cuentas ni equipos. La aceptación sigue pendiente.')
    retest_md=save(page,'Descargar correcciones Markdown',directory,f'retest-{prefix}.md');retest_downloads.append(retest_md.name)
    dismiss_info(page,'Correcciones Markdown preparadas sin notas, cuentas ni equipos. La aceptación sigue pendiente.')
    value=json.loads(retest_json.read_text());assert len(value['cases'])==15 and value['counts']['declared_recovered']==2 and value['counts']['regressed']==1
    assert value['acceptance_verified'] is value['authenticity_verified'] is value['changes_readiness'] is value['ready_for_responsible_review'] is False
    for secret in (OWNER,OTHER,'PRIVATE-RETEST','Equipo de revisión','Navegador de revisión'):
        assert secret not in retest_json.read_text()+retest_md.read_text()
    bp=directory/f'retest-before-{prefix}.json';ap=directory/f'retest-after-{prefix}.json'
    bp.write_text(json.dumps(before_round));ap.write_text(json.dumps(after_round))
    reviewed=subprocess.run([sys.executable,str(ROOT/'scripts/acceptance_retest.py'),'--before',str(bp),'--after',str(ap),
        '--expected-before-revision','c'*40,'--expected-after-revision',revision,'--expected-before-sha256',digest(bp),
        '--expected-after-sha256',digest(ap),'--output-dir',str(directory/f'retest-review-{prefix}')],capture_output=True,text=True)
    assert reviewed.returncode==0,'Offline retest rejected; private payload omitted'
    assert json.loads((directory/f'retest-review-{prefix}'/'retest.json').read_text())==value
    assert (directory/f'retest-review-{prefix}'/'retest.md').read_text()==retest_md.read_text()
    checks.append('retest: browser byte identities and complete sanitized exports match independent Python originals')
    retest.get_by_role('button',name='Retirar comparación de correcciones',exact=True).click()
    page.get_by_role('button',name='Retirar correcciones revisadas',exact=True).click()
    retest.get_by_label('Revisión Git anterior',exact=True).fill('c'*40);retest.get_by_label('Revisión Git posterior',exact=True).fill(revision)
    wrong=copy.deepcopy(after_round);wrong['context']['browser']='Other browser'
    retest.get_by_label('Ronda anterior JSON',exact=True).set_input_files(upload(before_round));retest.get_by_label('Ronda posterior JSON',exact=True).set_input_files(upload(wrong))
    retest.get_by_role('button',name='Revisar dos rondas',exact=True).click()
    pair_error=page.get_by_role('dialog',name='No se pudo revisar la corrección',exact=True);expect(pair_error).to_be_visible();bounded(page)
    pair_error.get_by_role('button',name='Entendido',exact=True).click()
    expect(retest.get_by_test_id('acceptance-retest')).to_have_count(0)
    checks.append('retest: mismatched context rejects the whole pair without stale or partial correction')
    page.get_by_role('button',name='Retirar selección de aceptación',exact=True).click();page.get_by_role('button',name='Retirar datos de aceptación',exact=True).click();expect(matrix).to_have_count(0)
    page.get_by_label('Revisión Git de los informes',exact=True).fill(revision);bad=declaration('b'*40,OTHER,'failed');field.set_input_files([upload(declaration(revision,OWNER,'passed')),upload(bad)])
    error=page.get_by_role('dialog',name='No se pudo revisar la aceptación',exact=True);expect(error).to_be_visible();expect(page.get_by_test_id('acceptance-matrix')).to_have_count(0);bounded(page);name=f'error-{prefix}.png';page.screenshot(path=str(directory/name),animations='disabled');screens.append(name);error.get_by_role('button',name='Entendido',exact=True).click();checks.append('mixed revision rejects whole batch with central private error')
    page.get_by_label('Resumen base JSON',exact=True).set_input_files(upload(operational));expect(page.get_by_label('Resumen posterior JSON',exact=True)).to_be_enabled();page.get_by_label('Resumen posterior JSON',exact=True).set_input_files(upload(operational));compare=page.get_by_role('button',name='Comparar resúmenes revisados',exact=True);expect(compare).to_be_enabled();compare.click();result=page.get_by_test_id('operational-comparison');expect(result).to_be_visible()
    path=save(page,'Descargar comparación JSON',directory,f'comparison-{prefix}.json');value=json.loads(path.read_text());assert value['period']==dict(start=operational['period']['start'],end_exclusive=operational['period']['end_exclusive'],timezone=operational['period']['timezone']);assert value['same_interval'] is True
    assert len(value['cohorts'])==len(value['current_state'])==7 and len(value['daily_activity'])==len(operational['daily_activity']);assert all(r['difference'] in (0,None) for r in value['cohorts']+value['current_state']);assert value['acceptance_verified'] is value['authenticity_verified'] is value['changes_readiness'] is False;downloads.append(path.name)
    path=save(page,'Descargar comparación CSV',directory,f'comparison-{prefix}.csv');rows=list(csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig'))));assert len(rows)==14+2*len(operational['daily_activity']) and {r['alcance'] for r in rows}=={'period_cohort','current_state','daily_activity'};downloads.append(path.name);bounded(page);result.locator('div').first.scroll_into_view_if_needed();name=f'comparison-{prefix}.png';page.screenshot(path=str(directory/name),animations='disabled');screens.append(name);checks.append('real-format comparison retains both contexts and complete separated scopes')
    # Shift start within its existing local calendar day: individually valid, incompatible context.
    from datetime import datetime,timedelta,timezone
    mismatch=copy.deepcopy(operational);start=datetime.fromisoformat(mismatch['period']['start'].replace('Z','+00:00'));end=datetime.fromisoformat(mismatch['period']['end_exclusive'].replace('Z','+00:00'))
    if end-start>timedelta(hours=1):mismatch['period']['start']=(start+timedelta(minutes=1)).isoformat()
    else:mismatch['period']['timezone']='Etc/UTC' if mismatch['period']['timezone']=='UTC' else mismatch['period']['timezone']
    page.get_by_label('Resumen posterior JSON',exact=True).set_input_files(upload(mismatch));expect(result).to_have_count(0);expect(compare).to_be_enabled();compare.click();error=page.get_by_role('dialog',name='Revisa los resúmenes operativos',exact=True);expect(error).to_be_visible();error.get_by_role('button',name='Entendido',exact=True).click();checks.append('replacement removes old comparison and rejects different context')
    page.get_by_label('Resumen posterior JSON',exact=True).set_input_files(upload(operational));expect(compare).to_be_enabled();compare.click();expect(result).to_be_visible();page.get_by_role('button',name='Retirar resúmenes operativos',exact=True).click();page.get_by_role('button',name='Retirar datos operativos',exact=True).click();expect(result).to_have_count(0);expect(compare).to_be_disabled();checks.append('explicit recovery and confirmed clear retain original files')
    # Aggregates are explicitly synthetic UI fixtures; actual load evidence is reviewed separately.
    capacity=copy.deepcopy(CAPACITY);capacity['source_revision']=revision
    revision_field=page.get_by_label('Revisión Git del ensayo',exact=True);revision_field.fill(revision)
    capacity_field=page.get_by_label('Seleccionar resumen de capacidad',exact=True);capacity_field.set_input_files(upload(capacity))
    capacity_view=page.get_by_test_id('capacity-evidence');expect(capacity_view).to_contain_text('El agregado declarado cumple');expect(capacity_view).to_contain_text('1.500 ms');bounded(page)
    path=save(page,'Descargar resumen de capacidad',directory,f'capacity-summary-{prefix}.json');assert json.loads(path.read_text())==capacity;capacity_downloads.append(path.name)
    capacity_view.get_by_role('status').scroll_into_view_if_needed();name=f'capacity-{prefix}.png';page.screenshot(path=str(directory/name),animations='disabled');screens.append(name);checks.append('capacity: whole-run and slower burst retained with guarded public export')
    failed=copy.deepcopy(capacity);failed['latency']['endpoint_p95_ms']['heartbeat']=1001;failed['latency']['within_reference']=False;capacity_field.set_input_files(upload(failed));expect(capacity_view).to_contain_text('El agregado declarado incumple');expect(capacity_view).to_contain_text('capacidad productiva sigue pendiente')
    capacity_view.get_by_role('status').scroll_into_view_if_needed();name=f'capacity-failed-{prefix}.png';page.screenshot(path=str(directory/name),animations='disabled');screens.append(name);checks.append('capacity: failed one-second reference remains visible without approval')
    private=copy.deepcopy(capacity);private['otp_code']='PRIVATE-CAPACITY';capacity_field.set_input_files(upload(private));error=page.get_by_role('dialog',name='No se pudo revisar la capacidad',exact=True);expect(error).to_be_visible();expect(error).not_to_contain_text('PRIVATE-CAPACITY');expect(capacity_view).to_have_count(0);bounded(page)
    name=f'capacity-error-{prefix}.png';page.screenshot(path=str(directory/name),animations='disabled');screens.append(name);error.get_by_role('button',name='Entendido',exact=True).click();checks.append('capacity: private extra fields reject whole replacement and retire stale data')
    foreign=copy.deepcopy(capacity);foreign['source_revision']='b'*40;capacity_field.set_input_files(upload(foreign));error=page.get_by_role('dialog',name='No se pudo revisar la capacidad',exact=True);expect(error).to_be_visible();expect(capacity_view).to_have_count(0);error.get_by_role('button',name='Entendido',exact=True).click();checks.append('capacity: foreign revision cannot publish partial or stale results')
    capacity_field.set_input_files(upload(capacity));expect(capacity_view).to_be_visible()
    field.set_input_files(upload(declaration(revision,OWNER,'passed')));page.get_by_role('button',name='Mostrar matriz revisada',exact=True).click();expect(page.get_by_test_id('acceptance-matrix')).to_be_visible()
    retest.get_by_label('Ronda anterior JSON',exact=True).set_input_files(upload(before_round));retest.get_by_label('Ronda posterior JSON',exact=True).set_input_files(upload(after_round))
    retest.get_by_role('button',name='Revisar dos rondas',exact=True).click()
    expect(page.get_by_role('dialog',name='Revisar corrección declarada',exact=True)).to_be_visible()

    page.evaluate("localStorage.removeItem('refresh_token');localStorage.removeItem('access_token');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:null}));")
    expect(page.get_by_test_id('acceptance-matrix')).to_have_count(0);expect(page.get_by_test_id('operational-comparison')).to_have_count(0);expect(capacity_view).to_have_count(0);expect(page.get_by_role('dialog',name='Revisar corrección declarada',exact=True)).to_have_count(0);expect(page.get_by_test_id('acceptance-retest')).to_have_count(0);checks.append('credential withdrawal removes local private review')
    return dict(checks=[f'{prefix}:{x}' for x in checks],downloads=downloads,capacity_downloads=capacity_downloads,coverage_downloads=coverage_downloads,retest_downloads=retest_downloads,screenshots=screens)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-url',default='http://127.0.0.1:3072');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);a=p.parse_args();base=a.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');a.artifacts_dir.mkdir(parents=True,exist_ok=True)
    spec=importlib.util.spec_from_file_location('report_ui',Path(__file__).with_name('dashboard-report.browser.py'));ui=importlib.util.module_from_spec(spec);spec.loader.exec_module(ui);operational=ui.expected(ui.fixture())
    checks,errors,writes,downloads,screens,capacity_downloads,coverage_downloads,retest_downloads=[],[],[],[],[],[],[],[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for role in ('SUPERADMIN','GERENTE'):
            for width in (320,390,1280):
                context=browser.new_context(viewport=dict(width=width,height=844),locale='es-VE',reduced_motion='reduce',accept_downloads=True,service_workers='block');context.set_default_timeout(20000);context.add_cookies([dict(name='auth-token',value='synthetic240',url=base)]);context.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic240');localStorage.setItem('refresh_token','refresh240');");context.route_web_socket('**/*',lambda _:None)
                def route(r):
                    q=r.request;u=urlparse(q.url);path=u.path.rstrip('/');headers={'access-control-allow-origin':base,'access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'GET,OPTIONS'}
                    if q.method=='OPTIONS':r.fulfill(status=204,headers=headers)
                    elif q.method!='GET':writes.append(dict(method=q.method,path=path));r.abort()
                    elif path.endswith(('/auth/me','/users/me')):r.fulfill(json=dict(id=OWNER,role=role,is_active=True,email='review@example.test',first_name='Prueba',last_name='Revisión'),headers=headers)
                    elif path.startswith('/api/v1/') or u.netloc!=urlparse(base).netloc:r.fulfill(json=dict(items=[],unread_count=0),headers=headers)
                    else:r.continue_()
                context.route('**/*',route);page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(base+'/manager/admin/review',wait_until='domcontentloaded');expect(page.get_by_role('heading',name='Revisión de evidencias locales',exact=True)).to_be_visible();out=exercise(page,a.artifacts_dir,'a'*40,operational,role,width);checks+=out['checks'];downloads+=out['downloads'];screens+=out['screenshots'];capacity_downloads+=out['capacity_downloads'];coverage_downloads+=out['coverage_downloads'];retest_downloads+=out['retest_downloads'];context.close()
        browser.close()
    assert len(checks)==108 and len(downloads)==24 and len(capacity_downloads)==6 and len(coverage_downloads)==18 and len(retest_downloads)==12 and len(screens)==48 and not errors and not writes
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,downloads=downloads,capacity_downloads=capacity_downloads,coverage_downloads=coverage_downloads,retest_downloads=retest_downloads,capacity_summary_source='synthetic_aggregate_ui_fixture',capacity_measurement_performed=False,screenshots=screens,page_errors=errors,business_writes=writes,synthetic_api=True),indent=2)+'\n');print('PASS108 local evidence review checks;24prior+6capacity+18coverage+12retest downloads;48captures')
if __name__=='__main__':main()
