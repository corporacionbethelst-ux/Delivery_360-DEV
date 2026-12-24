"""Real same-key replay, CAS races, revocation and historical original recovery."""

import asyncio, importlib.util
from pathlib import Path
from uuid import uuid4
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from sqlalchemy import select, func, update, delete, text
from sqlalchemy.exc import DBAPIError
from app.models.vehicle import Vehicle
from app.models.user import User, UserRole
from app.models.audit_log import AuditLog
from app.models.vehicle_change import VehicleChange
from app.core.security import create_access_token
from app.core.vehicle_revision import vehicle_edit_revision
from app.services import vehicle_change as service
from tests.test_delivery_financial_postgresql import payment_db  # noqa:F401
from tests.test_vehicle_creation_postgresql import pg_vehicle_creation  # noqa:F401


def migration():
    s = importlib.util.spec_from_file_location(
        "vehicle_changes_test_migration",
        Path(__file__).parents[1] / "alembic/versions/20261226_vehicle_changes.py",
    )
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture
async def changes_db(pg_vehicle_creation):
    client, sessions, ids = pg_vehicle_creation
    async with sessions() as db:
        conn = await db.connection()

        def apply(c):
            with Operations.context(MigrationContext.configure(c)):
                migration().upgrade()

        await conn.run_sync(apply)
        v = Vehicle(
            plate="T270" + uuid4().hex[:8].upper(),
            type="MOTO",
            model="Model",
            color="Blue",
            year=2026,
            notes="Before",
            status="ACTIVO",
        )
        db.add(v)
        await db.flush()
        ids["change_vehicle"] = v.id
        ids["edit_revision"] = vehicle_edit_revision(v)
        await db.commit()
    return client, sessions, ids


def headers(actor, key=None):
    return {"Authorization": "Bearer " + create_access_token(actor)} | (
        {"Idempotency-Key": str(key)} if key is not None else {}
    )


def payload(ids, **changes):
    return dict(
        expected_revision=ids["edit_revision"], changes=changes or {"color": "Red"}
    )


async def invoke(sessions, ids, key, body=None):
    async with sessions() as db:
        async with db.begin():
            return await service.change(
                db, ids["staff"], 0, key, ids["change_vehicle"], body or payload(ids)
            )


@pytest.mark.asyncio
async def test_http_original_private_owner_and_one_audit(changes_db):
    c, s, ids = changes_db
    key = uuid4()
    url = f"/api/v1/vehicles/{ids['change_vehicle']}/changes"
    h = headers(ids["staff"], key)
    one = c.post(url, headers=h, json=payload(ids))
    assert one.status_code == 201, one.text
    r = one.json()
    assert (
        r["original"]["changes"] == {"color": "Red"}
        and r["original"]["before"]["color"] == "Blue"
        and r["original"]["after"]["color"] == "Red"
        and r["current_state_verified"] is False
    )
    assert c.post(url, headers=h, json=payload(ids)).json() == r
    response = c.get(f"/api/v1/vehicles/changes/{key}", headers=h)
    assert (
        response.status_code == 200
        and response.json() == r
        and response.headers["cache-control"] == "private, no-store"
        and {"authorization"}
        <= {v.strip().lower() for v in response.headers["vary"].split(",")}
        <= {"authorization", "origin"}
    )
    assert (
        c.get(
            f"/api/v1/vehicles/changes/{key}", headers=headers(ids["other"])
        ).status_code
        == 404
    )
    async with s() as db:
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.resource_id == str(ids["change_vehicle"]))
            )
            == 1
        )


