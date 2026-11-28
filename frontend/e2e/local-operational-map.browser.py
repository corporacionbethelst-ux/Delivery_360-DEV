"""Read the genuine operational map for two staff roles in the isolated marked lab."""
import argparse
import json
from pathlib import Path
import re
import sys
import time
from uuid import uuid4
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery, FINANCIAL_TABLES
from scripts.local_read_benchmark import verify_target

TILE='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#edf4f7"/><text x="10" y="128" font-size="11">Prueba local · sin cartografía real</text></svg>'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chromium',default='/usr/bin/chromium')
    parser.add_argument('--artifacts-dir',required=True,type=Path)
    parser.add_argument('--wait-request-window',action='store_true')
    args=parser.parse_args();tool=Recovery();verify_target(tool)
    if args.wait_request_window:
        for _ in range(61):time.sleep(1)
    protected=FINANCIAL_TABLES|{'riders','notification_logs','notification_preferences'}
    before={k:v for k,v in tool.source_tables().items() if k in protected}
    assert {'riders','notification_logs','notification_preferences'}<=before.keys()
    args.artifacts_dir.mkdir(parents=True,exist_ok=True)
    accounts=json.loads(local_test.ACCOUNTS.read_text());base='http://localhost:'+str(tool.source['web_port'])
    owner=str(uuid4());rider=str(uuid4());email='map134-'+uuid4().hex+'@example.test'
    checks=[];errors=[];rejected=[];reads=[];seeded=False
    def passed(message):checks.append(message);print('passed:',message,flush=True)
    try:
        tool.source_sql("BEGIN; INSERT INTO users(id,email,hashed_password,is_active,is_superuser,first_name,last_name,role,created_at,updated_at) SELECT '"+owner+"'::uuid,'"+email+"',hashed_password,true,false,'Mapa','Laboratorio','REPARTIDOR',NOW() AT TIME ZONE 'UTC',NOW() AT TIME ZONE 'UTC' FROM users WHERE email='gerente.local-test@example.com'; INSERT INTO riders(id,user_id,tier,status,is_online,last_lat,last_lng,last_location_at,vehicle_type,vehicle_ownership_type,wallet_currency,created_at,updated_at) VALUES ('"+rider+"'::uuid,'"+owner+"'::uuid,'BRONCE','INACTIVO',false,0,0,'2026-11-08 12:00:00','MOTO','PROPIO','USD',NOW() AT TIME ZONE 'UTC',NOW() AT TIME ZONE 'UTC'); COMMIT")
        seeded=True
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
            for role,home,path in [('GERENTE','/manager','/manager/operations/live-map'),('OPERADOR','/operator','/operator/live-map')]:
                context=browser.new_context(viewport={'width':1440,'height':1100},timezone_id='America/Caracas',service_workers='block')
                def guard(route):
                    req=route.request;target=urlparse(req.url);api_path=target.path.removeprefix('/api/v1')
                    if target.hostname and target.hostname.endswith('.tile.openstreetmap.org'):
                        route.fulfill(status=200,content_type='image/svg+xml',body=TILE);return
                    if target.path.startswith('/api/v1/'):
                        if req.method not in ('GET','OPTIONS') and not(req.method=='POST' and api_path in ('/auth/login','/auth/refresh')):
                            rejected.append({'method':req.method,'path':api_path});route.abort();return
                        if req.method=='GET':reads.append({'role':role,'path':api_path,'query':target.query})
                        route.continue_();return
                    if target.netloc!=urlparse(base).netloc:
                        route.abort();return
                    route.continue_()
                context.route('**/*',guard)
                page=context.new_page();page.on('pageerror',lambda error:errors.append('browser_exception'))
                page.goto(base+'/login',wait_until='domcontentloaded')
                page.locator('input[type=email]').fill(accounts[role]['email']);page.locator('input[type=password]').fill(accounts[role]['password'])
                page.get_by_role('button',name=re.compile('Iniciar sesi',re.I)).click();page.wait_for_url(base+home,timeout=30000)
                page.goto(base+path,wait_until='domcontentloaded')
                search=page.get_by_role('textbox',name='Buscar repartidor',exact=True)
                expect(search).to_be_visible();search.fill(rider)
                cards=page.get_by_role('region',name='Repartidores consultados',exact=True)
                card=cards.get_by_role('article',name='Repartidor: Mapa Laboratorio',exact=True)
                expect(card).to_be_visible();expect(cards.get_by_role('article')).to_have_count(1)
                expect(card.get_by_text('Coordenadas recibidas: 0, 0',exact=True)).to_be_visible()
                expect(card.get_by_text('Ubicación recibida: 08/11/2026, 08:00:00',exact=True)).to_be_visible()
                expect(card.get_by_text('Desconectado',exact=True)).to_be_visible()
                expect(page.locator('.leaflet-marker-icon').first).to_be_visible()
                assert tool.source_sql("SELECT last_lat::text||','||last_lng::text FROM riders WHERE id='"+rider+"'::uuid")=='0,0'
                passed(role+': real authorized API preserves exact database coordinates, offline state and Caracas observation date')
                page.get_by_role('button',name='Actualizar',exact=True).click()
                expect(page.get_by_role('button',name='Actualizar',exact=True)).to_be_enabled()
                expect(card).to_be_visible();expect(search).to_have_value(rider)
                page.set_viewport_size({'width':390,'height':844})
                page.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
                search.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                assert search.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}")
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                page.screenshot(path=str(args.artifacts_dir/(role.lower()+'-real-mobile.png')),full_page=True,animations='disabled')
                passed(role+': manual read retains filters and mobile controls stay usable without business mutations')
                context.close()
            browser.close()
    finally:
        if seeded:tool.source_sql("DELETE FROM riders WHERE id='"+rider+"'::uuid AND user_id='"+owner+"'::uuid; DELETE FROM users WHERE id='"+owner+"'::uuid AND email='"+email+"'")
        after={k:v for k,v in tool.source_tables().items() if k in protected}
        assert before==after,'Original rider, financial, preference or notification data changed'
    assert not rejected and not errors
    assert all('status=ACTIVE' not in row['query'] for row in reads)
    passed('disposable GPS fixture removed; all original protected tables, rider locations and histories remain identical')
    (args.artifacts_dir/'results.json').write_text(json.dumps({'real_api':True,'real_leaflet':True,'synthetic_tiles':True,'verified_roles':['GERENTE','OPERADOR'],'checks':checks,'rejected_mutations':rejected,'page_errors':errors,'reads':reads,'original_protected_data_unchanged':True,'fixture_removed':True,'protected_tables':sorted(before)},indent=2))


if __name__=='__main__':main()
