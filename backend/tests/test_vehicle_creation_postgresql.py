"""Real PostgreSQL migration, HTTP recovery, serialisation and rollback."""

import asyncio
import importlib.util
from pathlib import Path
from uuid import UUID, uuid4
from datetime import datetime
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException, Response
from sqlalchemy import select, func, update, delete, text
from sqlalchemy.exc import DBAPIError
from app.api.v1 import vehicles as api
from app.core.security import create_access_token
from app.models.user import User, UserRole
from app.models.vehicle import Vehicle
from app.models.audit_log import AuditLog
from app.models.vehicle_creation import VehicleCreation
from app.schemas.vehicle_creation import VehicleCreationPayload
from app.services import vehicle_creation
from tests.test_delivery_financial_postgresql import payment_db  # noqa:F401


def data(**changes):
    return (
        dict(
            plate="V241" + uuid4().hex[:8].upper(),
            type="MOTO",
            model="Model",
            color="Blue",
            year=2026,
        )
        | changes
    )


def migration():
    spec = importlib.util.spec_from_file_location(
        "vehicle_creation_migration",
        Path(__file__).parents[1] / "alembic/versions/20261225_vehicle_creation.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
async def pg_vehicle_creation(payment_db):
    client, sessions, ids = payment_db
    async with sessions() as db:
        count = await db.scalar(select(func.count()).select_from(Vehicle))
        conn = await db.connection()
        await conn.run_sync(lambda c: AuditLog.__table__.create(c, checkfirst=True))

        def apply(sync):
            with Operations.context(MigrationContext.configure(sync)):
                migration().upgrade()

        await conn.run_sync(apply)
        other = User(
            email="vehicle-other@example.test",
            hashed_password="unused",
            first_name="Other",
            last_name="Manager",
            role=UserRole.GERENTE,
            is_active=True,
        )
        db.add(other)
        await db.commit()
        ids["other"] = other.id
        assert await db.scalar(select(func.count()).select_from(Vehicle)) == count
    return client, sessions, ids


def headers(actor, key=None):
    return {"Authorization": "Bearer " + create_access_token(actor)} | (
        {"Idempotency-Key": str(key)} if key else {}
    )


@pytest.mark.asyncio
async def test_http_recovery_private_ownership_and_single_audit(pg_vehicle_creation):
    client, sessions, ids = pg_vehicle_creation
    key = uuid4()
    payload = data()
    h = headers(ids["staff"], key)
    one = client.post("/api/v1/vehicles/creation", headers=h, json=payload)
    assert one.status_code == 201, one.text
    original = one.json()
    assert (
        original["current_state_verified"] is False
        and original["original"]["notes"] is None
    )
    assert (
        client.post("/api/v1/vehicles/creation", headers=h, json=payload).json()
        == original
    )
    got = client.get("/api/v1/vehicles/creation/" + str(key), headers=h)
    assert (
        got.status_code == 200
        and got.json() == original
        and got.headers["cache-control"] == "private, no-store"
    )
    assert (
        client.get(
            "/api/v1/vehicles/creation/" + str(key), headers=headers(ids["other"])
        ).status_code
        == 404
    )
    assert (
        client.get("/api/v1/vehicles/creation/" + str(uuid4()), headers=h).status_code
        == 404
    )
    async with sessions() as db:
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.resource_id == original["vehicle_id"])
            )
            == 1
        )


@pytest.mark.asyncio
async def test_replay_after_edit_and_physical_delete_keeps_original_identity(
    pg_vehicle_creation,
):
    client, sessions, ids = pg_vehicle_creation
    key = uuid4()
    payload = data()
    h = headers(ids["staff"], key)
    original = client.post("/api/v1/vehicles/creation", headers=h, json=payload).json()
    vid = original["vehicle_id"]
    current = client.get("/api/v1/vehicles/" + vid, headers=h).json()
    changed = client.patch(
        "/api/v1/vehicles/" + vid,
        headers=h | {"If-Match": '"' + current["edit_revision"] + '"'},
        json={"notes": "LATER"},
    )
    assert changed.status_code == 200, changed.text
    assert (
        client.get("/api/v1/vehicles/creation/" + str(key), headers=h).json()
        == original
    )
    deleted = client.delete(
        "/api/v1/vehicles/" + vid,
        headers=h | {"If-Match": '"' + changed.json()["edit_revision"] + '"'},
    )
    assert deleted.status_code == 200, deleted.text
    assert (
        client.post("/api/v1/vehicles/creation", headers=h, json=payload).json()
        == original
    )
    async with sessions() as db:
        assert await db.get(Vehicle, UUID(vid)) is None


@pytest.mark.asyncio
async def test_conflicting_content_and_legacy_route_remain_distinct(
    pg_vehicle_creation,
):
    client, _, ids = pg_vehicle_creation
    key = uuid4()
    p = data()
    h = headers(ids["staff"], key)
    assert (
        client.post("/api/v1/vehicles/creation", headers=h, json=p).status_code == 201
    )
    conflict = client.post(
        "/api/v1/vehicles/creation", headers=h, json=p | {"color": "Red"}
    )
    assert (
        conflict.status_code == 409
        and conflict.json()["detail"]["code"] == "VEHICLE_CREATION_KEY_CONFLICT"
    )
    legacy = client.post("/api/v1/vehicles", headers=headers(ids["staff"]), json=data())
    assert legacy.status_code == 201 and "edit_revision" in legacy.json()


