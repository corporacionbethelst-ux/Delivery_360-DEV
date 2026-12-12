"""Actual worker dispatch, account/file atomicity and credential compatibility."""

import asyncio
from datetime import timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text

from app.core.security import (
    create_access_token,
    get_current_active_user,
    verify_password,
)
from app.models.user import User, UserRole, utc_now_naive
from app.models.rider import Rider, RiderStatus
from app.models.rider_document import RiderDocument, DocumentStatus
from app.schemas.user import UserCreate, UserUpdate
from app.services.user_service import UserService
from tests.account_hash_probe import PASSWORD, HashFailure, hash_probe  # noqa: F401
from tests.test_document_uploads import submissions  # noqa: F401
from tests.test_private_documents import documents  # noqa: F401


@pytest.fixture
async def hashing_db(submissions):
    client, db, context = submissions
    uid = context["current"][0].id
    user = await db.get(User, uid)
    user.role = UserRole.REPARTIDOR
    user.reset_token = "original-reset-digest"
    user.reset_token_expires = utc_now_naive() + timedelta(hours=1)
    await db.commit()

    @client._transport.app.get("/__test_loop_progress")
    async def progress():
        return {"alive": True}

    return client, db, context, uid


async def snapshot(db, root):
    rows = [
        tuple(
            (
                await db.execute(
                    text("SELECT * FROM riders ORDER BY id")
                    if model is Rider
                    else select(model.__table__).order_by(model.id)
                )
            ).all()
        )
        for model in (User, Rider, RiderDocument)
    ]
    files = {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }
    return rows, files


async def act(fixture, kind):
    client, db, _, uid = fixture
    if kind == "public":
        files = {
            name: ("document.pdf", b"%PDF-1.4 account hash", "application/pdf")
            for name in (
                "license_file",
                "id_card_file",
                "vehicle_registration_file",
                "insurance_file",
            )
        }
        return await client.post(
            "/api/v1/auth/register-rider",
            data=dict(
                email=" Public168@Example.Com ",
                password=PASSWORD,
                first_name="Ana",
                last_name="Pérez",
            ),
            files=files,
        )
    if kind == "create":
        return await UserService().create_user(
            db,
            UserCreate(
                email="Adapter168@Example.Com",
                password=PASSWORD,
                first_name="Ana",
                last_name="Pérez",
                role="OPERADOR",
            ),
            1,
        )
    return await UserService().update_user(
        db,
        uid,
        UserUpdate(
            email="edited168@example.com", first_name="Edited", password=PASSWORD
        ),
        1,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["public", "create", "update"])
async def test_worker_hash_keeps_loop_responsive_and_persists_compatible_credentials(
    hashing_db, hash_probe, kind
):
    client, db, ctx, uid = hashing_db
    before, original_files = await snapshot(db, ctx["root"])
    old_token = create_access_token(uid)
    async with hash_probe.checkpoint.run(act(hashing_db, kind)) as pending:
        assert not pending.done()
        assert (await client.get("/__test_loop_progress")).json() == {"alive": True}
    result = pending.result()
    assert len(hash_probe.calls) == 1 and hash_probe.stopped.is_set()
    if kind == "public":
        assert result.status_code == 201
        user = await db.scalar(
            select(User).where(User.email == "public168@example.com")
        )
        rider = (
            await db.execute(
                select(Rider.id, Rider.status, Rider.is_online).where(
                    Rider.user_id == user.id
                )
            )
        ).one()
        assert (
            user.role == UserRole.REPARTIDOR
            and rider.status == RiderStatus.PENDIENTE
            and not rider.is_online
        )
        documents = (
            await db.scalars(
                select(RiderDocument).where(RiderDocument.rider_id == rider.id)
            )
        ).all()
        assert len(documents) == 4 and all(
            d.status == DocumentStatus.PENDIENTE for d in documents
        )
        after, files = await snapshot(db, ctx["root"])
        assert [len(rows) for rows in after] == [
            len(before[0]) + 1,
            len(before[1]) + 1,
            len(before[2]) + 4,
        ]
        assert len(files) == len(original_files) + 4
    else:
        user = result
        assert user.role == (
            UserRole.OPERADOR if kind == "create" else UserRole.REPARTIDOR
        )
        after, files = await snapshot(db, ctx["root"])
        assert after[1:] == before[1:] and files == original_files
        if kind == "update":
            assert (
                user.token_version == 1
                and user.reset_token is None
                and user.reset_token_expires is None
            )
            with pytest.raises(HTTPException) as rejected:
                await get_current_active_user(token=old_token, db=db)
            assert rejected.value.status_code == 401
        else:
            assert user.token_version == 0
    assert user.hashed_password == hash_probe.hashed
    assert await asyncio.to_thread(verify_password, PASSWORD, user.hashed_password)
    assert not await asyncio.to_thread(
        verify_password, "different-password", user.hashed_password
    )
    assert all(files[name] == value for name, value in original_files.items())


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["public", "create", "update"])
async def test_worker_hash_failure_preserves_accounts_files_and_credentials(
    hashing_db, hash_probe, kind
):
    _, db, ctx, _ = hashing_db
    before = await snapshot(db, ctx["root"])
    hash_probe.failure = True
    if kind == "public":
        async with hash_probe.checkpoint.run(act(hashing_db, kind)) as pending:
            pass
        # The document batch retains its existing safe HTTP error mapping.
        # The SQL transaction and new files must still be absent.
        assert pending.result().status_code == 503 and not db.in_transaction()
    else:
        with pytest.raises(HashFailure, match="injected hash failure"):
            async with hash_probe.checkpoint.run(act(hashing_db, kind)):
                pass
    assert await snapshot(db, ctx["root"]) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["public", "create"])
