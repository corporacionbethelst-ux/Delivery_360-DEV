"""Bounded connection reuse with an explicitly selected PostgreSQL test database."""

import asyncio
import os

import pytest
from sqlalchemy import event, text
from sqlalchemy.engine import make_url

from tests.test_database_pool import configured_test_pool, two_request_waves


@pytest.fixture
async def reporting_pool():
    raw = os.environ.get("TEST_DATABASE_URL")
    if not raw:
        pytest.skip("TEST_DATABASE_URL required for real PostgreSQL pool checks")
    url = make_url(raw)
    if url.get_backend_name() != "postgresql" or not (url.database or "").startswith(
        "test_"
    ):
        pytest.fail("Pool checks require an explicit PostgreSQL test_* database")
    engine = configured_test_pool(url.set(drivername="postgresql+asyncpg"))
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_postgresql_reuses_connections_between_request_waves(reporting_pool):
    await two_request_waves(reporting_pool)


@pytest.mark.asyncio
async def test_fifty_postgresql_requests_remain_within_thirty_connections(
    reporting_pool,
):
    saturated = asyncio.Event()
    release = asyncio.Event()
    active = 0
    peak = 0
    opened = []
    event.listen(
        reporting_pool.sync_engine, "connect", lambda *args: opened.append(True)
    )

    async def request():
        nonlocal active, peak
        async with reporting_pool.connect() as conn:
            active += 1
            peak = max(peak, active)
            if active == 30:
                saturated.set()
            try:
                await release.wait()
                return await conn.scalar(text("SELECT 1"))
            finally:
                active -= 1

    requests = [asyncio.create_task(request()) for _ in range(50)]
    try:
        await asyncio.wait_for(saturated.wait(), 10)
        assert not any(task.done() for task in requests)
        release.set()
        results = await asyncio.wait_for(asyncio.gather(*requests), 20)
        assert results == [1] * 50 and peak == 30 and len(opened) == 30
        assert reporting_pool.sync_engine.pool.checkedout() == 0
    finally:
        release.set()
        await asyncio.gather(*requests, return_exceptions=True)
