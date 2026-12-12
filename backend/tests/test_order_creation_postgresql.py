"""Real migration, HTTP receipt recovery, concurrent consumers and rollback."""

import asyncio
import importlib.util
from pathlib import Path
from uuid import UUID, uuid4
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from sqlalchemy import select, func, update, delete
from sqlalchemy.exc import IntegrityError
from app.api.v1.orders import OrderCreate, _insert_order
from app.core.security import create_access_token
from app.models.order import Order, OrderStatus
from app.models.order_creation import OrderCreation
from app.models.rider_document import RiderDocument
from app.models.user import User, UserRole
from app.services import order_creation, order_pricing
from tests.test_delivery_financial_postgresql import payment_db  # noqa: F401
from tests.test_order_creation import payload
from tests.request_pause import OperationPause


def migration():
    spec = importlib.util.spec_from_file_location(
        "order_creation_migration",
        Path(__file__).parents[1] / "alembic/versions/20261130_order_creation.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
async def pg_creation(payment_db):
    client, sessions, ids = payment_db
    async with sessions() as db:
        original = await db.get(Order, ids["order"])
        before = (
            original.id,
            original.status,
            original.total_exact,
            original.pricing_revision,
            original.sla_deadline,
        )
        connection = await db.connection()

        def apply(sync):
            with Operations.context(MigrationContext.configure(sync)):
                migration().upgrade()

        await connection.run_sync(
            lambda c: RiderDocument.__table__.create(c, checkfirst=True)
        )
        await connection.run_sync(apply)
        other = User(
            email="other-order-receipt@example.test",
            hashed_password="unused",
            first_name="Other",
            last_name="Actor",
            role=UserRole.OPERADOR,
            is_active=True,
        )
        db.add(other)
        await db.commit()
        ids["other"] = other.id
        await db.refresh(original)
        assert before == (
            original.id,
            original.status,
            original.total_exact,
            original.pricing_revision,
            original.sla_deadline,
        )
    return client, sessions, ids


async def create(sessions, actor, key, fail=False, pause=None, **changes):
    async with sessions() as db:
        async with db.begin():
            user = await db.get(User, actor)
            version = user.token_version
            body = OrderCreate(**payload(**changes))
            price = order_pricing.calculate(
                body.items, body.subtotal, body.delivery_fee, body.total
            )

            async def insert():
                order = await _insert_order(body, db, user)
                if pause:
                    await pause.pause()
                return order

            result = await order_creation.create_receipted_order(
                db,
                actor,
                version,
                key,
                order_creation.creation_digest(body.model_dump(mode="json"), price),
                insert,
            )
            if fail:
                raise RuntimeError("synthetic outer failure")
        return result


async def test_four_concurrent_consumers_commit_one_order_and_one_receipt(pg_creation):
    _, sessions, ids = pg_creation
    key = uuid4()
    ready = asyncio.Barrier(4)

    async def contender():
        await ready.wait()
        return await create(sessions, ids["staff"], key)

    async with asyncio.timeout(30):
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(contender()) for _ in range(4)]
    results = [task.result() for task in tasks]
    assert all(x == results[0] for x in results)
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Order)) == 2
        assert await db.scalar(select(func.count()).select_from(OrderCreation)) == 1


async def test_racing_different_inputs_have_one_winner_and_conflict(pg_creation):
    _, sessions, ids = pg_creation
    key = uuid4()
    ready = asyncio.Barrier(2)

    async def contender(name):
        await ready.wait()
        try:
            return await create(sessions, ids["staff"], key, customer_name=name)
        except HTTPException as error:
            return error

    async with asyncio.timeout(30):
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(contender(name)) for name in ("A", "B")]
    results = [task.result() for task in tasks]
    errors = [r for r in results if isinstance(r, Exception)]
    assert (
        len(errors) == 1
        and isinstance(errors[0], HTTPException)
        and errors[0].status_code == 409
    )
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(OrderCreation)) == 1
        assert await db.scalar(select(func.count()).select_from(Order)) == 2


async def test_same_key_is_actor_scoped_and_different_keys_create_independently(
    pg_creation,
):
    _, sessions, ids = pg_creation
    key = uuid4()
    ready = asyncio.Barrier(3)

    async def contender(actor, request_key):
        await ready.wait()
        return await create(sessions, actor, request_key)

    async with asyncio.timeout(30):
        async with asyncio.TaskGroup() as group:
            tasks = [
                group.create_task(contender(actor, request_key))
                for actor, request_key in (
                    (ids["staff"], key),
                    (ids["other"], key),
                    (ids["staff"], uuid4()),
                )
            ]
    results = [task.result() for task in tasks]
    assert len({r["order_id"] for r in results}) == 3


