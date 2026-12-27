"""The real, clean Celery process must import its registry without ASGI startup."""

import os
from pathlib import Path
import subprocess
import sys
import importlib.util
import io
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import MetaData, select, text
from app.core.database import Base
from app.models.notification import Alert
from app.models.audit_log import AuditLog, AuditAction
from app.models.delivery import Delivery, ProofType
from tests.test_delivery_financial_postgresql import payment_db
from tests.test_order_pricing_exact import install


def test_business_capacity_consumer_has_real_canonical_sla_registry():
    code = """
from scripts.business_capacity_worker import celery_app, TASK, QUEUE
celery_app.loader.import_default_modules()
from sqlalchemy.orm import configure_mappers
configure_mappers()
assert TASK in celery_app.tasks
assert celery_app.conf.task_always_eager is False
assert QUEUE == 'capacity302-'+'a'*16+'-00000000-0000-4000-8000-000000000001'
print('BUSINESS_WORKER_READY')
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).parents[1],
        env={
            **os.environ,
            "ENVIRONMENT": "testing",
            "APP_ENV": "testing",
            "LOCAL_TEST_ID": "a" * 16,
            "CAPACITY_RUN_ID": "00000000-0000-4000-8000-000000000001",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert (
        result.returncode == 0
    ), "Clean canonical business worker registry could not initialize"
    assert result.stdout.strip() == "BUSINESS_WORKER_READY"


def test_business_capacity_consumer_refuses_production_process():
    result = subprocess.run(
        [sys.executable, "-c", "import scripts.business_capacity_worker"],
        cwd=Path(__file__).parents[1],
        env={
            **os.environ,
            "ENVIRONMENT": "production",
            "APP_ENV": "production",
            "LOCAL_TEST_ID": "a" * 16,
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0


def test_canonical_celery_redis_transport_accepts_installed_client():
    from kombu.transport.redis import Channel
    from redis import Redis

    channel = object.__new__(Channel)
    client = channel._get_client()
    assert issubclass(client, Redis)


def test_business_order_payload_matches_public_schema_and_scoped_receipt_key():
    from app.api.v1.orders import OrderCreate

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "business_fixture_payload", root / "scripts/business_worker_fixture.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    run_id = str(uuid4())
    body = module.order_payload(run_id, 0)
    validated = OrderCreate.model_validate(body)
    assert validated.delivery_contact == "Laboratory recipient"
    assert validated.currency == "USD"
    assert "external_id" not in body
    assert len({module.order_request_key(run_id, i) for i in range(15)}) == 15
    assert module.order_request_key(str(uuid4()), 0) != module.order_request_key(
        run_id, 0
    )


@pytest.mark.asyncio
async def test_business_fixture_real_order_otp_scope_and_cleanup_preserve_original_rows(
    payment_db, monkeypatch
):
    client, sessions, _ = payment_db
    engine = sessions.kw["bind"]
    await install(engine)
    ddl = MetaData()
    for table in Base.metadata.tables.values():
        table.to_metadata(ddl)
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda sync: ddl.create_all(
                sync,
                tables=[
                    ddl.tables[name]
                    for name in (
                        "alerts",
                        "audit_logs",
                        "audit_actions",
                        "order_creation_receipts",
                    )
                ],
            )
        )
        await connection.execute(
            text("CREATE TABLE local_test_instance(id TEXT PRIMARY KEY)")
        )
        await connection.execute(
            text("INSERT INTO local_test_instance VALUES ('aaaaaaaaaaaaaaaa')")
        )
    root = Path(__file__).resolve().parents[2]

    def load(name):
        spec = importlib.util.spec_from_file_location(
            name, root / "scripts" / (name + ".py")
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        namespace = {}
        exec(module.SCRIPT.split("# Private framed protocol")[0], namespace)
        namespace["AsyncSessionLocal"] = sessions
        namespace["engine"] = SimpleNamespace(dispose=AsyncMock())
        if name == "business_worker_fixture":
            namespace["order_payload"] = module.order_payload
            namespace["order_request_key"] = module.order_request_key
        return namespace

    rider = load("rider_capacity_fixture")
    worker = load("business_worker_fixture")
    monkeypatch.setattr(worker["settings"], "ENVIRONMENT", "testing")
    monkeypatch.setattr(worker["settings"], "NOTIFICATIONS_ENABLED", False)
    monkeypatch.setattr(worker["settings"], "EMAILS_ENABLED", False)
    context = dict(instance="a" * 16, run_id=str(uuid4()))

    async def execute(namespace, action, **extra):
        monkeypatch.setattr(
            sys,
            "stdin",
            io.StringIO(json.dumps(dict(**context, action=action, **extra))),
        )
        return await namespace["main"]()

    async def snapshot():
        async with sessions() as db:
            return {
                table: list(
                    await db.scalars(
                        text(f"SELECT row_to_json(t)::text FROM {table} t ORDER BY id")
                    )
                )
                for table in [
                    "users",
                    "riders",
                    "orders",
                    "deliveries",
                    "alerts",
                    "audit_logs",
                    "notification_logs",
                    "financials",
                ]
            }

    original = await snapshot()
    baseline = await execute(worker, "baseline", slot=0)
    seeded = await execute(rider, "seed")
    actor = await execute(worker, "seed", slot=0)
    headers = {"Authorization": "Bearer " + actor["access_token"]}
    body = worker["order_payload"](context["run_id"], 0)
    request_key = worker["order_request_key"](context["run_id"], 0)
    created = client.post(
        "/api/v1/orders/creation-requests/" + request_key, headers=headers, json=body
    )
    assert created.status_code == 201
    assert created.json()["request_key"] == request_key
    oid = created.json()["order_id"]
    # Assign only after the existing document fixture would establish eligibility.
    # The API assignment itself is independently exercised in the measured CI run.
    from app.models.order import Order, OrderStatus
    from app.models.delivery import DeliveryStatus
    from uuid import UUID

    async with sessions() as db:
        order = await db.get(Order, UUID(oid))
        order.assigned_rider_id = UUID(seeded["sessions"][0]["rider_id"])
        order.status = OrderStatus.EN_RUTA
        delivery = Delivery(
            order_id=order.id,
            rider_id=order.assigned_rider_id,
            status=DeliveryStatus.EN_ROUTE,
        )
        db.add(delivery)
        await db.commit()
        did = delivery.id
    private = await execute(worker, "prepare", slot=0)
    assert len(private["otp_code"]) == 6
    async with sessions() as db:
        delivery = await db.get(Delivery, did)
        assert (
            delivery.proof_type == ProofType.OTP
            and delivery.proof_otp == private["otp_code"]
        )
        assert delivery.sla_expected_minutes == 1
        db.add(
            Alert(
                alert_type="SLA_BREACH",
                order_id=delivery.order_id,
                delivery_id=did,
                rider_id=delivery.rider_id,
                title="Synthetic workload",
            )
        )
        await db.commit()
    # A foreign marker cannot disclose a code or mutate a fixture.
    old = context["instance"]
    context["instance"] = "b" * 16
    with pytest.raises(ValueError):
        await execute(worker, "prepare", slot=0)
    context["instance"] = old
    completed = client.patch(
        "/api/v1/deliveries/" + str(did) + "/status",
        headers={"Authorization": "Bearer " + seeded["sessions"][0]["access_token"]},
        json={"status": "COMPLETADA", "otp_code": private["otp_code"]},
    )
    assert completed.status_code == 200
    from app.models.financial import Financial
    from decimal import Decimal

    async with sessions() as db:
        earned = await db.scalar(
            select(Financial).where(Financial.source_id == str(did))
        )
        assert earned is not None and earned.amount == Decimal("2.50")
    assert await execute(worker, "verify", slot=0) == baseline
    # Install the actual historical guard: a completed bonus cannot be deleted.
    from tests.test_bonus_currency_postgresql import migrate
    from sqlalchemy.exc import DBAPIError

    await migrate(engine, "install_guards")
    with pytest.raises(DBAPIError):
        async with sessions() as db:
            await db.execute(text("DELETE FROM deliveries WHERE id=:id"), {"id": did})
            await db.commit()
    async with sessions() as db:
        assert await db.get(Delivery, did) is not None
    assert await execute(worker, "verify", slot=0) == baseline
    # An unrelated write must remain visible in the recovery preflight.
    async with sessions() as db:
        await db.execute(
            text(
                "UPDATE orders SET customer_name='Foreign change' WHERE id<>:own AND external_id IS NULL"
            ),
            {"own": UUID(oid)},
        )
        await db.commit()
    assert await execute(worker, "verify", slot=0) != baseline
    assert await snapshot() != original