@pytest.mark.asyncio
async def test_permissions_required_key_and_unknown_fields(pg_vehicle_creation):
    client, _, ids = pg_vehicle_creation
    assert (
        client.post(
            "/api/v1/vehicles/creation", headers=headers(ids["staff"]), json=data()
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/vehicles/creation",
            headers=headers(ids["owner"], uuid4()),
            json=data(),
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/vehicles/creation/" + str(uuid4()), headers=headers(ids["owner"])
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/vehicles/creation",
            headers=headers(ids["staff"], uuid4()),
            json=data(unknown="ignored?"),
        ).status_code
        == 422
    )


async def invoke(sessions, actor, key, payload):
    async with sessions() as db:
        user = await db.get(User, actor)
        return await api.create_vehicle_receipted(
            VehicleCreationPayload(**payload), Response(), str(key), db, user
        )


@pytest.mark.asyncio
async def test_concurrent_same_key_has_one_vehicle_and_event(pg_vehicle_creation):
    _, sessions, ids = pg_vehicle_creation
    key = uuid4()
    payload = data()
    results = await asyncio.wait_for(
        asyncio.gather(
            invoke(sessions, ids["staff"], key, payload),
            invoke(sessions, ids["staff"], key, payload),
        ),
        10,
    )
    assert results[0] == results[1]
    async with sessions() as db:
        assert (
            await db.scalar(
                select(func.count())
                .select_from(Vehicle)
                .where(Vehicle.plate == payload["plate"])
            )
            == 1
        )
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.resource_id == results[0]["vehicle_id"])
            )
            == 1
        )


@pytest.mark.asyncio
async def test_competing_payloads_with_one_key_cannot_both_commit(pg_vehicle_creation):
    _, sessions, ids = pg_vehicle_creation
    key = uuid4()
    p = data()
    results = await asyncio.wait_for(
        asyncio.gather(
            invoke(sessions, ids["staff"], key, p),
            invoke(sessions, ids["staff"], key, p | {"color": "Red"}),
            return_exceptions=True,
        ),
        10,
    )
    assert sum(isinstance(r, dict) for r in results) == 1
    assert next(r for r in results if isinstance(r, HTTPException)).status_code == 409


@pytest.mark.asyncio
async def test_failed_transaction_does_not_reserve_a_key(pg_vehicle_creation):
    _, sessions, ids = pg_vehicle_creation
    key = uuid4()
    p = data()
    async with sessions() as db:
        with pytest.raises(RuntimeError):
            async with db.begin():
                user = await db.get(User, ids["staff"])

                async def insert():
                    v = Vehicle(id=uuid4(), **p, status="ACTIVO")
                    db.add(v)
                    await db.flush()
                    return v.id

                await vehicle_creation.create(
                    db, user.id, user.token_version, key, p, insert
                )
                raise RuntimeError("force rollback")
    async with sessions() as db:
        assert await db.get(VehicleCreation, (ids["staff"], key)) is None
    assert (await invoke(sessions, ids["staff"], key, p))["original"]["plate"] == p[
        "plate"
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [{"role": UserRole.REPARTIDOR}, {"is_active": False}, {"token_version": 1}],
)
async def test_permissions_changed_before_commit_roll_back_everything(
    pg_vehicle_creation, change
):
    _, sessions, ids = pg_vehicle_creation
    key = uuid4()
    p = data()
    ready = asyncio.Event()
    resume = asyncio.Event()

    async def action():
        async with sessions() as db:
            async with db.begin():
                user = await db.get(User, ids["staff"])
                version = user.token_version

                async def insert():
                    v = Vehicle(id=uuid4(), **p, status="ACTIVO")
                    db.add(v)
                    await db.flush()
                    ready.set()
                    await resume.wait()
                    return v.id

                return await vehicle_creation.create(
                    db, user.id, version, key, p, insert
                )

    task = asyncio.create_task(action())
    await asyncio.wait_for(ready.wait(), 5)
    async with sessions() as other:
        await other.execute(
            update(User).where(User.id == ids["staff"]).values(**change)
        )
        await other.commit()
    resume.set()
    with pytest.raises(HTTPException):
        await asyncio.wait_for(task, 10)
    async with sessions() as db:
        assert await db.get(VehicleCreation, (ids["staff"], key)) is None
        assert (
            await db.scalar(
                select(func.count())
                .select_from(Vehicle)
                .where(Vehicle.plate == p["plate"])
            )
            == 0
        )


@pytest.mark.asyncio
async def test_database_immutability_and_blocked_downgrade(pg_vehicle_creation):
    _, sessions, ids = pg_vehicle_creation
    key = uuid4()
    await invoke(sessions, ids["staff"], key, data())
    for command in [
        update(VehicleCreation).values(payload_sha256="a" * 64),
        delete(VehicleCreation),
        text("TRUNCATE vehicle_creation_receipts"),
    ]:
        async with sessions() as db:
            with pytest.raises(DBAPIError):
                await db.execute(command)
            await db.rollback()
    with pytest.raises(RuntimeError):
        migration().downgrade()
