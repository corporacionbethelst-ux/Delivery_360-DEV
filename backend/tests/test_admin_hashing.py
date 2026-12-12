"""HTTP worker progress, unchanged contracts and rollback across all three sites."""

import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text

from app.core.security import (
    create_access_token,
    get_current_active_user,
    verify_password,
)
from app.models.user import User, UserRole
from app.models.rider import Rider, RiderStatus
from tests.admin_hash_probe import PASSWORD, admin_hash_probe  # noqa: F401
from tests.test_user_preconditions import accounts  # noqa: F401
from tests.test_fleet_assignment import fleet  # noqa: F401
from tests.test_document_uploads import submissions  # noqa: F401
from tests.test_private_documents import documents  # noqa: F401


@pytest.fixture
async def admin_accounts(accounts):
    client, db, actor, target, _ = accounts
    db.autoflush = False
    user = await db.get(User, target)
    user.reset_token = "original-reset-digest"
    await db.commit()

    @client._transport.app.get("/__admin_loop_progress")
    async def progress():
        return {"alive": True}

    return client, db, actor, target


async def snapshot(db):
    return [
        (await db.execute(text(f"SELECT * FROM {table} ORDER BY id"))).all()
        for table in ["users", "riders", "vehicles", "rider_documents", "audit_logs"]
    ]


def payload():
    return dict(
        email=" Admin170@Example.Com ",
        password=PASSWORD,
        first_name="New",
        last_name="Admin account",
        role="OPERADOR",
        phone="+584121700000",
        vehicle_type="MOTO",
        vehicle_ownership_type="PROPIO",
        vehicle_plate="NEW170",
    )


async def request(fixture, kind):
    client, _, _, target = fixture
    if kind == "password":
        return await client.patch(
            f"/api/v1/users/{target}/password", json={"password": PASSWORD}
        )
    return await client.post(
        "/api/v1/users" if kind == "user" else "/api/v1/riders", json=payload()
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["user", "rider", "password"])
async def test_admin_hashing_progress_and_response_contract(
    admin_accounts, admin_hash_probe, kind
):
    client, db, _, target = admin_accounts
    old_token = create_access_token(target)
    async with admin_hash_probe.checkpoint.run(request(admin_accounts, kind)) as task:
        assert (await client.get("/__admin_loop_progress")).json() == {"alive": True}
        assert not task.done()
    response = task.result()
    assert response.status_code == (200 if kind == "password" else 201), response.text
    assert len(admin_hash_probe.calls) == 1 and admin_hash_probe.stopped.is_set()
    user = await db.scalar(
        select(User).where(
            User.id == target
            if kind == "password"
            else User.email == "admin170@example.com"
        )
    )
    assert verify_password(PASSWORD, user.hashed_password)
    if kind == "password":
        assert response.json()["message"] == "Contraseña actualizada"
        assert user.token_version == 1 and user.reset_token is None
        with pytest.raises(HTTPException) as error:
            await get_current_active_user(token=old_token, db=db)
        assert error.value.status_code == 401
    elif kind == "rider":
        rider = await db.scalar(select(Rider).where(Rider.user_id == user.id))
        assert (
            user.role == UserRole.REPARTIDOR and rider.status == RiderStatus.PENDIENTE
        )
        assert response.json()["user_id"] == str(user.id)
    else:
        assert (
            response.json()["email"] == "admin170@example.com"
            and user.token_version == 0
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["user", "rider", "password"])
async def test_admin_worker_failure_writes_nothing(
    admin_accounts, admin_hash_probe, kind
):
    before = await snapshot(admin_accounts[1])
    admin_hash_probe.failure = True
    with pytest.raises(RuntimeError, match="injected administrative hash failure"):
        async with admin_hash_probe.checkpoint.run(request(admin_accounts, kind)):
            pass
    assert await snapshot(admin_accounts[1]) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["user", "rider", "password"])
async def test_cancelled_admin_worker_has_no_partial_rows(
    admin_accounts, admin_hash_probe, kind
):
    before = await snapshot(admin_accounts[1])
    with pytest.raises(asyncio.CancelledError):
        async with admin_hash_probe.checkpoint.run(
            request(admin_accounts, kind)
        ) as task:
            task.cancel()
    async with asyncio.timeout(30):
        assert await asyncio.to_thread(admin_hash_probe.stopped.wait, 30)
    await admin_accounts[1].rollback()
    assert await snapshot(admin_accounts[1]) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["user", "rider"])
async def test_email_conflict_rejects_before_bcrypt(
    admin_accounts, admin_hash_probe, kind
):
    client, db, actor, _ = admin_accounts
    data = payload()
    data["email"] = (await db.get(User, actor)).email
    before = await snapshot(db)
    response = await client.post(
        "/api/v1/users" if kind == "user" else "/api/v1/riders", json=data
    )
    assert response.status_code == 409 and not admin_hash_probe.calls
    assert await snapshot(db) == before


@pytest.mark.asyncio
async def test_admin_self_password_keeps_captured_epoch_and_revokes(
    admin_accounts, admin_hash_probe
):
    client, db, actor, _ = admin_accounts
    async with admin_hash_probe.checkpoint.run(
        client.patch(f"/api/v1/users/{actor}/password", json={"password": PASSWORD})
    ) as task:
        pass
    assert task.result().status_code == 200
    assert (await db.get(User, actor)).token_version == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["user", "rider", "password"])
async def test_admin_commit_failure_rolls_back_all(
    admin_accounts, admin_hash_probe, kind, monkeypatch
):
    before = await snapshot(admin_accounts[1])

    async def failure():
        raise RuntimeError("injected commit failure")

    monkeypatch.setattr(admin_accounts[1], "commit", failure)
    with pytest.raises(RuntimeError, match="injected commit failure"):
        async with admin_hash_probe.checkpoint.run(request(admin_accounts, kind)):
            pass
    assert await snapshot(admin_accounts[1]) == before
