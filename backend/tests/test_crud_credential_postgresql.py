"""Native locks, stale ORM snapshots, email claims and credential rollback."""

import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select, text

from app.crud import user as crud
from app.models.user import User, UserRole
from app.services.token_revocation import revoke_user_tokens
from tests.account_hash_probe import PASSWORD, hash_probe  # noqa: F401
from tests.test_crud_credential_work import crud_hash_probe, payload  # noqa: F401
from tests.test_account_hashing_postgresql import blocked_by
from tests.test_wallet_postgresql import pg_wallets  # noqa: F401


@pytest.mark.asyncio
async def test_crud_credential_postgresql_email_claim_serializes_creations(
    pg_wallets, crud_hash_probe
):
    sessions, _, _ = pg_wallets
    owner_pid = []
    ready = asyncio.Queue()

    async def owner():
        async with sessions() as db:
            owner_pid.append(await db.scalar(select(func.pg_backend_pid())))
            return await crud.user.create_with_password(db, payload())

    async def competitor():
        async with sessions() as db:
            await ready.put(await db.scalar(select(func.pg_backend_pid())))
            with pytest.raises(HTTPException) as conflict:
                await crud.user.create_with_password(db, payload())
            assert not db.in_transaction()
            return conflict.value.status_code

    async with asyncio.timeout(30):
        async with asyncio.TaskGroup() as group:
            async with crud_hash_probe.checkpoint.run(owner()) as pending:
                other = group.create_task(competitor())
                await blocked_by(sessions, await ready.get(), owner_pid[0])
                assert not pending.done() and not other.done()
    assert other.result() == 409 and len(crud_hash_probe.calls) == 1
    async with sessions() as db:
        rows = (
            await db.scalars(select(User).where(User.email == "new179@example.com"))
        ).all()
        assert len(rows) == 1 and rows[0].id == pending.result().id
        assert rows[0].hashed_password == crud_hash_probe.hashed


@pytest.mark.asyncio
async def test_crud_credential_postgresql_worker_keeps_lock_and_both_revocations(
    pg_wallets, crud_hash_probe
):
    sessions, _, _ = pg_wallets
    async with sessions() as db:
        uid = await db.scalar(select(User.id).order_by(User.id).limit(1))
    owner_pid = []
    ready = asyncio.Queue()

    async def owner():
        async with sessions() as db:
            row = await db.get(User, uid)
            owner_pid.append(await db.scalar(select(func.pg_backend_pid())))
            return await crud.user.update_password(db, row, PASSWORD)

    async def competitor():
        async with sessions() as db:
            await ready.put(await db.scalar(select(func.pg_backend_pid())))
            version = await revoke_user_tokens(db, uid)
            await db.commit()
            return version

    async with asyncio.timeout(30):
        async with asyncio.TaskGroup() as group:
            async with crud_hash_probe.checkpoint.run(owner()) as pending:
                other = group.create_task(competitor())
                await blocked_by(sessions, await ready.get(), owner_pid[0])
                assert not pending.done() and not other.done()
    assert other.result() == 2 and len(crud_hash_probe.calls) == 1
    async with sessions() as db:
        row = await db.get(User, uid)
        assert row.token_version == 2 and row.hashed_password == crud_hash_probe.hashed
        assert row.reset_token is None and row.reset_token_expires is None


