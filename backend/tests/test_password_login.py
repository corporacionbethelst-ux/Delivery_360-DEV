"""Real worker verification, HTTP compatibility and write-free rejected logins."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from app.api.v1 import auth
from app.core.database import get_db
from app.core.security import decode_token
from app.models.user import User, UserRole
from app.models.rider import Rider, RiderStatus
from app.schemas.auth import LoginRequest
from app.services.auth_service import AuthService
from starlette.concurrency import run_in_threadpool
from tests.login_password_probe import PASSWORD, login_probe  # noqa: F401
from tests.test_private_documents import documents  # noqa: F401


@pytest.fixture
async def login_db(documents, login_probe):
    _, db, doc, current, _, _, _ = documents
    # Match the production session contract, including caller-owned pending data.
    db.autoflush = False
    uid = current[0].id
    user = await db.get(User, uid)
    user.email = "login169@example.com"
    user.role = UserRole.OPERADOR
    user.hashed_password = login_probe.hashed
    await db.commit()
    app = FastAPI()
    app.include_router(auth.router, prefix="/api/v1")

    async def database():
        try:
            yield db
        finally:
            await db.rollback()

    app.dependency_overrides[get_db] = database

    @app.get("/__test_loop_progress")
    async def progress():
        return {"alive": True}

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield SimpleNamespace(
            client=client, db=db, uid=uid, rid=doc.rider_id, email=user.email
        )


async def attempt(f, entry, password=PASSWORD):
    if entry == "api":
        return await f.client.post(
            "/api/v1/auth/login", data={"username": f.email, "password": password}
        )
    try:
        return await AuthService().login(
            f.db, LoginRequest(email=f.email, password=password)
        )
    except HTTPException as error:
        return error


async def rows(f):
    return (await f.db.execute(select(User.__table__).order_by(User.id))).all()


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_real_verification_worker_allows_another_request_and_keeps_token_contract(
    login_db, login_probe, entry
):
    f = login_db
    async with login_probe.checkpoint.run(attempt(f, entry)) as pending:
        assert not pending.done()
        assert (await f.client.get("/__test_loop_progress")).json() == {"alive": True}
    result = pending.result()
    if entry == "api":
        assert result.status_code == 200
        body = result.json()
        assert body["token_type"] == "bearer" and body["user_id"] == str(f.uid)
        assert body["role"] == "OPERADOR" and body["email"] == f.email
        tokens = body["access_token"], body["refresh_token"]
    else:
        tokens = result[:2]
        assert result[2].id == f.uid
    assert len(login_probe.calls) == 1 and login_probe.stopped.is_set()
    assert [decode_token(t)["type"] for t in tokens] == ["access", "refresh"]
    assert all(decode_token(t)["ver"] == 0 for t in tokens)
    user = await f.db.get(User, f.uid)
    assert (user.last_login is not None) == (entry == "api")


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_wrong_password_keeps_generic_error_and_does_not_update_login(
    login_db, login_probe, entry
):
    before = await rows(login_db)
    async with login_probe.checkpoint.run(
        attempt(login_db, entry, "wrong-password")
    ) as pending:
        pass
    result = pending.result()
    assert result.status_code == (400 if entry == "api" else 401)
    assert (
        result.json()["detail"] if entry == "api" else result.detail
    ) == "Email o contraseña incorrectos"
    if entry == "facade":
        assert result.headers == {"WWW-Authenticate": "Bearer"}
    assert await rows(login_db) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_verification_error_cannot_update_account_or_login(
    login_db, login_probe, entry
):
    before = await rows(login_db)
    login_probe.failure = True
    with pytest.raises(RuntimeError, match="injected verification failure"):
        async with login_probe.checkpoint.run(attempt(login_db, entry)):
            pass
    assert await rows(login_db) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_cancelled_verification_leaves_no_login_write(
    login_db, login_probe, entry
):
    before = await rows(login_db)
    with pytest.raises(asyncio.CancelledError):
        async with login_probe.checkpoint.run(attempt(login_db, entry)) as pending:
            pending.cancel()
    async with asyncio.timeout(30):
        assert await asyncio.to_thread(login_probe.stopped.wait, 30)
    assert await rows(login_db) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_unknown_account_is_rejected_without_verification(
    login_db, login_probe, entry
):
    before = await rows(login_db)
    login_db.email = "missing169@example.com"
    result = await attempt(login_db, entry)
    assert result.status_code == (400 if entry == "api" else 401)
    assert not login_probe.calls and await rows(login_db) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [{"is_active": False}, {"role": None}])
async def test_public_ineligible_account_is_rejected_before_verification(
    login_db, login_probe, change
):
    user = await login_db.db.get(User, login_db.uid)
    for name, value in change.items():
        setattr(user, name, value)
    await login_db.db.commit()
    before = await rows(login_db)
    result = await attempt(login_db, "api")
    assert result.status_code == 400 and not login_probe.calls
    assert await rows(login_db) == before


@pytest.mark.asyncio
async def test_facade_preserves_inactive_account_policy(login_db, login_probe):
    user = await login_db.db.get(User, login_db.uid)
    user.is_active = False
    await login_db.db.commit()
    before = await rows(login_db)
    async with login_probe.checkpoint.run(attempt(login_db, "facade")) as pending:
        pass
    assert (
        pending.result().status_code == 401
        and pending.result().detail == "Cuenta no disponible"
    )
    assert await rows(login_db) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_pending_rider_remains_forbidden_after_worker_verification(
    login_db, login_probe, entry
):
    user = await login_db.db.get(User, login_db.uid)
    user.role = UserRole.REPARTIDOR
    await login_db.db.execute(
        update(Rider)
        .where(Rider.id == login_db.rid)
        .values(status=RiderStatus.PENDIENTE)
    )
    await login_db.db.commit()
    before = await rows(login_db)
    async with login_probe.checkpoint.run(attempt(login_db, entry)) as pending:
        pass
    assert pending.result().status_code == 403 and await rows(login_db) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_login_does_not_discard_callers_uncommitted_profile(
    login_db, login_probe, entry
):
    f = login_db
    user = await f.db.get(User, f.uid)
    user.first_name = "Uncommitted profile"

    async def direct():
        try:
            if entry == "api":
                return await auth.login(
                    OAuth2PasswordRequestForm(username=f.email, password=PASSWORD), f.db
                )
            return await AuthService().login(
                f.db, LoginRequest(email=f.email, password=PASSWORD)
            )
        except HTTPException as error:
            return error

    async with login_probe.checkpoint.run(direct()) as pending:
        pass
    assert user.first_name == "Uncommitted profile" and f.db.in_transaction()
    assert isinstance(pending.result(), HTTPException)
    assert pending.result().status_code == (400 if entry == "api" else 401)


def test_worker_completion_survives_distinct_fixture_and_request_loops():
    fixture_loop = asyncio.new_event_loop()
    request_loop = asyncio.new_event_loop()
    patch = pytest.MonkeyPatch()
    fixture = login_probe.__wrapped__(patch)
    try:
        probe = fixture_loop.run_until_complete(anext(fixture))

        async def request():
            async with probe.checkpoint.run(
                run_in_threadpool(auth.verify_password, PASSWORD, probe.hashed)
            ) as pending:
                assert not pending.done()
            assert pending.result() is True
            assert probe.stopped.is_set()

        request_loop.run_until_complete(request())
    finally:
        try:
            fixture_loop.run_until_complete(fixture.aclose())
        finally:
            patch.undo()
            for loop in (request_loop, fixture_loop):
                loop.run_until_complete(loop.shutdown_asyncgens())
                loop.run_until_complete(loop.shutdown_default_executor())
                loop.close()
