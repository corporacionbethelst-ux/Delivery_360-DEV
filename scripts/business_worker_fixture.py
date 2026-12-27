"""Private, namespaced controls for the agreed business/worker laboratory."""

import inspect


def order_request_key(run_id, slot):
    from uuid import UUID, uuid5

    namespace = UUID(run_id)
    if str(namespace) != run_id or type(slot) is not int or not 0 <= slot < 15:
        raise ValueError("Bounded canonical order identity required")
    return str(uuid5(namespace, "business-order:" + str(slot)))


def order_payload(run_id, slot):
    order_request_key(run_id, slot)
    return dict(
        customer_name="Capacity302 " + run_id,
        customer_phone="0000000000",
        pickup_address="Laboratory origin",
        delivery_address="Laboratory destination",
        delivery_contact="Laboratory recipient",
        items=[dict(product_name="Fixture", quantity=1, unit_price="1.00")],
        subtotal="1.00",
        delivery_fee="1.00",
        total="2.00",
    )


def validate_context(data, environment):
    import re
    from uuid import UUID

    if type(data) is not dict or set(data) != {"action", "instance", "run_id", "slot"}:
        raise ValueError("Invalid worker fixture context")
    if environment != "testing" or data["action"] not in {
        "seed",
        "prepare",
        "dispatch",
        "result",
        "cleanup",
        "worker",
    }:
        raise ValueError("Testing worker fixture required")
    if type(data["instance"]) is not str or not re.fullmatch(
        r"[a-f0-9]{16}", data["instance"]
    ):
        raise ValueError("Invalid laboratory marker")
    namespace = UUID(data["run_id"])
    if str(namespace) != data["run_id"] or type(data["slot"]) is not int:
        raise ValueError("Canonical fixture identity required")
    if not 0 <= data["slot"] < 30:
        raise ValueError("Bounded worker slot required")
    return namespace


