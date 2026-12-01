"""HTTP protocol and local rollback; concurrency is tested on PostgreSQL."""

from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock, patch
import pytest
from fastapi import FastAPI, HTTPException
from httpx import AsyncClient, ASGITransport
from sqlalchemy import event, func, select
from app.api.v1.orders import router, OrderCreate
from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.models.order import Order, OrderStatus
from app.models.order_creation import OrderCreation
from app.models.delivery import Delivery
from app.models.user import User, UserRole
from app.services import order_creation, order_pricing


def payload(**changes):
    value = dict(
        customer_name="Receipt customer",
        customer_phone="123",
        pickup_address="A",
        delivery_address="B",
        delivery_contact="Contact",
        items=[dict(quantity=3, unit_price="0.10")],
        delivery_fee="0.20",
    )
    value.update(changes)
    return value


@pytest.fixture
async def creation_context(test_engine, db_session):
    def advisory_stub(connection, _):
        connection.create_function("pg_advisory_xact_lock", 1, lambda _: None)
        connection.create_function("ST_AsEWKB", 1, lambda _: None)
        connection.create_function("AsEWKB", 1, lambda _: None)

    event.listen(test_engine.sync_engine, "connect", advisory_stub)
    async with test_engine.begin() as connection:
        await connection.run_sync(lambda c: advisory_stub(c.connection, None))
        for table in (Order.__table__, Delivery.__table__, OrderCreation.__table__):
            await connection.run_sync(table.create)
    db = db_session
    user = User(
        email="receipt@example.test",
        hashed_password="unused",
        first_name="Test",
        last_name="Actor",
        role=UserRole.GERENTE,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    current = [user]
    app = FastAPI()
    app.include_router(router)

    async def database():
        try:
            yield db
        except BaseException:
            await db.rollback()
            raise

    async def actor():
        await db.refresh(current[0])
        u = current[0]
        return SimpleNamespace(
            id=u.id, role=u.role, token_version=u.token_version, is_active=u.is_active
        )

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = actor
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        yield client, db, current


async def post(context, key, **changes):
    return await context[0].post(
        "/orders/creation-requests/" + str(key), json=payload(**changes)
    )


async def test_receipt_replay_get_and_legacy_keep_independent_contracts(
    creation_context,
):
    key = uuid4()
    client, db, current = creation_context
    first = await post(creation_context, key)
    assert first.status_code == 201, first.text
    receipt = first.json()
    assert receipt["actor_id"] == str(current[0].id) and receipt["request_key"] == str(
        key
    )
    assert set(receipt) == {
        "version",
        "actor_id",
        "request_key",
        "order_id",
        "created_at",
        "pricing",
    }
    assert receipt["pricing"] == dict(
        version=1,
        revision=1,
        currency="USD",
        subtotal="0.30",
        delivery_fee="0.20",
        total="0.50",
    )
    repeat = await post(creation_context, key, delivery_fee=0.2)
    read = await client.get("/orders/creation-requests/" + key.hex)
    assert repeat.status_code == 201 and repeat.json() == read.json() == receipt
    assert (
        first.headers["cache-control"]
        == read.headers["cache-control"]
        == "private, no-store"
    )
    legacy = await client.post("/orders", json=payload())
    assert legacy.status_code == 201 and legacy.json()["id"] != receipt["order_id"]
    assert "request_key" not in legacy.json() and "items" in legacy.json()["pricing"]
    assert await db.scalar(select(func.count()).select_from(Order)) == 2
    assert await db.scalar(select(func.count()).select_from(OrderCreation)) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"customer_name": "Changed"},
        {"sla_minutes": 90},
        {"delivery_fee": "0.21"},
        {"pickup_lat": 1},
        {"priority": "ALTA"},
        {"delivery_phone": "456"},
        {"rider_id": str(uuid4())},
    ],
)
async def test_different_input_conflicts_without_second_order(
    creation_context, changes
):
    key = uuid4()
    assert (await post(creation_context, key)).status_code == 201
    response = await post(creation_context, key, **changes)
    assert response.status_code == 409
    assert (
        await creation_context[1].scalar(select(func.count()).select_from(Order)) == 1
    )


async def test_current_edited_cancelled_order_never_rewrites_original_receipt(
    creation_context,
):
    client, db, _ = creation_context
    key = uuid4()
    first = (await post(creation_context, key)).json()
    order = await db.get(Order, __import__("uuid").UUID(first["order_id"]))
    original_deadline = order.sla_deadline
    order.status = OrderStatus.CANCELADO
    order_pricing.apply(
        order, order_pricing.calculate([], subtotal="7.00"), expected_revision=1
    )
    await db.commit()
    assert (await post(creation_context, key)).json() == first
    assert (await client.get("/orders/creation-requests/" + str(key))).json() == first
    await db.refresh(order)
    assert (
        order.status == OrderStatus.CANCELADO
        and order.total_exact == 7
        and order.pricing_revision == 2
        and order.sla_deadline == original_deadline
    )


@pytest.mark.parametrize(
    "role", [UserRole.CLIENTE, UserRole.AUDITOR, UserRole.REPARTIDOR]
)
async def test_nonstaff_cannot_create_or_read_receipt(creation_context, role):
    creation_context[2][0].role = role
    await creation_context[1].commit()
    with patch.object(
        order_creation, "create_receipted_order", new_callable=AsyncMock
    ) as write, patch.object(
        order_creation, "read_receipt", new_callable=AsyncMock
    ) as read:
        assert (await post(creation_context, uuid4())).status_code == 403
        assert (
            await creation_context[0].get("/orders/creation-requests/" + str(uuid4()))
        ).status_code == 403
        write.assert_not_awaited()
        read.assert_not_awaited()