async def test_existing_email_is_rejected_before_worker_hash(
    hashing_db, hash_probe, kind
):
    client, db, ctx, uid = hashing_db
    target = "public168@example.com" if kind == "public" else "adapter168@example.com"
    user = await db.get(User, uid)
    user.email = target
    await db.commit()
    before = await snapshot(db, ctx["root"])
    if kind == "public":
        assert (await act(hashing_db, kind)).status_code == 409
    else:
        with pytest.raises(HTTPException) as error:
            await act(hashing_db, kind)
        assert error.value.status_code == 409
    assert not hash_probe.calls and await snapshot(db, ctx["root"]) == before


@pytest.mark.asyncio
async def test_metadata_edit_does_not_calculate_or_revoke_password(
    hashing_db, hash_probe
):
    _, db, ctx, uid = hashing_db
    old = await db.get(User, uid)
    credential = (
        old.hashed_password,
        old.token_version,
        old.reset_token,
        old.reset_token_expires,
    )
    result = await UserService().update_user(
        db, uid, UserUpdate(phone="+584121680001"), 1
    )
    assert not hash_probe.calls and result.phone == "+584121680001"
    assert (
        result.hashed_password,
        result.token_version,
        result.reset_token,
        result.reset_token_expires,
    ) == credential


@pytest.mark.asyncio
async def test_invalid_registration_documents_are_rejected_before_hash(
    hashing_db, hash_probe
):
    client, db, ctx, _ = hashing_db
    before = await snapshot(db, ctx["root"])
    files = {
        name: ("document.pdf", b"not a PDF", "application/pdf")
        for name in (
            "license_file",
            "id_card_file",
            "vehicle_registration_file",
            "insurance_file",
        )
    }
    response = await client.post(
        "/api/v1/auth/register-rider",
        data=dict(
            email="invalid168@example.com",
            password=PASSWORD,
            first_name="Ana",
            last_name="Pérez",
        ),
        files=files,
    )
    assert response.status_code == 415 and not hash_probe.calls
    assert await snapshot(db, ctx["root"]) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["public", "create", "update"])
async def test_cancellation_during_worker_hash_rolls_back_before_resources_close(
    hashing_db, hash_probe, kind
):
    _, db, ctx, _ = hashing_db
    before = await snapshot(db, ctx["root"])
    with pytest.raises(asyncio.CancelledError):
        async with hash_probe.checkpoint.run(act(hashing_db, kind)) as pending:
            pending.cancel()
    async with asyncio.timeout(30):
        await hash_probe.stopped.wait()
    assert await snapshot(db, ctx["root"]) == before
