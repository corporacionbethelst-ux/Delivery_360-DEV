"""Complete owner operational overview, independent of finance and sampled catalogs."""

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID
import pytest
from fastapi import HTTPException
from starlette.requests import Request
from sqlalchemy import update
from app.api.v1 import orders as api
from app.models.order import Order, OrderStatus
from app.models.user import UserRole
from app.core.config import settings
from tests.test_rider_read_graphs import read_graphs, Statements  # noqa: F401

NOW = datetime(2026, 10, 30, 3, 30, tzinfo=timezone.utc)


@pytest.fixture
def clock(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)

    monkeypatch.setattr(api, "datetime", Clock)
    monkeypatch.setattr(settings, "CELERY_TIMEZONE", "America/Caracas")


def request(query=b""):
    return Request({"type": "http", "query_string": query})


@pytest.mark.asyncio
async def test_oldest_active_is_not_hidden_behind_recent_history_and_cost_is_bounded(
    read_graphs, clock
):
    engine, sessions, ids = read_graphs
    async with sessions() as db:
        db.add_all(
            [
                Order(
                    id=UUID(int=n),
                    customer_name="Recent",
                    customer_phone="123",
                    pickup_address="A",
                    delivery_address="B",
                    assigned_rider_id=ids["rider"],
                    status=OrderStatus.CANCELADO,
                    created_at=datetime(2026, 10, 29),
                )
                for n in range(10, 190)
            ]
        )
        db.add(
            Order(
                id=UUID(int=4),
                customer_name="Tie",
                customer_phone="123",
                pickup_address="A",
                delivery_address="B",
                assigned_rider_id=ids["rider"],
                status=OrderStatus.ASIGNADO,
                created_at=datetime(2026, 1, 1),
            )
        )
        await db.commit()
    async with sessions() as db:
        with Statements(engine) as statements:
            data = await api.my_order_overview(
                request(), db, SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR)
            )
        assert len(statements) == 2
        assert data["active_count"] == 2 and data["next_order"]["id"] == str(
            ids["order"]
        )
        assert data["next_order"]["pricing"]["total"] == "0.31"
        assert data["owner_rider_id"] == str(ids["rider"])
        assert data["delivered_today_count"] == 0
        assert data["period_start"] == datetime(2026, 10, 29, 4, tzinfo=timezone.utc)
        assert data["period_end"] == data["generated_at"] == NOW
        assert not db.new and not db.dirty and not db.deleted
        assert all("vehicles" not in statement.lower() for statement in statements)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "completed,expected",
    [
        (datetime(2026, 10, 29, 3, 59, 59), 0),
        (datetime(2026, 10, 29, 4), 1),
        (datetime(2026, 10, 30, 0), 1),
        (datetime(2026, 10, 30, 3, 29, 59), 1),
        (datetime(2026, 10, 30, 3, 30), 0),
        (datetime(2026, 10, 30, 4), 0),
        (None, 0),
    ],
)
async def test_delivered_cohort_uses_local_day_and_completion_instead_of_creation(
    read_graphs, clock, completed, expected
):
    _, sessions, ids = read_graphs
    async with sessions() as db:
        await db.execute(
            update(Order)
            .where(Order.id == ids["order"])
            .values(status=OrderStatus.ENTREGADO, delivered_at=completed)
        )
        await db.commit()
        data = await api.my_order_overview(
            request(), db, SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR)
        )
        assert data["delivered_today_count"] == expected
        assert data["active_count"] == 0 and data["next_order"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query", [b"rider_id=other", b"limit=100", b"status=EN_RUTA", b"x=1&x=2"]
)
async def test_overview_does_not_accept_owner_or_sample_filters(
    read_graphs, clock, query
):
    engine, sessions, ids = read_graphs
    async with sessions() as db:
        with Statements(engine) as statements, pytest.raises(HTTPException) as caught:
            await api.my_order_overview(
                request(query),
                db,
                SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR),
            )
        assert caught.value.status_code == 422 and len(statements) == 0
