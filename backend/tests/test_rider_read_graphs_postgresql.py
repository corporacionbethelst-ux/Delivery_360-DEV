"""Actual HTTP authentication and bounded profile/order reads on PostgreSQL."""

from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select, update, text
from sqlalchemy.orm import joinedload

from tests.test_delivery_financial_postgresql import payment_db  # noqa: F401
from tests.test_rider_read_graphs import Statements, profile_reference, order_reference
from app.api.v1.riders import get_my_rider_profile
from app.core.security import create_access_token
from app.models.user import User, UserRole
from app.models.rider import Rider
from app.models.vehicle import Vehicle
from app.models.order import Order, OrderStatus
from app.core.config import settings
from app.api.v1 import orders as orders_api


@pytest.fixture
async def pg_read_graphs(payment_db):
    client, sessions, original = payment_db
    ids = {**original, "user": original["owner"]}
    async with sessions() as db:
        vehicle = Vehicle(
            type="MOTO",
            status="ACTIVO",
            plate="READ-GRAPH-301",
            model="Read test",
            color="Blue",
            year=2026,
            insurance_expiry=date(2027, 1, 1),
            rider_id=ids["staff"],
            notes="Private administrative metadata " * 4096,
        )
        db.add(vehicle)
        await db.flush()
        ids["vehicle"] = vehicle.id
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["rider"])
            .values(assigned_vehicle_id=vehicle.id, vehicle_ownership_type="EMPRESA")
        )
        await db.commit()
    return client, sessions, ids, sessions.kw["bind"]


def headers(uid):
    return {"Authorization": "Bearer " + create_access_token(uid)}


@pytest.mark.asyncio
@pytest.mark.parametrize("owner", [True, False])
@pytest.mark.parametrize(
    "created,included",
    [
        (datetime(2026, 10, 29, 23, 59), True),
        (datetime(2026, 10, 30, 4), False),
    ],
)
async def test_summary_calendar_and_owner_scope_use_real_postgresql(
    pg_read_graphs, monkeypatch, owner, created, included
):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            value = datetime(2026, 10, 30, 3, 30, tzinfo=timezone.utc)
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)

    monkeypatch.setattr(orders_api, "datetime", Clock)
    monkeypatch.setattr(settings, "CELERY_TIMEZONE", "America/Caracas")
    _, sessions, ids, engine = pg_read_graphs
    async with sessions() as db:
        await db.execute(update(Order).values(created_at=created))
        db.add(
            Order(
                customer_name="Calendar test",
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                status=OrderStatus.EN_RUTA,
                created_at=created,
            )
        )
        await db.commit()
    role = UserRole.REPARTIDOR if owner else UserRole.SUPERADMIN
    uid = ids["owner"] if owner else ids["staff"]
    async with sessions() as db:
        await db.execute(text("SET LOCAL TIME ZONE 'Pacific/Honolulu'"))
        with Statements(engine) as statements:
            result = await orders_api.orders_summary(
                db, SimpleNamespace(id=uid, role=role)
            )
        expected = (1 if owner else 2) if included else 0
        assert result == {
            "today": {"EN_RUTA": expected} if expected else {},
            "total_today": expected,
        }
        assert len(statements) == (2 if owner else 1)
        assert "date(" not in statements[-1]
        assert not db.new and not db.dirty and not db.deleted


@pytest.mark.asyncio
@pytest.mark.parametrize("assigned", [False, True])
async def test_http_profile_preserves_wire_and_has_one_business_read(
    pg_read_graphs, assigned
):
    client, sessions, ids, engine = pg_read_graphs
    if not assigned:
        async with sessions() as db:
            await db.execute(
                update(Rider)
                .where(Rider.id == ids["rider"])
                .values(assigned_vehicle_id=None, vehicle_ownership_type="PROPIO")
            )
            await db.commit()
    expected = await profile_reference(sessions, ids["user"])
    with Statements(engine) as statements:
        response = client.get("/api/v1/riders/me", headers=headers(ids["user"]))
    assert response.status_code == 200, response.text
    assert response.json() == expected
    reads = [q for q in statements if q.startswith("select ")]
    assert len(reads) == 3, reads  # Account, live rider status, complete profile.
    assert all(" from vehicles " not in q for q in reads)
    assert "vehicles_1.notes" not in reads[-1]
    assert "asewkb(" not in reads[-1]
    assert "riders.wallet_balance" not in reads[-1]
    assert all(q.startswith("select ") for q in statements)


