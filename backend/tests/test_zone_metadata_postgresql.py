"""Real row-lock races and authorization revalidation for operational metadata."""

import asyncio
from concurrent.futures import Future
import pytest
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import create_access_token
from app.models.zone import Zone
from app.models.user import User, UserRole
from tests.test_zone_tariffs_postgresql import zone_db  # noqa: F401
from tests.test_financial_reports_exact_postgresql import (
    reports_db,
    quote_db,
    currency_db,
)  # noqa: F401
from tests.test_assignment_concurrency_postgresql import wait_for_blocker


def request(f, method="GET", body=None, revision=None, suffix="/metadata"):
    headers = {"Authorization": "Bearer " + create_access_token(f[2]["GERENTE"])}
    if revision is not None:
        headers["If-Match"] = '"' + revision + '"'
    return f[0].request(
        method, f"/api/v1/zones/{f[2]['zone']}" + suffix, json=body, headers=headers
    )


@pytest.mark.asyncio
async def test_two_conditional_writers_have_exactly_one_winner(zone_db):
    f = zone_db
    revision = request(f).json()["metadata_revision"]
    results = await asyncio.gather(
        *(
            asyncio.to_thread(request, f, "PATCH", {"name": name}, revision)
            for name in ("First writer", "Second writer")
        )
    )
    assert sorted(r.status_code for r in results) == [200, 409]
    winner = next(r.json() for r in results if r.status_code == 200)
    assert request(f).json() == winner
    loser = next(r for r in results if r.status_code == 409)
    assert loser.json()["detail"]["code"] == "ZONE_METADATA_CONFLICT"


@pytest.mark.asyncio
async def test_delete_and_patch_share_the_same_row_lock(zone_db):
    f = zone_db
    revision = request(f).json()["metadata_revision"]
    patched, deleted = await asyncio.gather(
        asyncio.to_thread(request, f, "PATCH", {"name": "Retained winner"}, revision),
        asyncio.to_thread(request, f, "DELETE", None, revision),
    )
    assert (patched.status_code, deleted.status_code) in {(200, 409), (404, 200)}
    current = request(f)
    if deleted.status_code == 200:
        assert current.status_code == 404
        assert deleted.json()["metadata_revision"] == revision
    else:
        assert (
            current.status_code == 200 and current.json()["name"] == "Retained winner"
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change,status",
    [
        ({"token_version": 1}, 401),
        ({"is_active": False}, 401),
        ({"role": UserRole.OPERADOR}, 403),
    ],
)
async def test_actor_change_during_real_zone_lock_wait_is_rejected(
    zone_db, monkeypatch, change, status
):
    f = zone_db
    revision = request(f).json()["metadata_revision"]
    waiting = Future()
    original = AsyncSession.scalar

    async def observed(db, statement, *args, **kwargs):
        if (
            getattr(statement, "_for_update_arg", None) is not None
            and not waiting.done()
        ):
            waiting.set_result(await original(db, text("SELECT pg_backend_pid()")))
        return await original(db, statement, *args, **kwargs)

    monkeypatch.setattr(AsyncSession, "scalar", observed)
    async with asyncio.timeout(20):
        async with f[1]() as blocker:
            pid = await blocker.scalar(text("SELECT pg_backend_pid()"))
            await blocker.execute(
                select(Zone).where(Zone.id == f[2]["zone"]).with_for_update()
            )
            pending = asyncio.create_task(
                asyncio.to_thread(request, f, "PATCH", {"name": "Forbidden"}, revision)
            )
            try:
                waiter = await asyncio.wait_for(asyncio.wrap_future(waiting), 5)
                await wait_for_blocker(f[1], waiter, pid)
                async with f[1]() as writer:
                    await writer.execute(
                        update(User).where(User.id == f[2]["GERENTE"]).values(**change)
                    )
                    await writer.commit()
            finally:
                await blocker.rollback()
            result = await pending
    assert result.status_code == status, result.text
    async with f[1]() as db:
        row = await db.get(Zone, f[2]["zone"])
        assert row.name == "Historical zone"


