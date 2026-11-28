"""Real PostgreSQL migration, cross-session races, rollback and durable receipts."""
import asyncio
import importlib.util
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from sqlalchemy import func, select, delete
from sqlalchemy.exc import IntegrityError

from tests.test_wallet_postgresql import pg_wallets  # noqa: F401
from tests.test_shift_postgresql import pg_shifts  # noqa: F401
from app.models.rider import Rider
from app.models.shift import Shift
from app.models.shift_creation import ShiftCreation
from app.services.shift_creation import create_keyed_shift, ensure_rider_deletable


def migration():
    path = Path(__file__).parents[1] / "alembic/versions/20261128_shift_creation.py"
    spec = importlib.util.spec_from_file_location("shift_receipt_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
async def pg_creation(pg_shifts):
    sessions, ids = pg_shifts
    async with sessions() as db:
        connection = await db.connection()
        def apply(sync):
            with Operations.context(MigrationContext.configure(sync)):
                migration().upgrade()
        await connection.run_sync(apply)
        await db.commit()
        riders = list((await db.scalars(select(Shift.rider_id).where(Shift.id.in_(ids)))).all())
        actors = list((await db.scalars(select(Rider.user_id).where(Rider.id.in_(riders)).order_by(Rider.id))).all())
    return sessions, actors, riders[0], ids


async def create(sessions, actor, rider, key, notes="Original", fail=False):
    async with sessions() as db:
        async with db.begin():
            shift = await create_keyed_shift(db, actor, key, rider,
                datetime(2026, 11, 28, 12), datetime(2026, 11, 28, 20), notes, None)
            result = shift.id
            if fail:
                raise RuntimeError("Synthetic outer transaction failure")
        return result


@pytest.mark.asyncio
async def test_concurrent_same_actor_key_creates_once_across_sessions(pg_creation):
    sessions, actors, rider, ids = pg_creation
    key = uuid4()
    results = await asyncio.gather(*(create(sessions, actors[0], rider, key) for _ in range(4)))
    assert len(set(results)) == 1
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Shift)) == len(ids) + 1
        assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 1


@pytest.mark.asyncio
async def test_racing_changed_payload_has_one_winner_and_one_conflict(pg_creation):
    sessions, actors, rider, _ = pg_creation
    key = uuid4()
    results = await asyncio.gather(*(create(sessions, actors[0], rider, key, notes=n) for n in ("A", "B")), return_exceptions=True)
    errors = [r for r in results if isinstance(r, Exception)]
    assert len(errors) == 1 and isinstance(errors[0], HTTPException) and errors[0].status_code == 409
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 1


@pytest.mark.asyncio
async def test_keys_are_scoped_to_actor_and_distinct_keys_remain_distinct(pg_creation):
    sessions, actors, rider, _ = pg_creation
    key = uuid4()
    results = await asyncio.gather(*(create(sessions, actor, rider, key) for actor in actors))
    results.append(await create(sessions, actors[0], rider, uuid4()))
    assert len(set(results)) == 3


@pytest.mark.asyncio
async def test_outer_rollback_leaves_no_receipt_or_shift_and_key_can_retry(pg_creation):
    sessions, actors, rider, ids = pg_creation
    key = uuid4()
    with pytest.raises(RuntimeError):
        await create(sessions, actors[0], rider, key, fail=True)
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Shift)) == len(ids)
        assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 0
    result = await create(sessions, actors[0], rider, key)
    assert result == await create(sessions, actors[0], rider, key)


@pytest.mark.asyncio
async def test_receipt_and_parent_identity_cannot_be_deleted_indirectly(pg_creation):
    sessions, actors, rider, _ = pg_creation
    result = await create(sessions, actors[0], rider, uuid4())
    async with sessions() as db:
        with pytest.raises(HTTPException) as conflict:
            await ensure_rider_deletable(db, rider)
        assert conflict.value.status_code == 409
        await db.rollback()
        with pytest.raises(IntegrityError):
            await db.execute(delete(Shift).where(Shift.id == result))
        await db.rollback()


@pytest.mark.asyncio
async def test_deleted_rider_does_not_consume_creation_key(pg_creation):
    sessions, actors, rider, _ = pg_creation
    async with sessions() as db:
        async with db.begin():
            await ensure_rider_deletable(db, rider)
            await db.execute(delete(Rider).where(Rider.id == rider))
    with pytest.raises(HTTPException) as missing:
        await create(sessions, actors[0], rider, uuid4())
    assert missing.value.status_code == 404
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 0


@pytest.mark.asyncio
async def test_keyed_creation_and_rider_deletion_have_one_coherent_winner(pg_creation):
    sessions, actors, rider, _ = pg_creation
    key = uuid4()
    async def remove():
        async with sessions() as db:
            async with db.begin():
                await ensure_rider_deletable(db, rider)
                await db.execute(delete(Rider).where(Rider.id == rider))
        return "deleted"
    created, removed = await asyncio.gather(
        create(sessions, actors[0], rider, key), remove(), return_exceptions=True,
    )
    if removed == "deleted":
        assert isinstance(created, HTTPException) and created.status_code == 404
        expected = 0
    else:
        assert isinstance(removed, HTTPException) and removed.status_code == 409
        assert created == await create(sessions, actors[0], rider, key)
        expected = 1
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == expected


@pytest.mark.asyncio
async def test_migration_preserves_history_and_refuses_destructive_downgrade(pg_creation):
    sessions, _, _, ids = pg_creation
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Shift)) == len(ids)
        assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 0
    with pytest.raises(RuntimeError, match="Conservar comprobantes"):
        migration().downgrade()
