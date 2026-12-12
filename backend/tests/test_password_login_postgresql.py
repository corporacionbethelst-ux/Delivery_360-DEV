"""Independent PostgreSQL sessions revoke credentials during real verification."""

from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete, select, update

from app.api.v1 import auth
from app.core.security import create_access_token, decode_token, get_current_active_user
from app.models.user import User, UserRole
from app.schemas.auth import LoginRequest
from app.services import auth_service as compatible
from app.services.auth_service import AuthService
from tests.login_password_probe import PASSWORD, login_probe  # noqa: F401
from tests.test_wallet_postgresql import pg_wallets  # noqa: F401

PREVIOUS_LOGIN = datetime(2026, 12, 1, 10, 0)


@pytest.fixture
async def pg_login(pg_wallets, login_probe):
    sessions, _, _ = pg_wallets
    async with sessions() as db:
        original = (await db.execute(select(User.__table__).order_by(User.id))).all()
        user = User(
            email="login169@example.com",
            hashed_password=login_probe.hashed,
            first_name="Login",
            last_name="Test",
            role=UserRole.OPERADOR,
            is_active=True,
            last_login=PREVIOUS_LOGIN,
        )
        db.add(user)
        await db.commit()
        uid = user.id
    yield SimpleNamespace(sessions=sessions, uid=uid, email=user.email)
    async with sessions() as db:
        assert (
            await db.execute(
                select(User.__table__).where(User.id != uid).order_by(User.id)
            )
        ).all() == original


async def invoke(db, fixture, entry):
    try:
        if entry == "api":
            return await auth.login(
                OAuth2PasswordRequestForm(username=fixture.email, password=PASSWORD), db
            )
        return await AuthService().login(
            db, LoginRequest(email=fixture.email, password=PASSWORD)
        )
    except HTTPException as error:
        return error


def pair(result, entry):
    return (result.access_token, result.refresh_token) if entry == "api" else result[:2]


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
@pytest.mark.parametrize(
    "change", ["password", "epoch", "email", "role", "inactive", "deleted"]
)
async def test_changed_credentials_during_worker_cannot_login_or_update_timestamp(
    pg_login, login_probe, entry, change
):
    f = pg_login

    async def attempt():
        async with f.sessions() as db:
            return await invoke(db, f, entry)

    async with login_probe.checkpoint.run(attempt()) as pending:
        async with f.sessions() as writer:
            if change == "deleted":
                await writer.execute(delete(User).where(User.id == f.uid))
            else:
                values = {
                    "password": {"hashed_password": "changed-during-verification"},
                    "epoch": {"token_version": 1},
                    "email": {"email": "changed169@example.com"},
                    "role": {"role": UserRole.AUDITOR},
                    "inactive": {"is_active": False},
                }[change]
                await writer.execute(
                    update(User).where(User.id == f.uid).values(**values)
                )
            await writer.commit()
    rejected = pending.result()
    assert isinstance(rejected, HTTPException) and rejected.status_code == (
        400 if entry == "api" else 401
    )
    assert (
        rejected.detail == "Email o contraseña incorrectos"
        and len(login_probe.calls) == 1
    )
    async with f.sessions() as db:
        user = await db.get(User, f.uid)
        assert (
            user is None if change == "deleted" else user.last_login == PREVIOUS_LOGIN
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_preloaded_identity_cannot_validate_a_replaced_password(
    pg_login, login_probe, entry
):
    f = pg_login
    async with f.sessions() as reader:
        cached = await reader.get(User, f.uid)
        async with f.sessions() as writer:
            await writer.execute(
                update(User)
                .where(User.id == f.uid)
                .values(hashed_password="replaced-before-lookup")
            )
            await writer.commit()
        assert cached.hashed_password == login_probe.hashed
        async with login_probe.checkpoint.run(invoke(reader, f, entry)) as pending:
            pass
        assert isinstance(pending.result(), HTTPException)
        assert pending.result().status_code == (400 if entry == "api" else 401)
    async with f.sessions() as db:
        assert (await db.get(User, f.uid)).last_login == PREVIOUS_LOGIN


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_late_epoch_change_cannot_bless_the_verified_old_password(
    pg_login, login_probe, entry, monkeypatch
):
    f = pg_login
    real_policy = auth.ensure_session_allowed

    async def policy(db, user):
        await real_policy(db, user)
        async with f.sessions() as writer:
            await writer.execute(
                update(User).where(User.id == f.uid).values(token_version=1)
            )
            await writer.commit()
        await db.refresh(user)
        assert user.token_version == 1

    monkeypatch.setattr(
        auth if entry == "api" else compatible, "ensure_session_allowed", policy
    )

    async def attempt():
        async with f.sessions() as db:
            return await invoke(db, f, entry)

    async with login_probe.checkpoint.run(attempt()) as pending:
        pass
    tokens = pair(pending.result(), entry)
    assert all(decode_token(t)["ver"] == 0 for t in tokens)
    async with f.sessions() as db:
        with pytest.raises(HTTPException) as denied:
            await get_current_active_user(token=tokens[0], db=db)
        assert denied.value.status_code == 401
        assert (
            await get_current_active_user(
                token=create_access_token(f.uid, token_version=1), db=db
            )
        ).id == f.uid


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_nonsecurity_profile_edit_during_verification_still_allows_login(
    pg_login, login_probe, entry
):
    f = pg_login

    async def attempt():
        async with f.sessions() as db:
            return await invoke(db, f, entry)

    async with login_probe.checkpoint.run(attempt()) as pending:
        async with f.sessions() as writer:
            await writer.execute(
                update(User).where(User.id == f.uid).values(first_name="Updated")
            )
            await writer.commit()
    result = pending.result()
    assert all(decode_token(t)["ver"] == 0 for t in pair(result, entry))
    assert (
        result.full_name == "Updated Test"
        if entry == "api"
        else result[2].first_name == "Updated"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_pending_profile_created_while_verifying_is_not_flushed_or_erased(
    pg_login, login_probe, entry
):
    f = pg_login
    async with f.sessions() as reader:
        cached = await reader.get(User, f.uid)
        async with login_probe.checkpoint.run(invoke(reader, f, entry)) as pending:
            cached.first_name = "Uncommitted during verification"
        assert (
            cached.first_name == "Uncommitted during verification"
            and reader.in_transaction()
        )
        assert isinstance(pending.result(), HTTPException)
        assert pending.result().status_code == (400 if entry == "api" else 401)
        async with f.sessions() as observer:
            original = await observer.get(User, f.uid)
            assert (
                original.first_name == "Login" and original.last_login == PREVIOUS_LOGIN
            )
        await reader.rollback()
