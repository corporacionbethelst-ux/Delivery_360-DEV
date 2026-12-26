"""New-only marked QA order; never exports a database OTP or completes a delivery."""

SCRIPT = r"""
import asyncio,json,os,re,sys
from uuid import UUID
from sqlalchemy import select,text,delete
from app.models import all_models
from app.core.database import AsyncSessionLocal,engine
from app.models.order import Order,OrderStatus
from app.models.delivery import Delivery,DeliveryStatus,ProofType
from app.models.rider import Rider
from app.models.user import User
from app.models.audit_log import AuditLog
from app.core.delivery_rules import validate_delivery_otp
from urllib.parse import urlsplit
p=json.load(sys.stdin)
async def main():
 t=urlsplit(os.environ['DATABASE_URL'])
 assert os.environ.get('APP_ENV')==os.environ.get('ENVIRONMENT')=='testing'
 assert t.hostname=='test-db' and t.path=='/test_delivery360_manual'
 assert re.fullmatch('[a-f0-9]{16}',p['instance']) and os.environ.get('LOCAL_TEST_ID')==p['instance']
 run=p['run'];assert re.fullmatch('[a-f0-9]{32}',run)
 oid=UUID(p['order_id']);did=UUID(p['delivery_id']);label='MAIL297-'+run
 async with AsyncSessionLocal() as db:
  assert await db.scalar(text('SELECT id FROM local_test_instance'))==p['instance']
  if p['action']=='create':
   assert await db.get(Order,oid) is None and await db.get(Delivery,did) is None
   rider=await db.scalar(select(Rider).join(User,Rider.user_id==User.id).where(User.email=='repartidor.local-test@example.com'))
   assert rider is not None
   order=Order(id=oid,external_id=label,customer_name='Correo de prueba',customer_phone='+584120000000',customer_email='otp.'+run+'@example.com',pickup_address='Origen de laboratorio',delivery_address='Destino de laboratorio',status=OrderStatus.EN_RUTA,assigned_rider_id=rider.id,currency_code='USD',subtotal=10,delivery_fee=2,total=12)
   delivery=Delivery(id=did,order_id=oid,rider_id=rider.id,status=DeliveryStatus.EN_ROUTE,proof_type=ProofType.OTP,proof_otp=None)
   db.add(order);await db.flush();db.add(delivery);await db.commit();return {'created':True}
  order=await db.get(Order,oid);delivery=await db.get(Delivery,did)
  if p['action']=='cleanup' and order is None and delivery is None:return {'fixture_removed':True}
  assert order is not None and delivery is not None and order.external_id==label and delivery.order_id==oid
  assert order.status==OrderStatus.EN_RUTA and delivery.status==DeliveryStatus.EN_ROUTE
  if p['action']=='validate':
   # Input comes only from the authorized private test mailbox, never SELECT proof_otp.
   assert re.fullmatch('[0-9]{6}',p['code'])
   validate_delivery_otp(delivery,p['code']);return {'mail_code_validated':True,'delivery_completed':False}
  assert p['action']=='cleanup'
  await db.execute(delete(AuditLog).where(AuditLog.resource_id==str(oid),AuditLog.resource_type.in_(['DELIVERY_OTP_EMAIL','DELIVERY_OTP_EMAIL_RESULT'])))
  await db.delete(delivery);await db.flush();await db.delete(order);await db.commit();return {'fixture_removed':True}
async def wrapper():
 try:return await main()
 finally:await engine.dispose()
print('MAIL297:'+json.dumps(asyncio.run(wrapper())))
"""
