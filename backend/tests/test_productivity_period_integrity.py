"""Executable interval integrity checks; PostgreSQL concurrency is tested separately."""

from datetime import datetime, date, timedelta
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from app.api.v1.productivity import rider_productivity
from app.core.config import settings
from app.models.productivity import ProductivityMetrics
from app.models.shift import Shift
from app.models.user import UserRole
from app.services.worker_jobs import WorkerJobs
from tests.test_rider_read_graphs import read_graphs  # noqa: F401

START = datetime(2026, 10, 28)


@pytest.fixture
async def periods(read_graphs, monkeypatch):
    engine, sessions, ids = read_graphs
    monkeypatch.setattr(settings, "CELERY_TIMEZONE", "UTC")
    async with engine.begin() as conn:
        await conn.run_sync(Shift.__table__.create)
        await conn.run_sync(ProductivityMetrics.__table__.create)
    return sessions, ids


@pytest.mark.asyncio
@pytest.mark.parametrize("begin,finish", [(-3, 21), (3, 27), (-1, 25), (1, 23)])
async def test_overlap_rejects_write_and_limit_one_history_without_repair(
    periods, begin, finish
):
    sessions, ids = periods
    async with sessions() as db:
        historical = ProductivityMetrics(
            rider_id=ids["rider"],
            period_start=START + timedelta(hours=begin),
            period_end=START + timedelta(hours=finish),
            total_earnings=123.5,
        )
        db.add(historical)
        await db.commit()
        historical_id = historical.id
        with pytest.raises(ValueError, match="Overlapping"):
            await WorkerJobs(db).rider_metrics(ids["rider"], date(2026, 10, 28))
        assert (
            await db.scalar(select(func.count()).select_from(ProductivityMetrics)) == 1
        )
        db.add(
            ProductivityMetrics(
                rider_id=ids["rider"],
                period_start=START,
                period_end=START + timedelta(days=1),
            )
        )
        await db.commit()
        with pytest.raises(HTTPException) as caught:
            await rider_productivity(
                ids["rider"],
                1,
                db,
                SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR),
            )
        assert caught.value.status_code == 409
        row = await db.get(ProductivityMetrics, historical_id)
        assert row.total_earnings == 123.5


@pytest.mark.asyncio
@pytest.mark.parametrize("direction", [-1, 1])
async def test_touching_periods_allow_new_day_and_idempotent_replay(periods, direction):
    sessions, ids = periods
    async with sessions() as db:
        start = START + timedelta(days=direction)
        db.add(
            ProductivityMetrics(
                rider_id=ids["rider"],
                period_start=start,
                period_end=start + timedelta(days=1),
                total_earnings=77.5,
            )
        )
        await db.commit()
        first = await WorkerJobs(db).rider_metrics(ids["rider"], date(2026, 10, 28))
        second = await WorkerJobs(db).rider_metrics(ids["rider"], date(2026, 10, 28))
        assert first["metric_id"] == second["metric_id"]
        assert (
            await db.scalar(select(func.count()).select_from(ProductivityMetrics)) == 2
        )
        rows = await rider_productivity(
            ids["rider"],
            1,
            db,
            SimpleNamespace(id=ids["user"], role=UserRole.REPARTIDOR),
        )
        assert len(rows) == 1