@pytest.mark.asyncio
async def test_key_conflicts_content_and_vehicle_without_overwrite(changes_db):
    c, s, ids = changes_db
    key = uuid4()
    await invoke(s, ids, key)
    url = f"/api/v1/vehicles/{ids['change_vehicle']}/changes"
    r = c.post(
        url, headers=headers(ids["staff"], key), json=payload(ids, color="Green")
    )
    assert (
        r.status_code == 409
        and r.json()["detail"]["code"] == "VEHICLE_CHANGE_KEY_CONFLICT"
    )
    r = c.post(
        f"/api/v1/vehicles/{uuid4()}/changes",
        headers=headers(ids["staff"], key),
        json=payload(ids),
    )
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_replay_survives_later_edit_and_physical_delete_without_resurrection(
    changes_db,
):
    c, s, ids = changes_db
    key = uuid4()
    r = await invoke(s, ids, key)
    async with s() as db:
        await db.execute(
            update(Vehicle)
            .where(Vehicle.id == ids["change_vehicle"])
            .values(color="Later")
        )
        await db.commit()
    assert await invoke(s, ids, key) == r
    async with s() as db:
        await db.execute(delete(Vehicle).where(Vehicle.id == ids["change_vehicle"]))
        await db.commit()
    assert await invoke(s, ids, key) == r
    assert (
        c.get(f"/api/v1/vehicles/changes/{key}", headers=headers(ids["staff"])).json()
        == r
    )
    async with s() as db:
        assert await db.get(Vehicle, ids["change_vehicle"]) is None


@pytest.mark.asyncio
async def test_stale_expected_revision_does_not_reserve_key_and_legacy_cas_is_kept(
    changes_db,
):
    c, s, ids = changes_db
    key = uuid4()
    url = f"/api/v1/vehicles/{ids['change_vehicle']}/changes"
    r = c.post(
        url,
        headers=headers(ids["staff"], key),
        json=payload(ids) | {"expected_revision": "0" * 64},
    )
    assert r.status_code == 409 and r.headers["cache-control"] == "private, no-store"
    async with s() as db:
        assert await db.get(VehicleChange, (ids["staff"], key)) is None
    assert (
        c.patch(
            f"/api/v1/vehicles/{ids['change_vehicle']}",
            headers=headers(ids["staff"]),
            json={"color": "Other"},
        ).status_code
        == 409
    )
    assert (await invoke(s, ids, key))["original"]["after"]["color"] == "Red"


@pytest.mark.asyncio
async def test_http_required_key_permissions_and_sparse_validation(changes_db):
    c, _, ids = changes_db
    url = f"/api/v1/vehicles/{ids['change_vehicle']}/changes"
    b = payload(ids)
    assert c.post(url, headers=headers(ids["staff"]), json=b).status_code == 422
    assert (
        c.post(url, headers=headers(ids["owner"], uuid4()), json=b).status_code == 403
    )
    for changes in [
        {},
        {"model": None},
        {"status": "BAJA"},
        {"plate": "OTHER"},
        {"year": True},
    ]:
        assert (
            c.post(
                url,
                headers=headers(ids["staff"], uuid4()),
                json=payload(ids) | {"changes": changes},
            ).status_code
            == 422
        )
    assert (
        c.get(
            "/api/v1/vehicles/changes/not-a-key", headers=headers(ids["staff"])
        ).status_code
        == 422
    )


@pytest.mark.asyncio
async def test_concurrent_same_key_has_one_receipt_and_audit(changes_db):
    _, s, ids = changes_db
    key = uuid4()
    r = await asyncio.wait_for(
        asyncio.gather(invoke(s, ids, key), invoke(s, ids, key)), 10
    )
    assert r[0] == r[1]
    async with s() as db:
        assert await db.scalar(select(func.count()).select_from(VehicleChange)) == 1
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.resource_id == str(ids["change_vehicle"]))
            )
            == 1
        )


@pytest.mark.asyncio
async def test_different_keys_cannot_overwrite_same_observed_revision(changes_db):
    _, s, ids = changes_db
    r = await asyncio.wait_for(
        asyncio.gather(
            invoke(s, ids, uuid4(), payload(ids, color="Red")),
            invoke(s, ids, uuid4(), payload(ids, color="Green")),
            return_exceptions=True,
        ),
        10,
    )
    assert sum(isinstance(x, dict) for x in r) == 1
    assert next(x for x in r if isinstance(x, HTTPException)).status_code == 409


