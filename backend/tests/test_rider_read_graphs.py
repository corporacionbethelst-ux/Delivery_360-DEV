"""Read contracts and statement budgets with real rows and assigned vehicles."""

from datetime import datetime, date, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import event, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import joinedload
from starlette.requests import Request

from app.api.v1 import riders as riders_api, orders as orders_api
from app.models.user import User, UserRole
from app.models.rider import Rider, RiderStatus
from app.models.vehicle import Vehicle
from app.models.order import Order, OrderStatus
from app.models.delivery import Delivery, DeliveryStatus, LockedBonusType
from app.core.vehicle_revision import vehicle_revision
from app.services import order_pricing
from app.core.config import settings


@pytest.fixture
async def read_graphs(test_engine):
    async with test_engine.begin() as conn:
        await conn.run_sync(Order.__table__.create)
        await conn.run_sync(Delivery.__table__.create)
        await conn.run_sync(
            lambda c: c.connection.dbapi_connection.create_function(
                "AsEWKB", 1, lambda value: None
            )
        )
    sessions = async_sessionmaker(test_engine, expire_on_commit=False, autoflush=False)
    async with sessions() as db:
        users = [
            User(
                id=uuid4(),
                email=f"graph-{n}@reader.test",
                first_name=f"Reader {n}",
                last_name="Test",
                phone=f"+58412000000{n}",
                hashed_password="unused-reader-fixture",
                reset_token="private-token",
                role=UserRole.REPARTIDOR if n < 2 else UserRole.OPERADOR,
            )
            for n in range(3)
        ]
        db.add_all(users)
        await db.flush()
        vehicle = Vehicle(
            type="MOTO",
            status="ACTIVO",
            plate="GRAPH-301",
            model="Reader",
            color="Blue",
            year=2026,
            insurance_expiry=date(2027, 1, 1),
            rider_id=users[2].id,
            notes="Private fleet note " * 4096,
        )
        db.add(vehicle)
        await db.flush()
        riders = [
            Rider(
                user_id=u.id,
                status=RiderStatus.OCUPADO,
                vehicle_type="MOTO",
                vehicle_plate=f"RIDER-{n}",
                is_online=True,
            )
            for n, u in enumerate(users[:2])
        ]
        riders[0].assigned_vehicle_id = vehicle.id
        riders[0].vehicle_ownership_type = "EMPRESA"
        db.add_all(riders)
        await db.flush()
        rows = []
        for n, owner in enumerate([riders[0].id, riders[1].id, None], 1):
            order = Order(
                id=UUID(int=n),
                customer_name=f"Customer {n}",
                customer_phone="123",
                pickup_address="Origin",
                delivery_address="Destination",
                assigned_rider_id=owner,
                status=OrderStatus.EN_RUTA,
                created_at=datetime(2026, 1, 1),
            )
            order_pricing.apply(
                order,
                order_pricing.calculate(
                    [{"quantity": "3", "unit_price": "0.10"}], None, "0.01", None
                ),
            )
            rows.append(order)
        db.add_all(rows)
        await db.flush()
        delivery = Delivery(
            order_id=rows[0].id,
            rider_id=riders[0].id,
            status=DeliveryStatus.EN_ROUTE,
            locked_bonus_amount=Decimal("1.25"),
            locked_bonus_type=LockedBonusType.SUCCESS,
            bonus_snapshot_date=datetime(2026, 1, 1),
        )
        db.add(delivery)
        await db.commit()
        ids = dict(
            user=users[0].id,
            other_user=users[1].id,
            rider=riders[0].id,
            other_rider=riders[1].id,
            vehicle=vehicle.id,
            order=rows[0].id,
            delivery=delivery.id,
        )
    return test_engine, sessions, ids


async def profile_reference(sessions, uid):
    """Unbounded administrative entities establish the existing wire contract."""
    async with sessions() as db:
        rider = await db.scalar(
            select(Rider)
            .options(
                joinedload(Rider.user),
                joinedload(Rider.assigned_vehicle).joinedload(Vehicle.rider),
            )
            .where(Rider.user_id == uid)
        )
        return riders_api._rider_to_dict(rider)


async def order_reference(sessions, rider_id=None):
    async with sessions() as db:
        stmt = (
            select(Order)
            .options(
                joinedload(Order.assigned_rider).joinedload(Rider.user),
                joinedload(Order.delivery),
            )
            .order_by(Order.created_at.desc().nulls_last(), Order.id.desc())
        )
        if rider_id is not None:
            stmt = stmt.where(Order.assigned_rider_id == rider_id)
        result = await db.scalars(stmt)
        return [orders_api._order_to_dict(row) for row in result]


class Statements:
    def __init__(self, engine):
        self.engine = engine.sync_engine
        self.sql = []

    def capture(self, conn, cursor, statement, parameters, context, executemany):
        self.sql.append(" ".join(statement.lower().split()))

    def __enter__(self):
        event.listen(self.engine, "before_cursor_execute", self.capture)
        return self.sql

    def __exit__(self, *exc):
        event.remove(self.engine, "before_cursor_execute", self.capture)