SCRIPT = inspect.getsource(validate_context) + r"""
import asyncio, json, os, secrets, sys, time
from datetime import datetime, timedelta
from uuid import UUID, uuid5
from sqlalchemy import select, delete, text
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.core.security import create_access_token, hash_password
from app.models import User, UserRole, Rider, Order, Delivery, Alert, AuditLog, AuditAction, NotificationLog
from app.models.vehicle import Vehicle
from app.models.financial import Financial, TransactionType
from app.models.order_creation import OrderCreation
from app.workers.celery_app import celery_app
from redis import Redis

TASK = "app.workers.alert_worker.generate_operational_alert"

async def main(data=None):
    if data is None:
        data=json.load(sys.stdin)
    namespace=validate_context(data,settings.ENVIRONMENT)
    instance=data["instance"]
    queue="capacity302-"+instance+"-"+str(namespace)
    staff=uuid5(namespace,"business-staff")
    email=str(staff)+"@capacity302.invalid"
    keys=[uuid5(namespace,"business-order:"+str(i)) for i in range(15)]
    riders=[uuid5(namespace,"rider:"+str(i)) for i in range(50)]
    users=[uuid5(namespace,"user:"+str(i)) for i in range(50)]
    task_ids=[str(uuid5(namespace,"sla:"+str(i))) for i in range(30)]
    slot=data["slot"]
    async with AsyncSessionLocal() as db:
        if await db.scalar(text("SELECT id FROM local_test_instance")) != instance:
            raise ValueError("Laboratory marker mismatch")
        if settings.NOTIFICATIONS_ENABLED or settings.EMAILS_ENABLED:
            raise ValueError("External channels must be disabled")
        if data["action"] == "seed":
            if await db.scalar(select(User.id).where(User.id==staff)) or await db.scalar(select(OrderCreation.order_id).where(OrderCreation.actor_id==staff,OrderCreation.request_key.in_(keys)).limit(1)):
                raise ValueError("Business fixture collision")
            found=list((await db.scalars(select(Rider.id).where(Rider.id.in_(riders),Rider.user_id.in_(users)))).all())
            if set(found)!=set(riders):
                raise ValueError("Fifty owned riders required")
            db.add(User(id=staff,email=email,hashed_password=hash_password(secrets.token_urlsafe(32)),first_name="Business",last_name="Laboratory",role=UserRole.SUPERADMIN,is_active=True,token_version=0))
            await db.commit()
            result={"access_token":create_access_token(staff,token_version=0),"staff_id":str(staff)}
        elif data["action"] in {"prepare","dispatch","result"}:
            actor=await db.scalar(select(User).where(User.id==staff,User.email==email,User.role==UserRole.SUPERADMIN))
            if actor is None: raise ValueError("Business owner required")
            cycle=slot//2
            order=await db.scalar(select(Order).join(OrderCreation,OrderCreation.order_id==Order.id).where(OrderCreation.actor_id==staff,OrderCreation.request_key==keys[cycle],Order.assigned_rider_id==riders[cycle]))
            if order is None: raise ValueError("Owned business order required")
            delivery=await db.scalar(select(Delivery).where(Delivery.order_id==order.id,Delivery.rider_id==riders[cycle]))
            if delivery is None: raise ValueError("Owned delivery required")
            if data["action"]=="prepare":
                # A disclosed synthetic overdue clock exercises real SLA persistence.
                # Lifecycle transitions and all monetary writes still use public APIs.
                delivery.started_at=datetime.utcnow()-timedelta(minutes=2)
                delivery.sla_expected_minutes=1
                from app.models.delivery import ProofType
                delivery.proof_type=ProofType.OTP
                delivery.proof_otp=str(secrets.randbelow(1000000)).zfill(6)
                await db.commit()
                result={"otp_code":delivery.proof_otp}
            elif data["action"]=="dispatch":
                with Redis.from_url(settings.CELERY_RESULT_BACKEND,socket_timeout=5) as redis:
                    if redis.exists("capacity302:"+instance+":"+task_ids[slot]) or celery_app.AsyncResult(task_ids[slot]).state!="PENDING":
                        raise ValueError("Task identity collision")
                celery_app.send_task(TASK,args=["SLA_BREACH","high",{"delivery_id":str(delivery.id)}],task_id=task_ids[slot],queue=queue)
                result={"dispatched":True}
            else:
                task=celery_app.AsyncResult(task_ids[slot])
                value=task.get(timeout=10,propagate=False)
                # postrun follows result storage; allow this bounded local race.
                timing=None
                with Redis.from_url(settings.CELERY_RESULT_BACKEND,socket_timeout=5) as redis:
                    for _ in range(100):
                        raw=redis.get("capacity302:"+instance+":"+task_ids[slot])
                        timing=json.loads(raw) if raw else None
                        if timing and timing.get("state")=="SUCCESS": break
                        time.sleep(.02)
                if task.state!="SUCCESS" or type(value) is not dict or value.get("success") is not True or type(timing) is not dict or timing.get("state")!="SUCCESS":
                    raise ValueError("Real worker completion required")
                alerts=await db.scalar(select(text("count(*)")).select_from(Alert).where(Alert.delivery_id==delivery.id,Alert.alert_type=="SLA_BREACH"))
                result={"timing":timing,"alerts_created":value.get("alerts_created"),"persisted_breach_alerts":alerts,"warning_inbox_created":value.get("warning_inbox_created")}
        elif data["action"]=="worker":
            stats=celery_app.control.inspect(timeout=2).stats()
            if type(stats) is not dict or len(stats)!=1: raise ValueError("One isolated worker required")
            row=next(iter(stats.values()))
            result={"pid":row["pid"],"pool":row["pool"]["implementation"],"max_concurrency":row["pool"]["max-concurrency"],"eager":celery_app.conf.task_always_eager}
        else:
            actor=await db.scalar(select(User).where(User.id==staff,User.email==email))
            # Fail closed on an identity collision; never remove another actor.
            foreign=await db.scalar(select(User.id).where(User.id==staff,User.email!=email))
            if foreign is not None: raise ValueError("Business fixture collision")
            receipts=list((await db.scalars(select(OrderCreation).where(OrderCreation.actor_id==staff))).all())
            if any(row.request_key not in keys for row in receipts):
                raise ValueError("Business receipt ownership changed")
            orders=list((await db.scalars(select(Order).where(Order.id.in_([row.order_id for row in receipts])))).all())
            if any(o.customer_name!="Capacity302 "+str(namespace) or (o.assigned_rider_id is not None and o.assigned_rider_id not in riders[:15]) for o in orders):
                raise ValueError("Business order ownership changed")
            order_ids=[o.id for o in orders]
            delivery_ids=list((await db.scalars(select(Delivery.id).where(Delivery.order_id.in_(order_ids),Delivery.rider_id.in_(riders[:15])))).all())
            ledger=list((await db.scalars(select(Financial).where(Financial.rider_id.in_(riders)))).all())
            if any(row.rider_id not in riders[:15] or row.reference_id not in {str(oid) for oid in order_ids} or row.source_type!="delivery" or row.source_id not in {str(did) for did in delivery_ids} or row.transaction_type!=TransactionType.PAGO_ENTREGA or row.idempotency_key!="pago_entrega_"+row.reference_id for row in ledger):
                raise ValueError("Business ledger ownership changed")
            await db.execute(delete(Financial).where(Financial.id.in_([row.id for row in ledger])))
            await db.execute(delete(Alert).where(Alert.order_id.in_(order_ids),Alert.delivery_id.in_(delivery_ids),Alert.rider_id.in_(riders[:15])))
            await db.execute(delete(NotificationLog).where(NotificationLog.delivery_id.in_(delivery_ids),NotificationLog.user_id.in_(users[:15])))
            owned_audits=select(AuditLog.id).where(AuditLog.user_id.in_([staff]+users))
            await db.execute(delete(AuditAction).where(AuditAction.audit_log_id.in_(owned_audits)))
            await db.execute(delete(AuditLog).where(AuditLog.user_id.in_([staff]+users)))
            await db.execute(delete(OrderCreation).where(OrderCreation.actor_id==staff,OrderCreation.order_id.in_(order_ids)))
            await db.execute(delete(Order).where(Order.id.in_(order_ids),Order.customer_name=="Capacity302 "+str(namespace)))
            if actor is not None:
                await db.execute(delete(User).where(User.id==staff,User.email==email))
            await db.commit()
            remaining=(await db.scalar(select(text("count(*)")).select_from(Order).where(Order.id.in_(order_ids))))+(await db.scalar(select(text("count(*)")).select_from(User).where(User.id==staff)))
            with Redis.from_url(settings.CELERY_RESULT_BACKEND,socket_timeout=5) as redis:
                for tid in task_ids:
                    celery_app.AsyncResult(tid).forget()
                    redis.delete("capacity302:"+instance+":"+tid)
                redis.delete(queue)
            result={"remaining_business_rows":remaining}
    await engine.dispose()
    return result

# Private framed protocol: no exception text, SQL, task arguments, OTP or tokens.
from contextlib import redirect_stdout
_output=sys.stdout
try:
    with redirect_stdout(sys.stderr):
        _result=asyncio.run(main())
except Exception:
    _result={"fixture_error":"business_fixture_failed"}
print("BUSINESS302:"+json.dumps(_result),file=_output)
"""

SERVER_SCRIPT = SCRIPT.split("# Private framed protocol")[0] + r"""
from contextlib import redirect_stdout

async def serve():
    output=sys.stdout
    while True:
        line=sys.stdin.readline(16385)
        if not line:
            break
        if len(line)>16384 or not line.endswith("\n"):
            raise ValueError("Bounded private command required")
        try:
            with redirect_stdout(sys.stderr):
                result=await main(json.loads(line))
        except Exception:
            result={"fixture_error":"business_fixture_failed"}
        print("BUSINESS302:"+json.dumps(result),file=output,flush=True)
    await engine.dispose()

asyncio.run(serve())
"""