@pytest.mark.asyncio
async def test_financial_changes_do_not_invalidate_metadata_but_legacy_metadata_does(
    zone_db,
):
    f = zone_db
    revision = request(f).json()["metadata_revision"]
    response = request(
        f,
        "PATCH",
        {"delivery_fee_base": 7, "cost_per_km": 3, "bonus_multiplier": 2},
        suffix="",
    )
    assert response.status_code == 200
    assert request(f).json()["metadata_revision"] == revision
    accepted = request(f, "PATCH", {"name": "Conditional"}, revision)
    assert accepted.status_code == 200
    stale = accepted.json()["metadata_revision"]
    assert request(f, "PATCH", {"name": "Legacy writer"}, suffix="").status_code == 200
    assert request(f, "PATCH", {"name": "Stale"}, stale).status_code == 409
    assert request(f, "DELETE", revision=stale).status_code == 409
    assert request(f).json()["name"] == "Legacy writer"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change,status",
    [
        ({"token_version": 1}, 401),
        ({"is_active": False}, 401),
        ({"role": UserRole.OPERADOR}, 403),
    ],
)
async def test_delete_rechecks_actor_after_actual_rider_update_wait(
    zone_db, monkeypatch, change, status
):
    from app.models.rider import Rider

    f = zone_db
    async with f[1]() as db:
        await db.execute(
            update(Rider)
            .where(Rider.id == f[2]["rider"])
            .values(zone_id=f[2]["zone"], operating_zone="Z109")
        )
        await db.commit()
    revision = request(f).json()["metadata_revision"]
    waiting = Future()
    original = AsyncSession.execute

    async def observed(db, statement, *args, **kwargs):
        table = getattr(statement, "table", None)
        if (
            db.info.get("currency_request")
            and getattr(statement, "is_update", False)
            and table is not None
            and table.name == "riders"
            and not waiting.done()
        ):
            waiting.set_result(
                (await original(db, text("SELECT pg_backend_pid()"))).scalar_one()
            )
        return await original(db, statement, *args, **kwargs)

    monkeypatch.setattr(AsyncSession, "execute", observed)
    async with asyncio.timeout(20):
        async with f[1]() as blocker:
            pid = await blocker.scalar(text("SELECT pg_backend_pid()"))
            await blocker.execute(
                select(Rider.id).where(Rider.id == f[2]["rider"]).with_for_update()
            )
            pending = asyncio.create_task(
                asyncio.to_thread(request, f, "DELETE", None, revision)
            )
            try:
                waiter = await asyncio.wait_for(asyncio.wrap_future(waiting), 5)
                await wait_for_blocker(f[1], waiter, pid)
                async with f[1]() as writer:
                    await writer.execute(
                        update(User).where(User.id == f[2]["GERENTE"]).values(**change)
                    )
                    await writer.commit()
            finally:
                await blocker.rollback()
            result = await pending
    assert result.status_code == status, result.text
    async with f[1]() as db:
        row = await db.get(Zone, f[2]["zone"])
        rider = await db.get(Rider, f[2]["rider"])
        assert row is not None and row.name == "Historical zone"
        assert rider.zone_id == row.id and rider.operating_zone == "Z109"


@pytest.mark.asyncio
async def test_patch_rechecks_actor_after_unique_index_flush_wait(zone_db, monkeypatch):
    f = zone_db
    async with f[1]() as db:
        other = Zone(name="Index blocker", code="IDX200")
        db.add(other)
        await db.commit()
        other_id = other.id
    revision = request(f).json()["metadata_revision"]
    waiting = Future()
    original = AsyncSession.flush

    async def observed(db, *args, **kwargs):
        if (
            db.info.get("currency_request")
            and any(
                isinstance(row, Zone)
                and row.id == f[2]["zone"]
                and row.code == "NEW200"
                for row in db.dirty
            )
            and not waiting.done()
        ):
            connection = await db.connection()
            waiting.set_result(await connection.scalar(text("SELECT pg_backend_pid()")))
        return await original(db, *args, **kwargs)

    monkeypatch.setattr(AsyncSession, "flush", observed)
    async with asyncio.timeout(20):
        async with f[1]() as blocker:
            pid = await blocker.scalar(text("SELECT pg_backend_pid()"))
            await blocker.execute(
                update(Zone).where(Zone.id == other_id).values(code="NEW200")
            )
            pending = asyncio.create_task(
                asyncio.to_thread(request, f, "PATCH", {"code": "NEW200"}, revision)
            )
            try:
                waiter = await asyncio.wait_for(asyncio.wrap_future(waiting), 5)
                await wait_for_blocker(f[1], waiter, pid)
                async with f[1]() as writer:
                    await writer.execute(
                        update(User)
                        .where(User.id == f[2]["GERENTE"])
                        .values(token_version=1)
                    )
                    await writer.commit()
            finally:
                await blocker.rollback()
            result = await pending
    assert result.status_code == 401, result.text
    async with f[1]() as db:
        row = await db.get(Zone, f[2]["zone"])
        assert row.code == "Z109" and row.name == "Historical zone"
        assert (await db.get(Zone, other_id)).code == "IDX200"