@pytest.mark.asyncio
@pytest.mark.parametrize("assigned", [False, True])
@pytest.mark.parametrize("vehicle_owner", [False, True])
async def test_profile_keeps_wire_revisions_without_owner_graph(
    read_graphs, assigned, vehicle_owner
):
    engine, sessions, ids = read_graphs
    async with sessions() as db:
        if not assigned:
            await db.execute(
                update(Rider)
                .where(Rider.id == ids["rider"])
                .values(assigned_vehicle_id=None, vehicle_ownership_type="PROPIO")
            )
        if not vehicle_owner:
            await db.execute(update(Vehicle).values(rider_id=None))
        await db.commit()
    expected = await profile_reference(sessions, ids["user"])
    async with sessions() as db:
        actor = SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR)
        with Statements(engine) as statements:
            result = await riders_api.get_my_rider_profile(db, actor)
        assert result == expected
        assert len(statements) == 1, statements
        assert all(q.startswith("select ") for q in statements)
        assert "vehicles_1.notes" not in statements[0]
        assert "vehicles_1.created_at" not in statements[0]
        assert "asewkb(" not in statements[0]
        assert "riders.wallet_balance" not in statements[0]
        assert "riders.documents_metadata" not in statements[0]
        assert not db.new and not db.dirty and not db.deleted
        assert "wallet_balance" not in result and "hashed_password" not in result
        assert bool(result.get("assigned_vehicle")) is assigned


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role", [UserRole.REPARTIDOR, UserRole.GERENTE, UserRole.AUDITOR]
)
@pytest.mark.parametrize("filtered", [False, True])
async def test_orders_keep_scope_prices_snapshots_and_query_budget(
    read_graphs, role, filtered
):
    engine, sessions, ids = read_graphs
    owner = ids["rider"] if role == UserRole.REPARTIDOR or filtered else None
    expected = await order_reference(sessions, owner)
    async with sessions() as db:
        actor = SimpleNamespace(id=ids["user"], role=role)
        with Statements(engine) as statements:
            result = await orders_api.list_orders(
                status=None,
                rider_id=str(ids["rider"]) if filtered else None,
                limit=50,
                offset=0,
                db=db,
                current_user=actor,
            )
        assert result == expected
        expected_count = 1 + (1 + int(filtered) if role == UserRole.REPARTIDOR else 0)
        assert len(statements) == expected_count, statements
        assert all(
            q.startswith("select ") and " from vehicles " not in q for q in statements
        )
        for q in statements:
            assert "hashed_password" not in q and "reset_token" not in q
            assert "riders_1.notes" not in q
        assert not db.new and not db.dirty and not db.deleted
    linked = next(o for o in result if o["id"] == str(ids["order"]))
    assert linked["pricing"]["total"] == "0.31"
    assert linked["pricing"]["revision"] == 1
    assert linked["delivery"]["locked_bonus_amount"] == 1.25
    assert linked["delivery"]["id"] == str(ids["delivery"])


@pytest.mark.asyncio
async def test_profile_refresh_keeps_current_etags_and_unmodified_transaction(
    read_graphs,
):
    engine, sessions, ids = read_graphs
    actor = SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR)
    async with sessions() as reader:
        stale = await reader.scalar(
            select(Rider)
            .options(joinedload(Rider.user), joinedload(Rider.assigned_vehicle))
            .where(Rider.id == ids["rider"])
        )
        old = await riders_api.get_my_rider_profile(reader, actor)
        await reader.commit()
        async with sessions() as editor:
            await editor.execute(
                update(User)
                .where(User.id == ids["user"])
                .values(phone="+584129999999", first_name="Changed")
            )
            await editor.execute(
                update(Vehicle)
                .where(Vehicle.id == ids["vehicle"])
                .values(color="Red", status="MANTENIMIENTO")
            )
            await editor.commit()
        assert stale.user.first_name != "Changed"
        assert stale.assigned_vehicle.color == "Blue"
        expected = await profile_reference(sessions, ids["user"])
        with Statements(engine) as statements:
            current = await riders_api.get_my_rider_profile(reader, actor)
        assert current == expected
        assert current["profile_revision"] != old["profile_revision"]
        assert (
            current["assigned_vehicle"]["revision"]
            != old["assigned_vehicle"]["revision"]
        )
        assert current["assignment_revision"] == old["assignment_revision"]
        assert (
            current["first_name"] == "Changed" and current["phone"] == "+584129999999"
        )
        assert len(statements) == 1 and not reader.dirty


