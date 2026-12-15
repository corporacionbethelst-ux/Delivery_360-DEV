"""Legacy credential adapter: real worker admission and transactional boundaries."""

import asyncio
from datetime import timedelta

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.core import password_work as work
from app.core.password_work import PasswordWork
from app.core.security import (
    create_access_token,
    get_current_active_user,
    verify_password,
)
from app.crud import user as crud
from app.models.user import User, UserRole, utc_now_naive
from app.schemas.user import UserCreate
from tests.account_hash_probe import PASSWORD, HashFailure, hash_probe  # noqa: F401
from tests.test_password_work import occupied


@pytest.fixture
async def crud_hash_probe(hash_probe, monkeypatch):
    from app.services import user_service

    monkeypatch.setattr(crud, "get_password_hash", user_service.get_password_hash)
    return hash_probe


@pytest.fixture
async def credential_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with engine.begin() as connection:
        await connection.run_sync(User.__table__.create)
    sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with sessions() as db:
            row = User(
                email="original179@example.com",
                first_name="Original",
                last_name="Account",
                role=UserRole.OPERADOR,
                hashed_password="original-hash",
                reset_token="original-reset",
                reset_token_expires=utc_now_naive() + timedelta(hours=1),
            )
            db.add(row)
            await db.commit()
            yield db, row
    finally:
        await engine.dispose()


def payload():
    return UserCreate(
        email="New179@Example.Com",
        password=PASSWORD,
        first_name="New",
        last_name="Account",
        role="OPERADOR",
        phone="+584121790000",
        is_active=False,
    )


async def snapshot(db):
    return (await db.execute(select(User.__table__).order_by(User.id))).all()


async def act(db, row, kind):
    if kind == "create":
        return await crud.user.create_with_password(db, payload())
    if kind == "password":
        return await crud.user.update_password(db, row, PASSWORD)
    return await crud.user.deactivate(db, row)


