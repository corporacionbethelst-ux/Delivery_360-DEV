"""Real connection lifecycles using the application's bounded pool configuration."""

import asyncio

import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.database import engine as application_engine


def configured_test_pool(url):
    pool = application_engine.sync_engine.pool
    assert pool.size() + pool._max_overflow == 30
    return create_async_engine(
        url,
        poolclass=type(pool),
        pool_size=pool.size(),
        max_overflow=pool._max_overflow,
        pool_pre_ping=pool._pre_ping,
    )


async def two_request_waves(engine):
    counts = {"opened": 0, "closed": 0}

    def opened(*args):
        counts["opened"] += 1

    def closed(*args):
        counts["closed"] += 1

    event.listen(engine.sync_engine, "connect", opened)
    event.listen(engine.sync_engine, "close", closed)
    observations = []
    for _ in range(2):
        connections = await asyncio.gather(*(engine.connect() for _ in range(30)))
        try:
            await asyncio.gather(
                *(conn.execute(text("SELECT 1")) for conn in connections)
            )
        finally:
            await asyncio.gather(*(conn.close() for conn in connections))
        observations.append(dict(counts))
    assert observations == [{"opened": 30, "closed": 0}] * 2, observations
    assert engine.sync_engine.pool.checkedout() == 0


@pytest.mark.asyncio
async def test_pool_reuses_connections_across_request_waves(tmp_path):
    engine = configured_test_pool(
        "sqlite+aiosqlite:///" + str(tmp_path / "waves.sqlite")
    )
    try:
        await two_request_waves(engine)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_pool_rollback_does_not_leak_into_next_request(tmp_path):
    engine = configured_test_pool(
        "sqlite+aiosqlite:///" + str(tmp_path / "rollback.sqlite")
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("CREATE TABLE request_state (id INTEGER PRIMARY KEY)")
            )
        async with engine.connect() as conn:
            await conn.execute(text("INSERT INTO request_state VALUES (1)"))
            await conn.rollback()
        async with engine.connect() as conn:
            assert await conn.scalar(text("SELECT count(*) FROM request_state")) == 0
        assert engine.sync_engine.pool.checkedout() == 0
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_pool_replaces_invalidated_connection(tmp_path):
    engine = configured_test_pool(
        "sqlite+aiosqlite:///" + str(tmp_path / "invalidate.sqlite")
    )
    opened = []
    event.listen(engine.sync_engine, "connect", lambda *args: opened.append(True))
    try:
        async with engine.connect() as conn:
            assert await conn.scalar(text("SELECT 1")) == 1
            await conn.invalidate()
        async with engine.connect() as conn:
            assert await conn.scalar(text("SELECT 1")) == 1
        assert len(opened) == 2 and engine.sync_engine.pool.checkedout() == 0
    finally:
        await engine.dispose()
