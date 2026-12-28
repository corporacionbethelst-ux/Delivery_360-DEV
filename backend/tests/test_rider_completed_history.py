"""Owner history includes all real completed deliveries, never synthetic orders."""

from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4
import pytest
from fastapi import HTTPException
from starlette.requests import Request
from app.api.v1.deliveries import my_completed_deliveries
from app.models.delivery import Delivery, DeliveryStatus
from app.models.order import Order, OrderStatus
from app.models.user import UserRole
from tests.test_rider_read_graphs import read_graphs, Statements  # noqa: F401


@pytest.fixture
async def history(read_graphs):
    engine, sessions, ids = read_graphs
    async with sessions() as db:
        for n in range(23):
            order = Order(
                id=UUID(int=100 + n),
                customer_name=f"Customer {n}",
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                assigned_rider_id=ids["rider"],
                status=OrderStatus.ENTREGADO,
            )
            db.add(order)
            await db.flush()
            db.add(
                Delivery(
                    id=UUID(int=1000 + n),
                    order_id=order.id,
                    rider_id=ids["rider"],
                    status=DeliveryStatus.COMPLETADA,
                    created_at=datetime(2026, 12, 1) - timedelta(days=n),
                    completed_at=(
                        datetime(2026, 10, 1) + timedelta(hours=n) if n < 21 else None
                    ),
                )
            )
        other = Order(
            customer_name="Other",
            customer_phone="123",
            pickup_address="A",
            delivery_address="B",
            assigned_rider_id=ids["other_rider"],
            status=OrderStatus.ENTREGADO,
        )
        db.add(other)
        await db.flush()
        db.add(
            Delivery(
                order_id=other.id,
                rider_id=ids["other_rider"],
                status=DeliveryStatus.COMPLETADA,
                completed_at=datetime(2027, 1, 1),
            )
        )
        db.add(
            Order(
                customer_name="Synthetic forbidden",
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                assigned_rider_id=ids["rider"],
                status=OrderStatus.ENTREGADO,
                delivered_at=datetime(2027, 1, 1),
            )
        )
        await db.commit()
    return engine, sessions, ids


def request(query=b""):
    return Request({"type": "http", "query_string": query})


@pytest.mark.asyncio
@pytest.mark.parametrize("offset,expected", [(0, 10), (10, 10), (20, 3), (100, 0)])
async def test_complete_counts_bounded_pages_and_owner_scope(history, offset, expected):
    engine, sessions, ids = history
    async with sessions() as db:
        with Statements(engine) as statements:
            result = await my_completed_deliveries(
                request(),
                10,
                offset,
                db,
                SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR),
            )
        assert len(statements) == 2
        assert (
            result.total == 23
            and result.undated_count == 2
            and len(result.items) == expected
        )
        assert result.owner_rider_id == ids["rider"]
        assert all(
            row.rider_id == ids["rider"] and row.status == "COMPLETADA"
            for row in result.items
        )
        assert not db.new and not db.dirty and not db.deleted
        assert all(
            "vehicles" not in s
            and "locked_bonus" not in s
            and "hashed_password" not in s
            for s in statements
        )
        if offset == 0:
            assert result.items[0].id == UUID(int=1020)
            assert result.items[0].completed_at.tzinfo is not None
        if offset == 20:
            assert [row.id for row in result.items] == [
                UUID(int=1000),
                UUID(int=1021),
                UUID(int=1022),
            ]
            assert [row.completed_at for row in result.items][1:] == [None, None]


@pytest.mark.asyncio
async def test_other_owner_receives_only_their_history(history):
    _, sessions, ids = history
    async with sessions() as db:
        response = await my_completed_deliveries(
            request(),
            10,
            0,
            db,
            SimpleNamespace(id=ids["other_user"], role=UserRole.REPARTIDOR),
        )
        assert response.total == 1 and len(response.items) == 1
        assert response.items[0].customer_name == "Other"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query",
    [b"rider_id=x", b"status=COMPLETADA", b"limit=10&limit=5", b"offset=0&offset=10"],
)
async def test_filters_and_duplicates_are_rejected_before_business_reads(
    history, query
):
    engine, sessions, ids = history
    async with sessions() as db:
        with Statements(engine) as statements, pytest.raises(HTTPException) as caught:
            await my_completed_deliveries(
                request(query),
                10,
                0,
                db,
                SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR),
            )
        assert caught.value.status_code == 422 and len(statements) == 0


@pytest.mark.asyncio
async def test_missing_profile_is_not_an_empty_history(history):
    _, sessions, _ = history
    async with sessions() as db:
        with pytest.raises(HTTPException) as caught:
            await my_completed_deliveries(
                request(),
                10,
                0,
                db,
                SimpleNamespace(id=uuid4(), role=UserRole.REPARTIDOR),
            )
        assert caught.value.status_code == 404


@pytest.mark.asyncio
async def test_owner_without_real_completed_rows_is_confirmed_empty(read_graphs):
    _, sessions, ids = read_graphs
    async with sessions() as db:
        data = await my_completed_deliveries(
            request(),
            10,
            0,
            db,
            SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR),
        )
        assert data.total == data.undated_count == 0 and data.items == []