@pytest.mark.parametrize("kind", ["create", "password"])
async def test_crud_credential_work_worker_progress_and_compatible_credentials(
    credential_db, crud_hash_probe, kind
):
    db, row = credential_db
    uid = row.id
    token = create_access_token(uid)
    app = Starlette(
        routes=[Route("/alive", lambda request: JSONResponse({"alive": True}))]
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        async with crud_hash_probe.checkpoint.run(act(db, row, kind)) as pending:
            assert (await client.get("/alive")).json() == {"alive": True}
            assert not pending.done()
    result = pending.result()
    assert len(crud_hash_probe.calls) == 1 and crud_hash_probe.stopped.is_set()
    assert await asyncio.to_thread(verify_password, PASSWORD, result.hashed_password)
    assert not await asyncio.to_thread(
        verify_password, "wrong-password", result.hashed_password
    )
    if kind == "create":
        # Preserve this trusted adapter's historical active-account contract.
        assert result.email == "new179@example.com" and result.is_active
        assert result.role == UserRole.OPERADOR and result.token_version == 0
        assert result.phone == payload().phone and result.first_name == "New"
    else:
        assert result.id == uid and result.token_version == 1
        assert result.reset_token is None and result.reset_token_expires is None
        with pytest.raises(HTTPException) as rejected:
            await get_current_active_user(token=token, db=db)
        assert rejected.value.status_code == 401


@pytest.mark.parametrize("kind", ["create", "password"])
async def test_crud_credential_work_hash_failure_rolls_back(
    credential_db, crud_hash_probe, kind
):
    db, row = credential_db
    before = await snapshot(db)
    crud_hash_probe.failure = True
    with pytest.raises(HashFailure):
        async with crud_hash_probe.checkpoint.run(act(db, row, kind)):
            pass
    assert not db.in_transaction() and await snapshot(db) == before


@pytest.mark.parametrize("kind", ["create", "password"])
async def test_crud_credential_work_cancellation_does_not_commit(
    credential_db, crud_hash_probe, kind
):
    db, row = credential_db
    before = await snapshot(db)
    with pytest.raises(asyncio.CancelledError):
        async with crud_hash_probe.checkpoint.run(act(db, row, kind)) as pending:
            pending.cancel()
    async with asyncio.timeout(30):
        await crud_hash_probe.stopped.wait()
    assert not db.in_transaction() and await snapshot(db) == before


@pytest.mark.parametrize("kind", ["create", "password"])
async def test_crud_credential_work_overload_rejects_without_mutations(
    credential_db, monkeypatch, kind
):
    db, row = credential_db
    before = await snapshot(db)
    pool = PasswordWork(1)
    monkeypatch.setattr(work, "password_work", pool)
    async with occupied(pool):
        with pytest.raises(HTTPException) as rejected:
            await act(db, row, kind)
        assert rejected.value.status_code == 503
        assert rejected.value.headers == {"Retry-After": "2"}
        assert not db.in_transaction() and pool.snapshot()["running"] == 1
        assert await snapshot(db) == before


@pytest.mark.parametrize("kind", ["create", "password", "deactivate"])
@pytest.mark.parametrize("pending", ["target", "other", "new", "deleted"])
async def test_crud_credential_work_preserves_caller_pending_changes(
    credential_db, monkeypatch, kind, pending
):
    from unittest.mock import AsyncMock

    db, row = credential_db
    other = User(
        email="other179@example.com",
        first_name="Other",
        last_name="Account",
        hashed_password="other-hash",
        role=UserRole.OPERADOR,
    )
    db.add(other)
    await db.commit()
    before = await snapshot(db)
    if pending == "target":
        row.first_name = "Unsaved"
    elif pending == "other":
        other.first_name = "Unsaved"
    elif pending == "new":
        db.add(
            User(
                email="pending179@example.com",
                first_name="Pending",
                last_name="Account",
                hashed_password="pending-hash",
                role=UserRole.OPERADOR,
            )
        )
    else:
        await db.delete(other)
    worker = AsyncMock(side_effect=AssertionError("no worker"))
    monkeypatch.setattr(crud, "run_password_work", worker)
    dirty, new, deleted = set(db.dirty), set(db.new), set(db.deleted)
    with pytest.raises(HTTPException) as rejected:
        await act(db, row, kind)
    assert rejected.value.status_code == 409
    worker.assert_not_awaited()
    assert (set(db.dirty), set(db.new), set(db.deleted)) == (dirty, new, deleted)
    assert db.in_transaction() and await snapshot(db) == before
    if pending in {"target", "other"}:
        assert (row if pending == "target" else other).first_name == "Unsaved"
    await db.rollback()


@pytest.mark.parametrize("kind", ["password", "deactivate"])
@pytest.mark.parametrize("state", ["detached", "transient", "foreign_session"])
async def test_crud_credential_work_rejects_unowned_target(credential_db, kind, state):
    db, row = credential_db
    before = await snapshot(db)
    async with async_sessionmaker(db.bind, expire_on_commit=False)() as other_db:
        if state == "detached":
            db.expunge(row)
        elif state == "transient":
            row = User(id=row.id)
        else:
            row = await other_db.get(User, row.id)
        with pytest.raises(HTTPException) as rejected:
            await act(db, row, kind)
        assert rejected.value.status_code == 409
        assert await snapshot(db) == before


async def test_crud_credential_work_duplicate_email_before_hash(
    credential_db, crud_hash_probe
):
    db, row = credential_db
    row.email = "NEW179@EXAMPLE.COM"
    await db.commit()
    before = await snapshot(db)
    with pytest.raises(HTTPException) as rejected:
        await act(db, row, "create")
    assert rejected.value.status_code == 409 and not crud_hash_probe.calls
    assert not db.in_transaction() and await snapshot(db) == before


@pytest.mark.parametrize("kind", ["password", "deactivate"])
async def test_crud_credential_work_revocation_failure_is_atomic(
    credential_db, crud_hash_probe, monkeypatch, kind
):
    db, row = credential_db
    before = await snapshot(db)

    async def broken(*args):
        raise RuntimeError("injected revocation failure")

    monkeypatch.setattr(crud, "revoke_user_tokens", broken)
    with pytest.raises(RuntimeError, match="injected revocation failure"):
        if kind == "password":
            async with crud_hash_probe.checkpoint.run(act(db, row, kind)):
                pass
        else:
            await act(db, row, kind)
    assert not db.in_transaction() and await snapshot(db) == before


async def test_crud_credential_work_deactivation_retires_once_and_survives_reactivation(
    credential_db,
):
    db, row = credential_db
    token = create_access_token(row.id)
    uid = row.id
    result = await act(db, row, "deactivate")
    assert not result.is_active and result.token_version == 1
    result = await act(db, row, "deactivate")
    assert result.token_version == 1 and not result.is_active
    result.is_active = True
    await db.commit()
    with pytest.raises(HTTPException) as rejected:
        await get_current_active_user(token=token, db=db)
    assert rejected.value.status_code == 401
    assert (await db.get(User, uid)).is_active


@pytest.mark.parametrize("kind", ["password", "deactivate"])
async def test_crud_credential_work_expired_target_uses_identity_without_lazy_io(
    credential_db, kind, monkeypatch
):
    from unittest.mock import Mock

    db, row = credential_db
    uid = row.id
    monkeypatch.setattr(crud, "get_password_hash", Mock(return_value="worker-hash"))
    db.expire(row)
    result = await act(db, row, kind)
    assert result.id == uid and result.token_version == 1
    assert result.hashed_password == (
        "worker-hash" if kind == "password" else "original-hash"
    )


@pytest.mark.parametrize(
    "email", ["new179@example.com", "NEW179@EXAMPLE.COM", " New179@Example.Com "]
)
async def test_crud_credential_work_lookup_finds_canonical_creation(
    credential_db, monkeypatch, email
):
    from unittest.mock import Mock

    db, row = credential_db
    monkeypatch.setattr(crud, "get_password_hash", Mock(return_value="worker-hash179"))
    created = await act(db, row, "create")
    before = await snapshot(db)
    found = await crud.user.get_by_email(db, email)
    assert found.id == created.id and await snapshot(db) == before


@pytest.mark.parametrize("email", ["", "missing179@example.com"])
async def test_crud_credential_work_lookup_absence_does_not_write(credential_db, email):
    db, _ = credential_db
    before = await snapshot(db)
    assert await crud.user.get_by_email(db, email) is None
    assert await snapshot(db) == before


async def test_crud_credential_work_lookup_historical_ambiguity_never_selects_identity(
    credential_db,
):
    db, row = credential_db
    row.email = "Ambiguous179@example.com"
    db.add(
        User(
            email="ambiguous179@example.com",
            first_name="Historical",
            last_name="Duplicate",
            hashed_password="historical-hash",
            role=UserRole.CLIENTE,
        )
    )
    await db.commit()
    before = await snapshot(db)
    assert await crud.user.get_by_email(db, "AMBIGUOUS179@example.com") is None
    assert await snapshot(db) == before
