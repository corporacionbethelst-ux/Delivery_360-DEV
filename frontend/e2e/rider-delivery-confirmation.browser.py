"""Production rider completion UI; explicitly simulated API, never real money."""
import argparse,json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect
ORDER='00000000-0000-4000-a000-000000000150'
DELIVERY='00000000-0000-4000-a000-000000000151'
RIDER='00000000-0000-4000-a000-000000000152'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--base-url',default='http://127.0.0.1:3096');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--artifacts-dir',type=Path,required=True);a=p.parse_args();base=a.base_url.rstrip('/');assert urlparse(base).hostname in ('localhost','127.0.0.1');a.artifacts_dir.mkdir(parents=True,exist_ok=True)
 state=dict(status='EN_ROUTE',mode='ok',role='REPARTIDOR');reads=[];writes=[];errors=[];checks=[];held=[]
 def passed(t):checks.append(t);print('passed:',t,flush=True)
 def order():return dict(id=ORDER,external_id='OTP-150',customer_name='Destinatario de pruebas',customer_phone='123',pickup_name='Origen confirmado',pickup_address='Dirección de recogida',delivery_address='Dirección de destino conservada',status='ENTREGADO' if state['status']=='COMPLETADA' else 'FALLIDO' if state['status']=='FALLIDA' else 'EN_RUTA',created_at='2026-12-03T02:15:00',assigned_rider_id=RIDER,rider_id=RIDER,items=[],currency=None,pricing=None,total=12,subtotal=10,delivery_fee=2,delivery=dict(id=DELIVERY,order_id=ORDER,rider_id=RIDER,status=state['status'],started_at='2026-12-03T02:15:00'))
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chromium,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=browser.new_context(viewport=dict(width=1440,height=1050),timezone_id='Asia/Tokyo',service_workers='block');ctx.set_default_timeout(20000)
  ctx.add_cookies([dict(name='auth-token',value='rider150-browser',url=base)]);ctx.add_init_script("if(!localStorage.getItem('rider150-init')){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','rider150-browser');localStorage.setItem('refresh_token','rider150-refresh');localStorage.setItem('rider150-init','yes')}")
  ctx.route_web_socket('**/*',lambda socket:None)
  def route_request(route):
   req=route.request;u=urlparse(req.url);path=u.path.removeprefix('/api/v1')
   if not u.path.startswith('/api/v1/'):
    if u.netloc!=urlparse(base).netloc:route.abort()
    else:route.continue_()
    return
   def reply(data,status=200):route.fulfill(status=status,json=data,headers={'access-control-allow-origin':base,'access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'GET,PATCH,POST,OPTIONS'})
   if req.method=='OPTIONS':reply({},204);return
   if req.method=='PATCH' and path=='/deliveries/'+DELIVERY+'/status':
    body=req.post_data_json;assert body['status'] in ('COMPLETADA','EN_PICKUP','EN_ROUTE','EN_DESTINO') and 'otp_code' not in req.url
    writes.append(dict(method='PATCH',delivery_identity_bound=True,has_code='otp_code' in body,leading_zeros_preserved=body.get('otp_code')=='000123',mode=state['mode'],target=body['status']))
    if state['mode']=='pending':held.append(route);return
    if state['mode']=='reject':reply({'detail':'private database 999999'},400);return
    if state['mode']=='bad-id':reply(dict(id='foreign-private',order_id=ORDER,status=body['status']));return
    state['status']=body['status']
    if state['mode']=='lost':route.abort(error_code='connectionreset');return
    reply(dict(id=DELIVERY,order_id=ORDER,status=body['status']));return
   if req.method=='POST' and path=='/deliveries/'+DELIVERY+'/fail':
    body=req.post_data_json;assert body['failure_cause']=='CLIENTE_NO_ESTA'
    writes.append(dict(method='POST',delivery_identity_bound=True,target='FALLIDA',mode=state['mode'],notes_recorded=False))
    if state['mode']=='pending':held.append(route);return
    state['status']='FALLIDA';reply(dict(id=DELIVERY,order_id=ORDER,status='FALLIDA'));return
   if req.method!='GET':errors.append('Unexpected business write '+path);route.abort();return
   reads.append(path)
   if path in ('/auth/me','/users/me'):reply(dict(id='rider150',role=state['role'],is_active=True,email='rider150@example.test',first_name='Rider',last_name='150',created_at='2026-11-01T00:00:00Z'))
   elif path=='/orders/'+ORDER:reply(order())
   elif path=='/deliveries/bonuses/exact':reply({'detail':'unavailable'},503)
   elif 'notifications' in path:reply(dict(items=[],unread_count=0))
   else:reply([])
  ctx.route('**/*',route_request);page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:(errors.append('Native dialog'),d.dismiss()))
  page.expose_function('__otpPendingWriteCount',lambda:len(held))
  def load():
   page.goto(base+'/rider/my-orders/'+ORDER,wait_until='domcontentloaded');expect(page.get_by_role('button',name='Entregado',exact=True)).to_be_enabled()
  def open_dialog():
   page.get_by_role('button',name='Entregado',exact=True).click();d=page.get_by_role('dialog',name='Confirmar entrega',exact=True);expect(d).to_be_visible();return d
  marker='delivery360-rider-transition-v1:rider150:'+ORDER
  def stored():return page.evaluate('(key)=>sessionStorage.getItem(key)',marker)
  def retire():
   original=stored();count=len(writes);page.get_by_role('button',name='Revisar retiro del recordatorio',exact=True).click();d=page.get_by_role('dialog',name='Retirar recordatorio local',exact=True);expect(d).to_be_visible()
   for width in (320,390):
    page.set_viewport_size(dict(width=width,height=844));page.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
    page.wait_for_function("()=>{const d=[...document.querySelectorAll('[role=dialog]')].find(x=>x.textContent.includes('Retirar recordatorio local'));if(!d)return false;const r=d.getBoundingClientRect();return Math.abs(r.x+r.width/2-innerWidth/2)<2&&r.top>=0&&r.bottom<=innerHeight+1;}")
    for control in (d.get_by_role('button',name='Retirar solo este recordatorio',exact=True),d.get_by_role('button',name='Conservar recordatorio',exact=True)):
     control.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})");assert control.evaluate("el=>{const r=el.getBoundingClientRect(),h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.left>=0&&r.right<=innerWidth+1&&(h===el||el.contains(h));}")
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.screenshot(path=str(a.artifacts_dir/f'retirement-{width}.png'),animations='disabled')
   d.get_by_role('button',name='Conservar recordatorio',exact=True).click();assert stored()==original
   page.get_by_role('button',name='Revisar retiro del recordatorio',exact=True).click();d=page.get_by_role('dialog',name='Retirar recordatorio local',exact=True);d.get_by_role('button',name='Retirar solo este recordatorio',exact=True).click()
   expect(page.get_by_role('region',name='Revisión del envío de entrega',exact=True)).to_have_count(0);assert stored() is None and len(writes)==count
  load();expect(page.get_by_text('Dirección de recogida',exact=True)).to_be_visible();expect(page.get_by_text('22:15',exact=True)).to_be_visible();passed('verified rider sees canonical pickup, destination and Caracas timeline')
  dialog=open_dialog();assert not writes;expect(dialog).to_contain_text('Dirección de destino conservada');passed('opening confirmation has no business write and identifies the recipient and destination')
  for width in (320,390):
   page.set_viewport_size(dict(width=width,height=844));page.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
   box=dialog.bounding_box();assert box and abs(box['x']+box['width']/2-width/2)<2 and box['height']<=844*.9+2
   controls=[dialog.get_by_label('Código OTP de entrega (si corresponde)'),dialog.get_by_role('button',name='Confirmar entrega',exact=True),dialog.get_by_role('button',name='Volver sin confirmar',exact=True),dialog.get_by_role('button',name='Cerrar confirmación',exact=True)]
   for control in controls:
    control.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})");assert control.evaluate("el=>{const r=el.getBoundingClientRect(),h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.left>=0&&r.right<=innerWidth+1&&(h===el||el.contains(h));}")
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');assert dialog.evaluate('el=>el.scrollWidth<=el.clientWidth+1');dialog.evaluate('el=>el.scrollTop=0');page.screenshot(path=str(a.artifacts_dir/f'confirmation-{width}.png'),animations='disabled')
  passed('centered confirmation, code field and all controls remain operable at320/390px')
  dialog.get_by_label('Código OTP de entrega (si corresponde)').fill('000123');page.keyboard.press('Escape');expect(dialog).to_have_count(0);dialog=open_dialog();expect(dialog.get_by_label('Código OTP de entrega (si corresponde)')).to_have_value('');assert not writes;passed('cancellation discards the code and reopening does not dispatch a mutation')
  state['mode']='pending';dialog.get_by_role('button',name='Confirmar entrega',exact=True).evaluate('el=>{el.click();el.click()}');expect(dialog.get_by_role('button',name='Confirmando…',exact=True)).to_be_disabled()
  page.wait_for_function('async()=>await window.__otpPendingWriteCount()>0')
  assert len(writes)==1 and not writes[-1]['has_code'];expect(dialog.get_by_role('button',name='Volver sin confirmar',exact=True)).to_be_disabled();page.keyboard.press('Escape');expect(dialog).to_be_visible();page.screenshot(path=str(a.artifacts_dir/'pending-390.png'),animations='disabled')
  state['status']='COMPLETADA';held.pop().fulfill(status=200,json=dict(id=DELIVERY,order_id=ORDER,status='COMPLETADA'));expect(page.get_by_text('Orden: ENTREGADO',exact=True)).to_be_visible();passed('double click sends one delivery-bound request; a no-OTP closure is confirmed through a fresh read')
  state.update(status='EN_ROUTE',mode='reject');load();dialog=open_dialog();dialog.get_by_label('Código OTP de entrega (si corresponde)').fill('999999');dialog.get_by_role('button',name='Confirmar entrega',exact=True).click();expect(dialog.get_by_role('alert')).to_contain_text('No se pudo confirmar');expect(dialog).not_to_contain_text('private database');expect(dialog.get_by_label('Código OTP de entrega (si corresponde)')).to_have_value('');n=len(writes);page.screenshot(path=str(a.artifacts_dir/'error-390.png'),animations='disabled');dialog.get_by_role('button',name='Consultar estado actual',exact=True).click();expect(page.get_by_role('button',name='Entregado',exact=True)).to_be_disabled();expect(page.get_by_text('Consulta explícita confirmada',exact=True)).to_be_visible();assert stored() is not None and len(writes)==n;retire();expect(page.get_by_role('button',name='Entregado',exact=True)).to_be_enabled();passed('rejected code stays in a sanitized central modal and requires a read plus separate local retirement without automatic replay')
  state['mode']='ok';dialog=open_dialog()
  expect(page.locator('[data-sonner-toast]').first).to_be_visible()
  assert dialog.evaluate("el=>{const notices=[...document.querySelectorAll('[data-sonner-toaster]')];return notices.length>0&&notices.every(n=>Number(getComputedStyle(el).zIndex)>Number(getComputedStyle(n).zIndex));}")
  page.screenshot(path=str(a.artifacts_dir/'notice-overlap-390.png'),animations='disabled')
  dialog.get_by_label('Código OTP de entrega (si corresponde)').fill('000123');dialog.get_by_role('button',name='Confirmar entrega',exact=True).click();expect(page.get_by_text('Orden: ENTREGADO',exact=True)).to_be_visible();assert writes[-1]['leading_zeros_preserved'];passed('OTP leading zeros reach the JSON body with the canonical Delivery.id and never the URL')
  state.update(status='EN_ROUTE',mode='lost');load();dialog=open_dialog();dialog.get_by_label('Código OTP de entrega (si corresponde)').fill('000123');dialog.get_by_role('button',name='Confirmar entrega',exact=True).click();expect(dialog.get_by_role('alert')).to_be_visible();n=len(writes);original=stored();assert original and set(json.loads(original))=={'version','owner','order','delivery','target','key'}
  page.reload(wait_until='domcontentloaded');expect(page.get_by_text('Orden: ENTREGADO',exact=True)).to_be_visible();expect(page.get_by_role('button',name='Revisar retiro del recordatorio',exact=True)).to_have_count(0);assert stored()==original and len(writes)==n
  page.get_by_role('button',name='Consultar estado actual',exact=True).click();expect(page.get_by_text('Consulta explícita confirmada',exact=True)).to_be_visible();assert stored()==original and len(writes)==n;retire();passed('lost acknowledgement survives reload; explicit terminal GET and separate local retirement send no replay and store no OTP')
  state.update(status='EN_ROUTE',mode='bad-id');load();dialog=open_dialog();dialog.get_by_role('button',name='Confirmar entrega',exact=True).click();expect(dialog.get_by_role('alert')).to_be_visible();expect(dialog).not_to_contain_text('foreign-private');expect(page.get_by_text('Orden: ENTREGADO',exact=True)).to_have_count(0);passed('HTTP200 with another delivery identity is treated as unconfirmed, never as success')
  page.get_by_role('button',name='Consultar estado actual',exact=True).click();expect(page.get_by_text('Consulta explícita confirmada',exact=True)).to_be_visible();retire()
  state.update(status='INICIADA',mode='ok');page.goto(base+'/rider/my-orders/'+ORDER,wait_until='domcontentloaded');expect(page.get_by_role('button',name='Recolectar Pedido',exact=True)).to_be_enabled();n=len(writes)
  page.get_by_role('button',name='Recolectar Pedido',exact=True).click();expect(page.get_by_text('Entrega: EN PICKUP',exact=True)).to_be_visible();assert stored() is None
  page.get_by_role('button',name='En Ruta',exact=True).click();expect(page.get_by_text('Entrega: EN ROUTE',exact=True)).to_be_visible();assert stored() is None and len(writes)==n+2;passed('pickup and route each require matching delivery acknowledgements and fresh GET before clearing their local reminder')
  page.get_by_role('button',name='Reportar Fallo',exact=True).click();failure=page.get_by_role('dialog',name='Reportar Entrega Fallida',exact=True);expect(failure).to_be_visible();assert len(writes)==n+2
  expect(failure.get_by_role('button',name='Confirmar Reporte',exact=True)).to_be_disabled();failure.get_by_label('Causa del fallo *').select_option('CLIENTE_NO_ESTA')
  expect(failure.get_by_role('button',name='Confirmar Reporte',exact=True)).to_be_enabled();assert len(writes)==n+2
  failure.evaluate("el=>Promise.all(el.getAnimations({subtree:false}).map(a=>a.finished))")
  for width in (320,390):
   page.set_viewport_size(dict(width=width,height=844));page.wait_for_function("document.querySelector('aside').getBoundingClientRect().right<=1")
   for control in (failure.get_by_label('Causa del fallo *'),failure.get_by_label('Notas adicionales (Opcional)'),failure.get_by_role('button',name='Cancelar',exact=True),failure.get_by_role('button',name='Confirmar Reporte',exact=True)):
    control.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})");assert control.evaluate("el=>{const r=el.getBoundingClientRect(),h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.left>=0&&r.right<=innerWidth+1&&(h===el||el.contains(h));}")
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1');page.screenshot(path=str(a.artifacts_dir/f'failure-{width}.png'),animations='disabled')
  failure.get_by_label('Causa del fallo *').select_option('CLIENTE_NO_ESTA');failure.get_by_label('Notas adicionales (Opcional)').fill('private-notes-320');state['mode']='pending';failure.get_by_role('button',name='Confirmar Reporte',exact=True).evaluate('el=>{el.click();el.click()}')
  page.wait_for_function('async()=>await window.__otpPendingWriteCount()>0');expect(failure.get_by_role('button',name='Cancelar',exact=True)).to_be_disabled();assert len(writes)==n+3 and 'private-notes-320' not in stored()
  page.keyboard.press('Escape');expect(failure).to_be_visible();state['status']='FALLIDA';held.pop().fulfill(status=200,json=dict(id=DELIVERY,order_id=ORDER,status='FALLIDA'));expect(page.get_by_text('Orden: FALLIDO',exact=True)).to_be_visible();assert stored() is None;passed('centered failure dialog fits mobile, binds cause and original delivery, blocks duplicate/cancel while busy and never persists notes')
  before=reads.count('/orders/'+ORDER);state['role']='CLIENTE';page.goto(base+'/rider/my-orders/'+ORDER,wait_until='domcontentloaded');page.wait_for_function("!location.pathname.startsWith('/rider/my-orders')");assert reads.count('/orders/'+ORDER)==before;passed('a verified non-rider cannot mount private rider actions')
  assert not errors,errors
  (a.artifacts_dir/'results.json').write_text(json.dumps(dict(synthetic_api=True,actual_production_page=True,real_api=False,checks=checks,reads=reads,simulated_writes=writes,page_errors=errors,mobile_widths=[320,390],otp_values_recorded=False,canonical_delivery_id=DELIVERY,canonical_order_id=ORDER),indent=2)+'\n');ctx.close();browser.close()
if __name__=='__main__':main()
