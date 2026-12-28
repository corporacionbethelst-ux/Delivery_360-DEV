"""Private document selection, lost acknowledgements and safe GET recovery; synthetic API only."""
import argparse,json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-url',default='http://127.0.0.1:3072');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',required=True,type=Path);args=p.parse_args();base=args.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');args.artifacts_dir.mkdir(parents=True,exist_ok=True)
    owner='00000000-0000-4000-a000-000000000312';ids=['00000000-0000-4000-a000-000000000801','00000000-0000-4000-a000-000000000802'];state={'failure':True,'denied':False};docs=[];writes=[];errors=[];unrelated=[];checks=[]
    def passed(message):checks.append(message);print('passed:',message,flush=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);context=browser.new_context(viewport={'width':1440,'height':1100},timezone_id='Pacific/Honolulu',service_workers='block');context.add_cookies([{'name':'auth-token','value':'synthetic-docs','url':base}]);context.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic-docs');localStorage.setItem('refresh_token','synthetic-refresh');");context.route_web_socket('**/*',lambda socket:None)
        def intercept(route):
            req=route.request;target=urlparse(req.url);path=target.path
            if path.endswith(('/auth/me','/users/me')):route.fulfill(json={'id':owner,'role':'REPARTIDOR','is_active':True,'email':'synthetic@example.test','first_name':'Ana','last_name':'Prueba'})
            elif path=='/api/v1/riders/me/documents' and req.method=='GET':route.fulfill(status=403 if state['denied'] else 503 if state['failure'] else 200,json={'detail':'PRIVATE_INTERNAL_VALUE'} if state['denied'] or state['failure'] else docs)
            elif path=='/api/v1/riders/me/documents/upload' and req.method=='POST':
                kind='LICENCIA' if not writes else 'SEGURO';assert kind in (req.post_data or '') and len(writes)<2
                item={'id':ids[len(writes)],'type':kind,'status':'PENDIENTE','revision':'b'*64,'file_url':'/private/not-used','rejection_reason':None,'created_at':'2026-10-30T03:30:00','updated_at':None};docs.append(item);writes.append(kind)
                if len(writes)==1:route.fulfill(status=503,json={'detail':'PRIVATE_INTERNAL_VALUE'})
                else:state['denied']=True;route.fulfill(json={k:item[k] for k in ['id','type','status','revision']})
            elif '/api/v1/riders/documents/' in path and path.endswith('/download'):
                route.fulfill(status=409,json={'detail':'PRIVATE_INTERNAL_VALUE'})
            elif req.method not in ('GET','OPTIONS'):unrelated.append(path);route.abort()
            elif path.startswith('/api/'):route.fulfill(json={'items':[],'unread_count':0})
            else:route.continue_()
        context.route('**/*',intercept);page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)));page.goto(base+'/rider/profile/documents',wait_until='domcontentloaded');modal=page.get_by_role('dialog',name='Documentación por confirmar',exact=True);expect(modal).to_be_visible();expect(page.get_by_text('No hay documentos registrados en la consulta confirmada.',exact=True)).to_have_count(0);state['failure']=False;modal.get_by_role('button',name='Consultar de nuevo',exact=True).click();expect(page.get_by_text('No hay documentos registrados en la consulta confirmada.',exact=True)).to_be_visible();passed('read outages never become empty documentation and explicit GET recovery restores the confirmed state')
        page.get_by_label('Archivo para Licencia de conducción',exact=True).set_input_files({'name':'synthetic.pdf','mimeType':'application/pdf','buffer':b'%PDF-1.4 synthetic'})
        modal=page.get_by_role('dialog',name='Confirmar envío de documento',exact=True);expect(modal).to_be_visible();assert not writes;modal.get_by_role('button',name='Confirmar envío',exact=True).click();expect(page.get_by_role('dialog',name='Resultado del envío por confirmar',exact=True)).to_be_visible();assert writes==['LICENCIA'];page.reload(wait_until='domcontentloaded');expect(page.get_by_role('region',name='Aviso local de envío',exact=True)).to_be_visible();expect(page.get_by_text('Pendiente de revisión',exact=True)).to_be_visible();assert writes==['LICENCIA'];passed('file selection needs confirmation and lost acknowledgement survives reload without repeating the upload')
        for width in (1440,390,320):
            page.set_viewport_size({'width':width,'height':950});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.screenshot(path=str(args.artifacts_dir/f'documents-{width}.png'),animations='disabled')
        page.get_by_role('button',name='Descargar documento',exact=True).click();modal=page.get_by_role('dialog',name='Descarga por confirmar',exact=True);expect(modal).to_be_visible();expect(page.locator('article')).to_have_count(0);modal.get_by_role('button',name='Consultar de nuevo',exact=True).click();expect(modal).to_have_count(0);expect(page.get_by_text('Pendiente de revisión',exact=True)).to_be_visible();passed('revision conflict uses a centered safe download modal and explicit GET recovery')
        page.get_by_role('button',name='Revisar retirada del aviso',exact=True).click();modal=page.get_by_role('dialog',name='Retirar aviso local',exact=True);expect(modal).to_be_visible();modal.get_by_role('button',name='Retirar solo el aviso',exact=True).click();assert writes==['LICENCIA'];passed('reviewed reminder removal only changes the current tab and never sends a file')
        page.get_by_label('Archivo para Seguro del vehículo',exact=True).set_input_files({'name':'synthetic.pdf','mimeType':'application/pdf','buffer':b'%PDF-1.4 synthetic'});modal=page.get_by_role('dialog',name='Confirmar envío de documento',exact=True);modal.get_by_role('button',name='Confirmar envío',exact=True).click();modal=page.get_by_role('dialog',name='Envío confirmado; lectura por revisar',exact=True);expect(modal).to_be_visible();expect(page.locator('article')).to_have_count(0);expect(page.get_by_text('Se recibió un comprobante válido del envío. Revisa por separado el estado actual y la aprobación.',exact=True)).to_have_count(1);expect(page.get_by_text('PRIVATE_INTERNAL_VALUE',exact=True)).to_have_count(0);page.screenshot(path=str(args.artifacts_dir/'confirmed-restricted-320.png'),animations='disabled');assert writes==['LICENCIA','SEGURO'] and not unrelated and not errors;passed('a confirmed receipt followed by forbidden read retires private rows and never invents approval or retries a POST')
        context.close();browser.close()
    (args.artifacts_dir/'results.json').write_text(json.dumps({'synthetic_api':True,'real_business_writes':False,'checks':checks,'uploads':writes,'unrelated_requests':unrelated,'page_errors':errors},indent=2))
if __name__=='__main__':main()
