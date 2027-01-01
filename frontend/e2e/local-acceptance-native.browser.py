"""Real local accounts export incomplete declarations without changing protected data."""
import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES, verify_target
from playwright.sync_api import sync_playwright, expect

def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--chromium', default='/usr/bin/chromium'); p.add_argument('--artifacts-dir', type=Path, required=True); p.add_argument('--revision', required=True); p.add_argument('--wait-request-window', action='store_true'); a = p.parse_args()
    tool = Recovery(); verify_target(tool)
    from scripts.local_acceptance import revision
    revision(a.revision)
    if a.wait_request_window:
        for _ in range(61): time.sleep(1)
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location('acceptance_ui', Path(__file__).with_name('local-acceptance.browser.py')); ui = importlib.util.module_from_spec(spec); spec.loader.exec_module(ui)
    tables = OPERATIONAL_TABLES | {'audit_logs'}; before = tool.source_tables(); assert tables <= before.keys(); before = {t: before[t] for t in sorted(tables)}
    accounts = json.loads(local_test.ACCOUNTS.read_text()); base = 'http://localhost:' + str(tool.source['web_port']); api = 'http://localhost:' + str(tool.source['api_port']) + '/api/v1'
    checks, errors, rejected, writes, downloads, screens = [], [], [], [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=a.chromium, args=['--no-sandbox', '--disable-dev-shm-usage'])
        for role in ('SUPERADMIN', 'GERENTE'):
            c = browser.new_context(viewport=dict(width=320, height=844), locale='es-VE', timezone_id='America/Caracas', reduced_motion='reduce', service_workers='block', accept_downloads=True); c.set_default_timeout(20000)
            account = accounts[role]; response = c.request.post(api + '/auth/login', form=dict(username=account['email'], password=account['password']), max_redirects=0); assert response.status == 200; pair = response.json()
            me = c.request.get(api + '/auth/me', headers={'Authorization': 'Bearer ' + pair['access_token']}, max_redirects=0); assert me.status == 200 and me.json()['role'] == role; owner = me.json()['id']
            c.add_cookies([dict(name='auth-token', value=pair['access_token'], url=base)])
            c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token'," + json.dumps(pair['access_token']) + ");localStorage.setItem('refresh_token'," + json.dumps(pair['refresh_token']) + ");")
            def guard(route):
                q = route.request; u = urlparse(q.url); path = u.path.rstrip('/')
                if u.hostname not in ('localhost', '127.0.0.1') or u.port not in (tool.source['web_port'], tool.source['api_port']): rejected.append('external'); route.abort(); return
                if path.startswith('/api/v1/') and q.method not in ('GET', 'OPTIONS') and path not in ('/api/v1/auth/login', '/api/v1/auth/refresh', '/api/v1/auth/logout', '/api/v1/notifications/read', '/api/v1/notifications/read-all'):
                    writes.append(dict(method=q.method, path=path)); route.abort(); return
                route.continue_()
            c.route('**/*', guard); page = c.new_page(); page.on('pageerror', lambda e: errors.append(str(e))); page.goto(base + '/manager/admin/acceptance', wait_until='domcontentloaded')
            expect(page.get_by_role('heading', name='Aceptación local', exact=True, level=1)).to_be_visible(); ui.begin(page, a.revision)
            page.get_by_role('combobox').first.select_option('blocked'); page.get_by_role('textbox', name='Observación: Crear una orden USD', exact=True).fill('Ensayo automático del centro; aceptación humana pendiente')
            data = ui.download(page, a.artifacts_dir, f'declaration-{role}.json', a.revision)
            assert data['context']['operator_id'] == owner and data['context']['operator_role'] == role and data['counts'] == dict(not_run=14, passed=0, failed=0, blocked=1) and not data['ready_for_review']
            downloads.append(dict(file=f'declaration-{role}.json', role=role, counts=data['counts']))
            save = page.get_by_role('button', name='He guardado el informe JSON actualizado', exact=True)
            expect(save).to_be_enabled()
            expect(page.get_by_label('Conservación del borrador', exact=True)).to_contain_text('Cambios pendientes de guardar')
            save.click()
            expect(page.get_by_label('Conservación del borrador', exact=True)).to_contain_text('Copia conservada')
            note = page.get_by_role('textbox', name='Observación: Crear una orden USD', exact=True)
            original_note = note.input_value()
            note.fill('Ensayo automático: observación modificada después de conservar el archivo')
            expect(save).to_be_disabled()
            page.get_by_role('link', name='Revisar informes de varios responsables', exact=True).click()
            leaving = page.get_by_role('dialog', name='¿Salir de la ronda sin guardar?', exact=True)
            expect(leaving).to_be_visible()
            leaving.get_by_role('button', name='Continuar con la ronda', exact=True).click()
            expect(note).to_have_value('Ensayo automático: observación modificada después de conservar el archivo')
            note.fill(original_note)
            expect(page.get_by_label('Conservación del borrador', exact=True)).to_contain_text('Copia conservada')
            checks.append(role + ': saved-copy acknowledgement applies only to the downloaded results; cancelled navigation preserves all edits')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'); page.get_by_role('heading', name='Aceptación local', exact=True, level=1).scroll_into_view_if_needed(); name = f'acceptance-{role}-320.png'; page.screenshot(path=str(a.artifacts_dir / name), animations='disabled'); screens.append(name)
            checks.append(role + ': real authenticated account exports only an incomplete operator declaration, no approval or business writes'); c.close()
        browser.close()
    after = tool.source_tables(); assert all(after[t] == value for t, value in before.items()); assert not errors and not writes and not rejected
    checks.append('all protected operational tables and audit logs unchanged')
    (a.artifacts_dir / 'results.json').write_text(json.dumps(dict(checks=checks, screenshots=screens, downloads=downloads, writes=writes, page_errors=errors, rejected=rejected, protected_before=before, protected_after={t:after[t] for t in before}, source_revision=a.revision, real_accounts=True, human_acceptance=False, changes_readiness=False), indent=2) + '\n')
    print('PASS real Superadmin/Gerente declaration exports; protected data unchanged; human acceptance pending')
if __name__ == '__main__': main()