@pytest.mark.asyncio
async def test_audit_failure_rolls_back_inventory_and_receipt(changes_db, monkeypatch):
    _, s, ids = changes_db
    key = uuid4()

    async def fail(*a, **kw):
        raise HTTPException(status_code=503, detail="synthetic audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(service, "record_inventory_change", fail)
        with pytest.raises(HTTPException):
            await invoke(s, ids, key)
    async with s() as db:
        assert (await db.get(Vehicle, ids["change_vehicle"])).color == "Blue"
        assert await db.get(VehicleChange, (ids["staff"], key)) is None
    assert (await invoke(s, ids, key))["original"]["after"]["color"] == "Red"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [{"role": UserRole.REPARTIDOR}, {"is_active": False}, {"token_version": 1}],
)
async def test_revocation_during_audit_wait_rolls_back_all(
    changes_db, monkeypatch, change
):
    _, s, ids = changes_db
    key = uuid4()
    ready = asyncio.Event()
    resume = asyncio.Event()
    original = service.record_inventory_change

    async def wait(*a, **kw):
        value = await original(*a, **kw)
        ready.set()
        await resume.wait()
        return value

    monkeypatch.setattr(service, "record_inventory_change", wait)
    task = asyncio.create_task(invoke(s, ids, key))
    await asyncio.wait_for(ready.wait(), 5)
    async with s() as db:
        await db.execute(update(User).where(User.id == ids["staff"]).values(**change))
        await db.commit()
    resume.set()
    with pytest.raises(HTTPException):
        await asyncio.wait_for(task, 10)
    async with s() as db:
        assert (await db.get(Vehicle, ids["change_vehicle"])).color == "Blue"
        assert await db.get(VehicleChange, (ids["staff"], key)) is None
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.resource_id == str(ids["change_vehicle"]))
            )
            == 0
        )


@pytest.mark.asyncio
async def test_assignment_rules_are_preserved_for_critical_fields(changes_db):
    c, s, ids = changes_db
    async with s() as db:
        await db.execute(
            update(Vehicle)
            .where(Vehicle.id == ids["change_vehicle"])
            .values(rider_id=ids["owner"])
        )
        await db.commit()
        v = await db.get(Vehicle, ids["change_vehicle"])
        rev = vehicle_edit_revision(v)
    url = f"/api/v1/vehicles/{ids['change_vehicle']}/changes"
    r = c.post(
        url,
        headers=headers(ids["staff"], uuid4()),
        json=dict(expected_revision=rev, changes={"model": "Other"}),
    )
    assert r.status_code == 409
    r = c.post(
        url,
        headers=headers(ids["staff"], uuid4()),
        json=dict(expected_revision=rev, changes={"notes": "Allowed"}),
    )
    assert r.status_code == 201 and r.json()["original"]["after"]["notes"] == "Allowed"


@pytest.mark.asyncio
async def test_noop_receipt_does_not_manufacture_an_inventory_event(changes_db):
    _, s, ids = changes_db
    r = await invoke(s, ids, uuid4(), payload(ids, color="Blue"))
    assert r["original"]["expected_revision"] == r["original"]["result_revision"]
    async with s() as db:
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.resource_id == str(ids["change_vehicle"]))
            )
            == 0
        )


@pytest.mark.asyncio
async def test_database_immutability_and_snapshot_integrity(changes_db):
    _, s, ids = changes_db
    key = uuid4()
    await invoke(s, ids, key)
    for command in [
        update(VehicleChange).values(original_sha256="a" * 64),
        delete(VehicleChange),
        text("TRUNCATE vehicle_change_receipts"),
    ]:
        async with s() as db:
            with pytest.raises(DBAPIError):
                await db.execute(command)
            await db.rollback()
    async with s() as db:
        r = await db.get(VehicleChange, (ids["staff"], key))
        r.original_snapshot = {**r.original_snapshot, "result_revision": "f" * 64}
        with pytest.raises(HTTPException):
            service.view(r)
        await db.rollback()
    with pytest.raises(RuntimeError):
        migration().downgrade()
