"""Read-only operational maps: real Leaflet, synthetic API and labeled local tiles."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

TILE = '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#edf4f7"/><path d="M0 64H256M64 0V256" stroke="#cedfe9"/><text x="12" y="125" font-size="11">Prueba local · sin cartografía real</text></svg>'


def visible_control(control):
    control.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
    assert control.evaluate("e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url',default='http://127.0.0.1:3090')
    parser.add_argument('--chromium',default='/usr/bin/chromium')
    parser.add_argument('--artifacts-dir',required=True,type=Path)
    args=parser.parse_args();base=args.base_url.rstrip('/')
    assert urlparse(base).hostname in ('localhost','127.0.0.1')
    args.artifacts_dir.mkdir(parents=True,exist_ok=True)
    checks=[];writes=[];errors=[];reads=[]
    rows=[{'id':'r134-zero','first_name':'Punto','last_name':'Cero','last_lat':0,'last_lng':0,'last_location_at':'2026-11-08T12:00:00','is_online':True,'status':'ACTIVO'},
          {'id':'r134-offline','first_name':'Punto','last_name':'Conservado','last_lat':10.5,'last_lng':-66.9,'last_location_at':None,'is_online':False,'status':'INACTIVO'},
          {'id':'r134-missing','first_name':'Sin','last_name':'GPS','last_lat':None,'last_lng':None,'is_online':True,'status':'ACTIVO'}]
    def passed(message):checks.append(message);print('passed:',message,flush=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--disable-dev-shm-usage'])
        for role,path in [('GERENTE','/manager/operations/live-map'),('OPERADOR','/operator/live-map')]:
            state={'status':200}
            context=browser.new_context(viewport={'width':1440,'height':1100},timezone_id='America/Caracas',service_workers='block')
            context.add_cookies([{'name':'auth-token','value':'synthetic-134','url':base}])
            context.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic-134');localStorage.setItem('refresh_token','synthetic-refresh-134');")
            context.route_web_socket('**/*',lambda socket:None)
            def intercept(route):
                request=route.request;target=urlparse(request.url);path=target.path
                headers={'access-control-allow-origin':base,'access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'GET,OPTIONS'}
                if request.method=='OPTIONS':route.fulfill(status=204,headers=headers)
                elif target.hostname and target.hostname.endswith('.tile.openstreetmap.org'):route.fulfill(status=200,content_type='image/svg+xml',body=TILE)
                elif path.startswith('/api/v1/') or target.netloc!=urlparse(base).netloc:
                    if request.method!='GET':writes.append({'method':request.method,'path':path});route.abort();return
                    reads.append({'role':role,'path':path,'query':target.query})
                    if path.endswith(('/auth/me','/users/me')):
                        result={'id':'account-134','role':role,'is_active':True,'first_name':'Prueba','last_name':'Local','email':'map134@example.test','created_at':'2026-01-01T00:00:00Z'}
                    elif path=='/api/v1/riders':
                        route.fulfill(status=state['status'],json=rows if state['status']==200 else {'detail':'PRIVATE_MAP_FAILURE'},headers=headers);return
                    elif path=='/api/v1/orders':result=[]
                    elif path.endswith('/active-riders'):result={'riders':[],'alerts':[],'stats':{'activeCount':1,'onlineTotal':2,'staleOver15Min':0,'avgWaitMinutes':None}}
                    else:result=[] if 'alerts' in path else {'items':[],'unread_count':0}
                    route.fulfill(json=result,headers=headers)
                else:route.continue_()
            context.route('**/*',intercept)
            page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(base+path,wait_until='domcontentloaded')
            cards=page.get_by_role('region',name='Repartidores consultados',exact=True)
            visor=page.get_by_role('region',name='Visor cartográfico operativo',exact=True)
            # CSS still observes the retained map while the modal correctly hides background regions from accessibility.
            markers=page.locator('.leaflet-marker-icon')
            expect(markers).to_have_count(2)
            expect(cards.get_by_text('Coordenadas recibidas: 0, 0',exact=True)).to_be_visible()
            expect(cards.get_by_text('Ubicación recibida: 08/11/2026, 08:00:00',exact=True)).to_be_visible()
            expect(cards.get_by_text('Ubicación recibida: Fecha no disponible',exact=True)).to_be_visible()
            expect(page.get_by_role('button',name='Simular Movimiento',exact=True)).to_have_count(0)
            page.screenshot(path=str(args.artifacts_dir/(role.lower()+'-desktop.png')),full_page=True,animations='disabled')
            passed(role+': real Leaflet shows only received points, zero coordinates and original observation dates')
            search=page.get_by_role('textbox',name='Buscar repartidor',exact=True)
            search.fill('Cero');expect(markers).to_have_count(1);expect(cards.get_by_role('article')).to_have_count(1)
            search.fill('');page.get_by_role('combobox',name='Disponibilidad').select_option('OFFLINE')
            expect(markers).to_have_count(1);expect(cards.get_by_text('Coordenadas recibidas: 10.5, -66.9',exact=True)).to_be_visible()
            page.get_by_role('combobox',name='Disponibilidad').select_option('ALL');expect(markers).to_have_count(2)
            passed(role+': list and actual geographic markers share search and status filters')
            for width in (390,320):
                page.set_viewport_size({'width':width,'height':844})
                page.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
                visible_control(search)
                visible_control(page.get_by_role('combobox',name='Disponibilidad'))
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                a=cards.bounding_box();b=visor.bounding_box();assert a and b and a['y']>=b['y']+b['height']-1
                page.screenshot(path=str(args.artifacts_dir/(role.lower()+'-'+str(width)+'.png')),full_page=True,animations='disabled')
            passed(role+': 320/390px controls are unobstructed and the list never covers the map')
            state['status']=503
            refresh=page.get_by_role('button',name='Actualizar',exact=True);refresh.click()
            modal=page.get_by_role('dialog',name='No se pudo actualizar el mapa',exact=True)
            expect(modal).to_be_visible();expect(markers).to_have_count(2);expect(modal).not_to_contain_text('PRIVATE_MAP_FAILURE')
            bounds=modal.bounding_box();assert bounds and abs(bounds['x']+bounds['width']/2-160)<2
            visible_control(modal.get_by_role('button',name='Cerrar',exact=True))
            modal.get_by_role('button',name='Cerrar',exact=True).click()
            state['status']=403;refresh.click();expect(modal).to_be_visible();expect(markers).to_have_count(0)
            modal.get_by_role('button',name='Cerrar',exact=True).click()
            state['status']=200;refresh.click();expect(markers).to_have_count(2)
            passed(role+': centered generic failure retains data, denied access clears it, authorized recovery restores it')
            context.close()
        browser.close()
    assert not writes and not errors
    assert all('status=ACTIVE' not in row['query'] for row in reads)
    (args.artifacts_dir/'results.json').write_text(json.dumps({'real_leaflet':True,'synthetic_api':True,'synthetic_tiles':True,'checks':checks,'rejected_mutations':writes,'page_errors':errors,'reads':reads},indent=2))


if __name__=='__main__':main()