@pytest.mark.asyncio
async def test_foreign_order_filter_and_missing_profile_keep_errors(read_graphs):
    engine, sessions, ids = read_graphs
    async with sessions() as db:
        actor = SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR)
        with Statements(engine) as statements, pytest.raises(HTTPException) as error:
            await orders_api.list_orders(
                status=None,
                rider_id=str(ids["other_rider"]),
                limit=50,
                offset=0,
                db=db,
                current_user=actor,
            )
        assert error.value.status_code == 403
        assert len(statements) == 2 and all(
            " from vehicles " not in q for q in statements
        )
    async with sessions() as db:
        actor = SimpleNamespace(id=uuid4(), role=UserRole.REPARTIDOR)
        with pytest.raises(HTTPException) as error:
            await orders_api.list_orders(
                status=None,
                rider_id=None,
                limit=50,
                offset=0,
                db=db,
                current_user=actor,
            )
        assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_fleet_administrative_reader_still_loads_private_notes_and_owner(
    read_graphs,
):
    _, sessions, ids = read_graphs
    async with sessions() as db:
        vehicle = await db.get(Vehicle, ids["vehicle"])
        assert vehicle.notes == "Private fleet note " * 4096
        assert vehicle.rider.email == "graph-2@reader.test"
        assert len(vehicle_revision(vehicle)) == 64


@pytest.mark.asyncio
@pytest.mark.parametrize("owner", ["user", "other_user"])
async def test_benchmark_owned_page_keeps_identity_and_nonempty_exact_rows(
    read_graphs, owner
):
    engine, sessions, ids = read_graphs
    rid = ids["rider"] if owner == "user" else ids["other_rider"]
    expected = await order_reference(sessions, rid)
    request = Request({"type": "http", "query_string": b"limit=20&offset=0"})
    async with sessions() as db:
        actor = SimpleNamespace(id=ids[owner], role=UserRole.REPARTIDOR)
        with Statements(engine) as statements:
            result = await orders_api.my_order_catalog_page(
                request,
                status=None,
                search=None,
                limit=20,
                offset=0,
                db=db,
                current_user=actor,
            )
        assert result == dict(
            items=expected, total=1, limit=20, offset=0, owner_rider_id=str(rid)
        )
        assert len(statements) == 2 and statements[1].startswith("with ")
        assert all(
            " from vehicles " not in q
            and "hashed_password" not in q
            and "reset_token" not in q
            for q in statements
        )
        assert not db.new and not db.dirty and not db.deleted


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [UserRole.REPARTIDOR, UserRole.GERENTE])
async def test_summary_retains_owner_scope_with_identity_only_lookup(read_graphs, role):
    engine, sessions, ids = read_graphs
    async with sessions() as db:
        await db.execute(update(Order).values(created_at=datetime.utcnow()))
        await db.commit()
    async with sessions() as db:
        actor = SimpleNamespace(id=ids["user"], role=role)
        with Statements(engine) as statements:
            result = await orders_api.orders_summary(db, actor)
        expected = 1 if role == UserRole.REPARTIDOR else 3
        assert result == dict(today={"EN_RUTA": expected}, total_today=expected)
        assert len(statements) == (2 if role == UserRole.REPARTIDOR else 1)
        assert all(" from vehicles " not in q for q in statements)
        if role == UserRole.REPARTIDOR:
            assert statements[0].split(" from ")[0] == "select riders.id"


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [UserRole.REPARTIDOR, UserRole.GERENTE])
@pytest.mark.parametrize(
    "created,included",
    [
        (datetime(2026, 10, 29, 3, 59, 59, 999999), False),
        (datetime(2026, 10, 29, 4), True),
        (datetime(2026, 10, 29, 23, 59), True),
        (datetime(2026, 10, 30), True),
        (datetime(2026, 10, 30, 3, 59, 59, 999999), True),
        (datetime(2026, 10, 30, 4), False),
        (datetime(2026, 10, 30, 12), False),
    ],
)
async def test_order_summary_uses_local_day_boundaries_without_losing_scope(
    read_graphs, monkeypatch, role, created, included
):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            value = datetime(2026, 10, 30, 3, 30, tzinfo=timezone.utc)
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)

    monkeypatch.setattr(orders_api, "datetime", Clock)
    monkeypatch.setattr(settings, "CELERY_TIMEZONE", "America/Caracas")
    engine, sessions, ids = read_graphs
    async with sessions() as db:
        await db.execute(update(Order).values(created_at=created))
        await db.commit()
    async with sessions() as db:
        with Statements(engine) as statements:
            result = await orders_api.orders_summary(
                db, SimpleNamespace(id=ids["user"], role=role)
            )
        expected = (1 if role == UserRole.REPARTIDOR else 3) if included else 0
        assert result == {
            "today": {"EN_RUTA": expected} if expected else {},
            "total_today": expected,
        }
        assert len(statements) == (2 if role == UserRole.REPARTIDOR else 1)
        assert "date(" not in statements[-1]
        assert (
            "orders.created_at >=" in statements[-1]
            and "orders.created_at <" in statements[-1]
        )
        assert not db.new and not db.dirty and not db.deleted
