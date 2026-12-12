"""Hash offloading preserves native email/row locks and transaction rollback."""

import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select, text

from app.models.user import User, UserRole
from app.schemas.user import UserCreate, UserUpdate
from app.services.token_revocation import revoke_user_tokens
from app.services.user_service import UserService
from tests.account_hash_probe import PASSWORD, hash_probe  # noqa: F401
from tests.test_wallet_postgresql import pg_wallets  # noqa: F401


async def blocked_by(sessions, waiter, owner):
    # The caller's common deadline covers readiness and the real lock wait.
    async with sessions() as db:
        while not await db.scalar(
            text("SELECT :owner = ANY(pg_blocking_pids(:waiter))"),
            {"owner": owner, "waiter": waiter},
        ):
            await asyncio.sleep(0.01)


def payload():
    return UserCreate(
        email="Hash168@Example.Com",
        password=PASSWORD,
        first_name="Ana",
        last_name="Pérez",
        role="OPERADOR",
    )


@pytest.mark.asyncio
async def test_email_claim_stays_locked_while_hash_runs_in_worker(
    pg_wallets, hash_probe
):
    sessions, _, _ = pg_wallets
    owner_pid = []
    entered = asyncio.Queue()

    async def owner():
        async with sessions() as db:
            owner_pid.append(await db.scalar(select(func.pg_backend_pid())))
            return await UserService().create_user(db, payload(), 1)

    async def competitor():
        async with sessions() as db:
            await entered.put(await db.scalar(select(func.pg_backend_pid())))
            with pytest.raises(HTTPException) as conflict:
                await UserService().create_user(db, payload(), 1)
            return conflict.value.status_code

    async with asyncio.timeout(30):
        async with asyncio.TaskGroup() as group:
            async with hash_probe.checkpoint.run(owner()) as pending:
                other = group.create_task(competitor())
                await blocked_by(sessions, await entered.get(), owner_pid[0])
                assert not pending.done() and not other.done()
    assert other.result() == 409 and len(hash_probe.calls) == 1
    async with sessions() as db:
        rows = (
            await db.scalars(select(User).where(User.email == "hash168@example.com"))
        ).all()
        assert len(rows) == 1 and rows[0].id == pending.result().id
        assert (
            rows[0].hashed_password == hash_probe.hashed and rows[0].token_version == 0
        )


@pytest.mark.asyncio
async def test_target_row_stays_locked_and_later_revocation_keeps_both_increments(
    pg_wallets, hash_probe
):
    sessions, _, _ = pg_wallets
    async with sessions() as db:
        uid = await db.scalar(select(User.id).order_by(User.id).limit(1))
        user = await db.get(User, uid)
        user.role = UserRole.OPERADOR
        user.reset_token = "original-reset-digest"
        await db.commit()
    owner_pid = []
    entered = asyncio.Queue()

    async def owner():
        async with sessions() as db:
            owner_pid.append(await db.scalar(select(func.pg_backend_pid())))
            return await UserService().update_user(
                db, uid, UserUpdate(password=PASSWORD), 1
            )

    async def competitor():
        async with sessions() as db:
            await entered.put(await db.scalar(select(func.pg_backend_pid())))
            version = await revoke_user_tokens(db, uid)
            await db.commit()
            return version

    async with asyncio.timeout(30):
        async with asyncio.TaskGroup() as group:
            async with hash_probe.checkpoint.run(owner()) as pending:
                other = group.create_task(competitor())
                await blocked_by(sessions, await entered.get(), owner_pid[0])
                assert not pending.done() and not other.done()
    assert other.result() == 2 and len(hash_probe.calls) == 1
    async with sessions() as db:
        row = await db.get(User, uid)
        assert row.token_version == 2 and row.hashed_password == hash_probe.hashed
        assert row.reset_token is None and row.reset_token_expires is None


@pytest.mark.asyncio
async def test_revocation_failure_rolls_back_hash_email_and_security_fields(
    pg_wallets, hash_probe, monkeypatch
):
    sessions, _, _ = pg_wallets
    async with sessions() as db:
        uid = await db.scalar(select(User.id).order_by(User.id).limit(1))
        before = (await db.execute(select(User.__table__).order_by(User.id))).all()

    async def broken(*args):
        raise RuntimeError("injected revocation failure")

    monkeypatch.setattr("app.services.user_service.revoke_user_tokens", broken)

    async def owner():
        async with sessions() as db:
            return await UserService().update_user(
                db,
                uid,
                UserUpdate(
                    email="edited168@example.com",
                    password=PASSWORD,
                    first_name="Changed",
                ),
                1,
            )

    with pytest.raises(RuntimeError, match="injected revocation failure"):
        async with hash_probe.checkpoint.run(owner()):
            pass
    async with sessions() as db:
        assert (
            await db.execute(select(User.__table__).order_by(User.id))
        ).all() == before