async def test_other_actor_cannot_discover_receipt_and_can_use_same_key(
    creation_context,
):
    client, db, current = creation_context
    key = uuid4()
    first = (await post(creation_context, key)).json()
    other = User(
        email="other@example.test",
        hashed_password="unused",
        first_name="Other",
        last_name="Actor",
        role=UserRole.SUPERADMIN,
        is_active=True,
    )
    db.add(other)
    await db.commit()
    current[0] = other
    hidden = await client.get("/orders/creation-requests/" + str(key))
    missing = await client.get("/orders/creation-requests/" + str(uuid4()))
    assert (
        hidden.status_code == missing.status_code == 404
        and hidden.json() == missing.json()
    )
    second = await post(creation_context, key)
    assert second.status_code == 201 and second.json()["order_id"] != first["order_id"]


async def test_serialization_failure_rolls_back_both_order_and_receipt(
    creation_context,
):
    key = uuid4()
    with patch.object(
        order_creation,
        "receipt_view",
        side_effect=RuntimeError("synthetic serialization failure"),
    ):
        assert (await post(creation_context, key)).status_code == 500
    db = creation_context[1]
    assert await db.scalar(select(func.count()).select_from(Order)) == 0
    assert await db.scalar(select(func.count()).select_from(OrderCreation)) == 0
    assert (await post(creation_context, key)).status_code == 201


@pytest.mark.parametrize("key", ["invalid", "x" * 100])
async def test_invalid_key_is_rejected_before_database_creation(creation_context, key):
    assert (await post(creation_context, key)).status_code == 422
    assert (
        await creation_context[1].scalar(select(func.count()).select_from(Order)) == 0
    )


async def test_lookup_never_creates_receipt_or_commits(creation_context):
    client, db, _ = creation_context
    with patch.object(db, "commit", wraps=db.commit) as commit:
        r = await client.get("/orders/creation-requests/" + str(uuid4()))
        assert (
            r.status_code == 404 and r.headers["cache-control"] == "private, no-store"
        )
        commit.assert_not_awaited()
    assert await db.scalar(select(func.count()).select_from(OrderCreation)) == 0


@pytest.mark.parametrize(
    "snapshot",
    [
        None,
        {},
        {"version": True},
        dict(
            version=1,
            revision=1,
            currency="USD",
            subtotal="0.30",
            delivery_fee="0.20",
            total="0.51",
        ),
    ],
)
def test_damaged_snapshot_does_not_look_like_creation_success(snapshot):
    with pytest.raises(HTTPException) as conflict:
        order_creation.receipt_view(SimpleNamespace(pricing_snapshot=snapshot))
    assert conflict.value.status_code == 409


def test_digest_expands_defaults_and_normalizes_prices_without_personal_snapshot():
    def digest(**changes):
        b = OrderCreate(**payload(**changes))
        p = order_pricing.calculate(b.items, b.subtotal, b.delivery_fee, b.total)
        return order_creation.creation_digest(b.model_dump(mode="json"), p)

    assert digest() == digest(delivery_fee=0.2, priority="NORMAL", sla_minutes=60)
    assert digest() != digest(customer_phone="456")


async def test_replay_never_calls_the_insert_or_initial_assignment_again(
    creation_context,
):
    from app.api.v1 import orders as api

    key = uuid4()
    first = await post(creation_context, key)
    assert first.status_code == 201
    with patch.object(api, "_insert_order", new_callable=AsyncMock) as insert:
        replay = await post(creation_context, key)
        assert replay.status_code == 201 and replay.json() == first.json()
        insert.assert_not_awaited()


@pytest.mark.parametrize(
    "role", [UserRole.GERENTE, UserRole.OPERADOR, UserRole.SUPERADMIN]
)
async def test_all_operational_staff_roles_can_create_and_read_their_receipt(
    creation_context, role
):
    client, db, current = creation_context
    current[0].role = role
    await db.commit()
    key = uuid4()
    response = await post(creation_context, key)
    assert response.status_code == 201
    read = await client.get("/orders/creation-requests/" + str(key))
    assert read.status_code == 200 and read.json() == response.json()


@pytest.mark.parametrize("method", ["GET", "POST"])
async def test_missing_session_cannot_query_or_create_receipts(method):
    from tests.test_order_catalog_access import application

    app, db = application(authenticated=False)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.request(
            method,
            "/orders/creation-requests/" + str(uuid4()),
            json=payload() if method == "POST" else None,
        )
    assert response.status_code == 401
    db.execute.assert_not_awaited()
    db.commit.assert_not_awaited()


async def test_corrupt_stored_receipt_never_creates_a_replacement(creation_context):
    client, db, current = creation_context
    key = uuid4()
    assert (await post(creation_context, key)).status_code == 201
    row = await db.get(OrderCreation, (current[0].id, key))
    row.pricing_snapshot = {}
    await db.commit()
    read = await client.get("/orders/creation-requests/" + str(key))
    assert (
        read.status_code == 409 and read.headers["cache-control"] == "private, no-store"
    )
    assert (await post(creation_context, key)).status_code == 409
    assert await db.scalar(select(func.count()).select_from(Order)) == 1
