"""Guided acceptance UI with intercepted API; declarations never grant approval."""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.local_acceptance import review

SHA = 'a' * 40
def begin(page, revision=SHA):
    page.get_by_label('Revisión Git (40 caracteres)', exact=True).fill(revision)
    page.get_by_label('Dispositivo', exact=True).fill('Laboratorio automatizado; no aceptación humana')
    page.get_by_label('Navegador', exact=True).fill('Chromium automatizado')
    page.get_by_role('button', name='Iniciar ronda', exact=True).click()

def download(page, directory, name, revision=SHA):
    with page.expect_download() as pending:
        page.get_by_role('button', name='Descargar informe JSON', exact=True).click()
    item = pending.value
    assert item.failure() is None and item.suggested_filename == 'delivery360-aceptacion-' + revision[:12] + '.json'
    path = directory / name; item.save_as(path)
    data = json.loads(path.read_text()); result = review(data, revision)
    assert not result['acceptance_verified'] and not result['authenticity_verified'] and not result['changes_readiness']
    assert result['baseline'] == dict(verified=23, total=35, percent=66)
    return data

def inside(locator):
    locator.scroll_into_view_if_needed()
    assert locator.evaluate('e=>{const r=e.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight}')

def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--base-url', default='http://127.0.0.1:3072'); p.add_argument('--chromium', default='/usr/bin/chromium'); p.add_argument('--artifacts-dir', type=Path, required=True); a = p.parse_args()
    base = a.base_url.rstrip('/'); assert urlparse(base).hostname in ('localhost', '127.0.0.1'); a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    checks, writes, errors, screens, files = [], [], [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=a.chromium, args=['--no-sandbox', '--disable-dev-shm-usage'])
        for width in (320, 390, 1280):
            for role in ('SUPERADMIN', 'GERENTE'):
                for case in (('partial',) if width == 1280 else ('partial', 'all-pass', 'failed-note', 'reset', 'credentials', 'download-error')):
                    c = browser.new_context(viewport=dict(width=width, height=844), locale='es-VE', reduced_motion='reduce', service_workers='block', accept_downloads=True)
                    c.set_default_timeout(20000); c.set_default_navigation_timeout(90000)
                    c.add_cookies([dict(name='auth-token', value='synthetic212', url=base)])
                    c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic212');localStorage.setItem('refresh_token','refresh212');")
                    if case == 'download-error': c.add_init_script("URL.createObjectURL=()=>{throw Error('private212')}")
                    c.route_web_socket('**/*', lambda ws: None)
                    def route(r):
                        q = r.request; u = urlparse(q.url); path = u.path.rstrip('/'); h = {'access-control-allow-origin': base, 'access-control-allow-headers': 'authorization,content-type', 'access-control-allow-methods': 'GET,OPTIONS'}
                        if q.method == 'OPTIONS': r.fulfill(status=204, headers=h)
                        elif q.method != 'GET': writes.append(dict(method=q.method, path=path)); r.abort()
                        elif path.endswith(('/auth/me', '/users/me')): r.fulfill(json=dict(id='11111111-1111-4111-8111-111111111111', role=role, is_active=True, email='local212@example.test', first_name='Prueba', last_name='Local'), headers=h)
                        elif path.startswith('/api/v1/') or u.netloc != urlparse(base).netloc: r.fulfill(json=dict(items=[], unread_count=0), headers=h)
                        else: r.continue_()
                    c.route('**/*', route); page = c.new_page(); page.on('pageerror', lambda e: errors.append(str(e)))
                    page.goto(base + '/manager/admin/acceptance', wait_until='domcontentloaded')
                    expect(page.get_by_role('heading', name='Aceptación local', exact=True, level=1)).to_be_visible(timeout=20000)
                    expect(page.get_by_role('link', name='Aceptación local', exact=True)).to_have_attribute('href', '/manager/admin/acceptance')
                    def capture(suffix):
                        name = f'{case}-{role}-{width}-{suffix}.png'; page.screenshot(path=str(a.artifacts_dir / name), animations='disabled'); screens.append(name)
                    expect(page.get_by_role('combobox')).to_have_count(15)
                    for select in page.get_by_role('combobox').all(): expect(select).to_be_disabled()
                    if case == 'partial':
                        page.get_by_role('button', name='Iniciar ronda', exact=True).click(); d = page.get_by_role('dialog', name='Revisa la ronda'); expect(d).to_be_visible(); inside(d.get_by_role('button', name='Entendido')); capture('modal'); d.get_by_role('button', name='Entendido').click()
                    begin(page); expect(page.get_by_label('Dispositivo', exact=True)).to_be_disabled()
                    if case == 'all-pass':
                        for select in page.get_by_role('combobox').all(): select.select_option('passed')
                        data = download(page, a.artifacts_dir, f'{case}-{role}-{width}.json'); assert data['counts']['passed'] == 15 and data['ready_for_review']; files.append(f'{case}-{role}-{width}.json')
                    elif case == 'failed-note':
                        page.get_by_role('combobox').first.select_option('failed'); page.get_by_role('button', name='Descargar informe JSON', exact=True).click(); d = page.get_by_role('dialog'); expect(d).to_contain_text('observaciones'); inside(d.get_by_role('button', name='Entendido')); d.get_by_role('button', name='Entendido').click()
                        page.get_by_role('textbox', name='Observación: Crear una orden USD', exact=True).fill('Incidencia simulada: no es evidencia humana')
                        data = download(page, a.artifacts_dir, f'{case}-{role}-{width}.json'); assert data['counts']['failed'] == 1 and data['counts']['not_run'] == 14 and not data['ready_for_review']; files.append(f'{case}-{role}-{width}.json')
                    elif case == 'reset':
                        page.get_by_role('combobox').first.select_option('passed'); page.get_by_role('button', name='Preparar otra ronda', exact=True).click(); d = page.get_by_role('dialog'); inside(d.get_by_role('button', name='Conservar ronda')); d.get_by_role('button', name='Conservar ronda').click(); expect(page.get_by_test_id('declared-count')).to_have_text('1/15')
                        page.get_by_role('button', name='Preparar otra ronda', exact=True).click(); d = page.get_by_role('dialog'); inside(d.get_by_role('button', name='Retirar borrador y continuar')); d.get_by_role('button', name='Retirar borrador y continuar').click(); expect(page.get_by_test_id('declared-count')).to_have_text('0/15'); expect(page.get_by_label('Dispositivo', exact=True)).to_have_value(''); expect(page.get_by_role('combobox').first).to_be_disabled()
                    elif case == 'credentials':
                        page.get_by_role('combobox').first.select_option('passed'); page.evaluate("localStorage.setItem('access_token','rotated212');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:'rotated212',oldValue:'synthetic212',storageArea:localStorage}))")
                        expect(page.get_by_role('button', name='Descargar informe JSON', exact=True)).to_have_count(0); expect(page.get_by_label('Dispositivo', exact=True)).to_have_value('')
                    elif case == 'download-error':
                        page.get_by_role('button', name='Descargar informe JSON', exact=True).click(); d = page.get_by_role('dialog'); expect(d).to_contain_text('No se pudo descargar'); expect(d).not_to_contain_text('private212'); inside(d.get_by_role('button', name='Entendido')); d.get_by_role('button', name='Entendido').click()
                    else:
                        save = page.get_by_role('button', name='He guardado el informe JSON actualizado', exact=True)
                        expect(save).to_be_disabled()
                        page.get_by_role('link', name='Revisar informes de varios responsables', exact=True).click()
                        leaving = page.get_by_role('dialog', name='¿Salir de la ronda sin guardar?', exact=True)
                        expect(leaving).to_be_visible(); inside(leaving.get_by_role('button', name='Continuar con la ronda', exact=True)); capture('leave-modal')
                        leaving.get_by_role('button', name='Continuar con la ronda', exact=True).click()
                        inside(page.get_by_role('button', name='Descargar informe JSON', exact=True)); data = download(page, a.artifacts_dir, f'{case}-{role}-{width}.json'); assert data['counts']['not_run'] == 15; files.append(f'{case}-{role}-{width}.json')
                        expect(save).to_be_enabled()
                        expect(page.get_by_label('Conservación del borrador', exact=True)).to_contain_text('Cambios pendientes de guardar')
                        save.click()
                        expect(page.get_by_label('Conservación del borrador', exact=True)).to_contain_text('Copia conservada')
                        page.get_by_role('textbox', name='Observación: Crear una orden USD', exact=True).fill('Synthetic edit after saved-copy acknowledgement')
                        expect(save).to_be_disabled()
                        expect(page.get_by_label('Conservación del borrador', exact=True)).to_contain_text('Cambios pendientes de guardar')
                        page.get_by_role('textbox', name='Observación: Crear una orden USD', exact=True).fill('')
                        expect(page.get_by_label('Conservación del borrador', exact=True)).to_contain_text('Copia conservada')
                        capture('form')
                    expect(page.get_by_role('region', name='Avance verificado')).to_contain_text('66%')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    page.get_by_role('heading', name='Aceptación local', exact=True, level=1).scroll_into_view_if_needed(); name = f'{case}-{role}-{width}.png'; page.screenshot(path=str(a.artifacts_dir / name), animations='disabled'); screens.append(name)
                    checks.append(f'{width}:{role}:{case}; declaration isolated, baseline unchanged, no business writes'); c.close()
        browser.close()
    assert len(checks) == 26 and len(files) == 14 and not writes and not errors
    (a.artifacts_dir / 'results.json').write_text(json.dumps(dict(checks=checks, screenshots=screens, downloads=files, writes=writes, page_errors=errors, synthetic_api=True, human_acceptance=False), indent=2) + '\n')
    print('PASS 26 guided-acceptance UI cases, 14 cross-language reports, zero business writes')
if __name__ == '__main__': main()