@pytest.mark.asyncio
@pytest.mark.parametrize("actor", ["owner", "staff"])
@pytest.mark.parametrize("legacy", [False, True])
async def test_http_orders_keep_owner_finance_and_bounded_reads(
    pg_read_graphs, actor, legacy
):
    client, sessions, ids, engine = pg_read_graphs
    rid = ids["rider"] if actor == "owner" else None
    expected = await order_reference(sessions, rid)
    path = "/api/v1/orders"
    if not legacy:
        path += "/my/page" if actor == "owner" else "/page"
    with Statements(engine) as statements:
        response = client.get(path, headers=headers(ids[actor]))
    assert response.status_code == 200, response.text
    result = response.json()
    assert (result if legacy else result["items"]) == expected
    if not legacy:
        assert result["total"] == len(expected)
        if actor == "owner":
            assert result["owner_rider_id"] == str(ids["rider"])
    reads = [q for q in statements if q.startswith(("select ", "with "))]
    assert len(reads) == (4 if actor == "owner" else 2), reads
    assert all(" from vehicles " not in q for q in reads)
    assert "hashed_password" not in reads[-1] and "reset_token" not in reads[-1]
    assert all(q.startswith(("select ", "with ")) for q in statements)


@pytest.mark.asyncio
async def test_committed_profile_and_vehicle_changes_refresh_existing_entities(
    pg_read_graphs,
):
    _, sessions, ids, engine = pg_read_graphs
    actor = SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR)
    async with sessions() as reader:
        stale = await reader.scalar(
            select(Rider)
            .options(joinedload(Rider.user), joinedload(Rider.assigned_vehicle))
            .where(Rider.id == ids["rider"])
        )
        old = await get_my_rider_profile(reader, actor)
        await reader.commit()
        async with sessions() as writer:
            await writer.execute(
                update(User)
                .where(User.id == ids["user"])
                .values(first_name="Committed", phone="+584129999999")
            )
            await writer.execute(
                update(Vehicle)
                .where(Vehicle.id == ids["vehicle"])
                .values(color="Red", status="MANTENIMIENTO")
            )
            await writer.commit()
        assert stale.user.first_name != "Committed"
        assert stale.assigned_vehicle.color == "Blue"
        expected = await profile_reference(sessions, ids["user"])
        with Statements(engine) as statements:
            result = await get_my_rider_profile(reader, actor)
        assert result == expected and len(statements) == 1
        assert result["profile_revision"] != old["profile_revision"]
        assert (
            result["assigned_vehicle"]["revision"]
            != old["assigned_vehicle"]["revision"]
        )
        assert result["assignment_revision"] == old["assignment_revision"]
        assert not reader.dirty


@pytest.mark.asyncio
async def test_http_overview_owns_complete_counts_and_preserves_query_budget(
    pg_read_graphs, monkeypatch
):
    from tests.test_rider_order_overview import NOW

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)

    monkeypatch.setattr(orders_api, "datetime", Clock)
    monkeypatch.setattr(settings, "CELERY_TIMEZONE", "America/Caracas")
    client, sessions, ids, engine = pg_read_graphs
    async with sessions() as db:
        await db.execute(
            update(Order).values(
                created_at=datetime(2026, 1, 1), status=OrderStatus.EN_RUTA
            )
        )
        db.add_all(
            [
                Order(
                    customer_name="Recent",
                    customer_phone="123",
                    pickup_address="A",
                    delivery_address="B",
                    assigned_rider_id=ids["rider"],
                    created_at=datetime(2026, 10, 29),
                    status=OrderStatus.CANCELADO,
                )
                for _ in range(105)
            ]
        )
        db.add(
            Order(
                customer_name="Other",
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                assigned_rider_id=None,
                created_at=datetime(2025, 1, 1),
                status=OrderStatus.ASIGNADO,
            )
        )
        db.add(
            Order(
                customer_name="Delivered",
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                assigned_rider_id=ids["rider"],
                created_at=datetime(2026, 1, 1),
                delivered_at=datetime(2026, 10, 30, 0),
                status=OrderStatus.ENTREGADO,
            )
        )
        await db.commit()
    with Statements(engine) as statements:
        response = client.get(
            "/api/v1/orders/my/overview", headers=headers(ids["owner"])
        )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["active_count"] == 1 and data["delivered_today_count"] == 1
    assert data["next_order"]["id"] == str(ids["order"])
    assert data["owner_rider_id"] == str(ids["rider"])
    # Authentication and epoch reads precede the two bounded business statements.
    business = [s for s in statements if "rider_order_totals" in s]
    assert len(business) == 1
    assert "date(" not in business[0].lower()
    assert (
        client.get(
            "/api/v1/orders/my/overview", headers=headers(ids["staff"])
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/orders/my/overview?rider_id=" + str(ids["rider"]),
            headers=headers(ids["owner"]),
        ).status_code
        == 422
    )
    assert client.get("/api/v1/orders/my/overview").status_code == 401