@pytest.mark.asyncio
async def test_crud_credential_postgresql_two_deactivations_retire_once(pg_wallets):
    sessions, _, _ = pg_wallets
    ready = asyncio.Queue()
    async with asyncio.timeout(30):
        async with sessions() as locker:
            row = await locker.scalar(
                select(User).order_by(User.id).limit(1).with_for_update()
            )
            uid = row.id

            async def deactivate():
                async with sessions() as db:
                    stale = await db.get(User, uid)
                    await ready.put(await db.scalar(select(func.pg_backend_pid())))
                    return await crud.user.deactivate(db, stale)

            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(deactivate()) for _ in range(2)]
                for _ in range(2):
                    # A later waiter can queue behind the first waiter rather
                    # than directly behind the row owner in PostgreSQL.
                    waiter = await ready.get()
                    async with sessions() as observer:
                        while not await observer.scalar(
                            text("SELECT cardinality(pg_blocking_pids(:waiter)) > 0"),
                            {"waiter": waiter},
                        ):
                            await asyncio.sleep(0.01)
                assert all(not task.done() for task in tasks)
                await locker.commit()
    assert all(
        not task.result().is_active and task.result().token_version == 1
        for task in tasks
    )
    async with sessions() as db:
        row = await db.get(User, uid)
        assert not row.is_active and row.token_version == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["password", "deactivate"])
async def test_crud_credential_postgresql_stale_object_preserves_live_metadata(
    pg_wallets, monkeypatch, kind
):
    sessions, _, _ = pg_wallets
    monkeypatch.setattr(crud, "get_password_hash", lambda value: "worker-hash179")
    async with sessions() as db:
        row = await db.scalar(select(User).order_by(User.id).limit(1))
        uid = row.id
        async with sessions() as other:
            current = await other.get(User, uid)
            current.first_name = "Concurrent"
            current.role = UserRole.CLIENTE
            current.token_version = 7
            await other.commit()
        assert row.first_name != "Concurrent" and row.token_version == 0
        result = await (
            crud.user.update_password(db, row, PASSWORD)
            if kind == "password"
            else crud.user.deactivate(db, row)
        )
        assert result.id == uid and result.first_name == "Concurrent"
        assert result.role == UserRole.CLIENTE and result.token_version == 8
    async with sessions() as db:
        current = await db.get(User, uid)
        assert current.first_name == "Concurrent" and current.role == UserRole.CLIENTE
        assert current.token_version == 8


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["password", "deactivate"])
async def test_crud_credential_postgresql_failure_after_real_revocation_rolls_back(
    pg_wallets, monkeypatch, kind
):
    sessions, _, _ = pg_wallets
    monkeypatch.setattr(crud, "get_password_hash", lambda value: "worker-hash179")

    async def fail_after_increment(db, uid):
        assert await revoke_user_tokens(db, uid) == 1
        raise RuntimeError("injected post-revocation failure")

    monkeypatch.setattr(crud, "revoke_user_tokens", fail_after_increment)
    async with sessions() as db:
        row = await db.scalar(select(User).order_by(User.id).limit(1))
        before = (await db.execute(select(User.__table__).order_by(User.id))).all()
        with pytest.raises(RuntimeError, match="injected post-revocation failure"):
            await (
                crud.user.update_password(db, row, PASSWORD)
                if kind == "password"
                else crud.user.deactivate(db, row)
            )
        assert not db.in_transaction()
    async with sessions() as db:
        assert (
            await db.execute(select(User.__table__).order_by(User.id))
        ).all() == before


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["password", "deactivate"])
async def test_crud_credential_postgresql_retired_version_rolls_back(
    pg_wallets, monkeypatch, kind
):
    from app.core.token_version import MAX_TOKEN_VERSION

    sessions, _, _ = pg_wallets
    monkeypatch.setattr(crud, "get_password_hash", lambda value: "worker-hash179")
    async with sessions() as db:
        row = await db.scalar(select(User).order_by(User.id).limit(1))
        row.token_version = MAX_TOKEN_VERSION
        await db.commit()
        before = (await db.execute(select(User.__table__).order_by(User.id))).all()
        with pytest.raises(HTTPException) as rejected:
            await (
                crud.user.update_password(db, row, PASSWORD)
                if kind == "password"
                else crud.user.deactivate(db, row)
            )
        assert rejected.value.status_code == 409 and not db.in_transaction()
    async with sessions() as db:
        assert (
            await db.execute(select(User.__table__).order_by(User.id))
        ).all() == before