async def test_outer_rollback_leaves_no_receipt_and_original_key_can_retry(pg_creation):
    _, sessions, ids = pg_creation
    key = uuid4()
    with pytest.raises(RuntimeError):
        await create(sessions, ids["staff"], key, fail=True)
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(OrderCreation)) == 0
        assert await db.scalar(select(func.count()).select_from(Order)) == 1
    assert await create(sessions, ids["staff"], key) == await create(
        sessions, ids["staff"], key
    )


@pytest.mark.parametrize(
    "change,status",
    [
        ({"role": UserRole.AUDITOR}, 403),
        ({"is_active": False}, 401),
        ({"token_version": 1}, 401),
    ],
)
async def test_permission_revocation_before_commit_rolls_back_created_order(
    pg_creation, change, status
):
    _, sessions, ids = pg_creation
    checkpoint = OperationPause()

    async def rejected_creation():
        with pytest.raises(HTTPException) as denied:
            await create(sessions, ids["staff"], uuid4(), pause=checkpoint)
        return denied

    async with checkpoint.run(rejected_creation()) as task:
        async with sessions() as db:
            await db.execute(
                update(User).where(User.id == ids["staff"]).values(**change)
            )
            await db.commit()
    denied = task.result()
    assert denied.value.status_code == status
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(OrderCreation)) == 0
        assert await db.scalar(select(func.count()).select_from(Order)) == 1


async def test_replay_and_get_preserve_original_price_after_edit_and_cancellation(
    pg_creation,
):
    client, sessions, ids = pg_creation
    key = uuid4()
    first = await create(sessions, ids["staff"], key)
    async with sessions() as db:
        order = await db.get(Order, UUID(first["order_id"]))
        order_pricing.apply(
            order, order_pricing.calculate([], subtotal="8.00"), expected_revision=1
        )
        order.status = OrderStatus.CANCELADO
        await db.commit()
    assert await create(sessions, ids["staff"], key) == first
    r = client.get(
        "/api/v1/orders/creation-requests/" + str(key),
        headers={"Authorization": "Bearer " + create_access_token(ids["staff"])},
    )
    assert (
        r.status_code == 200
        and r.json() == first
        and r.headers["cache-control"] == "private, no-store"
    )
    async with sessions() as db:
        order = await db.get(Order, UUID(first["order_id"]))
        assert (
            order.total_exact == 8
            and order.pricing_revision == 2
            and order.status == OrderStatus.CANCELADO
        )


async def test_http_creation_recovery_and_legacy_compatibility(pg_creation):
    client, sessions, ids = pg_creation
    key = uuid4()
    headers = {"Authorization": "Bearer " + create_access_token(ids["staff"])}
    path = "/api/v1/orders/creation-requests/" + str(key)
    response = client.post(path, headers=headers, json=payload())
    assert response.status_code == 201, response.text
    assert client.get(path, headers=headers).json() == response.json()
    assert client.post(path, headers=headers, json=payload()).json() == response.json()
    assert (
        client.post(path, headers=headers, json=payload(sla_minutes=90)).status_code
        == 409
    )
    other = {"Authorization": "Bearer " + create_access_token(ids["other"])}
    assert client.get(path, headers=other).status_code == 404
    legacy = client.post("/api/v1/orders", headers=headers, json=payload())
    assert (
        legacy.status_code == 201 and legacy.json()["id"] != response.json()["order_id"]
    )
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Order)) == 3


async def test_receipt_foreign_keys_prevent_silent_loss_of_order_or_actor(pg_creation):
    _, sessions, ids = pg_creation
    result = await create(sessions, ids["staff"], uuid4())
    async with sessions() as db:
        with pytest.raises(IntegrityError):
            await db.execute(delete(Order).where(Order.id == UUID(result["order_id"])))
        await db.rollback()
        with pytest.raises(IntegrityError):
            await db.execute(delete(User).where(User.id == ids["staff"]))
        await db.rollback()
        assert await db.scalar(select(func.count()).select_from(OrderCreation)) == 1


def test_destructive_downgrade_is_explicitly_refused():
    with pytest.raises(RuntimeError, match="Conservar comprobantes"):
        migration().downgrade()


async def test_failed_initial_assignment_does_not_consume_key_or_leave_order(
    pg_creation,
):
    client, sessions, ids = pg_creation
    key = uuid4()
    headers = {"Authorization": "Bearer " + create_access_token(ids["staff"])}
    path = "/api/v1/orders/creation-requests/" + str(key)
    response = client.post(
        path, headers=headers, json=payload(rider_id=str(ids["rider"]))
    )
    assert response.status_code == 400, response.text
    assert response.json() == {
        "detail": "Repartidor no disponible o documentación pendiente"
    }
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Order)) == 1
        assert await db.scalar(select(func.count()).select_from(OrderCreation)) == 0
    assert client.post(path, headers=headers, json=payload()).status_code == 201
