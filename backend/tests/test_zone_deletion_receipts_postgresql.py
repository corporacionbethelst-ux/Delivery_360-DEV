"""Real migration, atomic deletion, actor-owned replay and read-only recovery."""

import asyncio
import importlib.util
from pathlib import Path
from uuid import uuid4
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select, update, func, text
from sqlalchemy.exc import DBAPIError
from app.core.security import create_access_token
from app.models.zone import Zone
from app.models.rider import Rider
from app.models.user import User
from app.models.zone_deletion import ZoneDeletionReceipt
from app.services import zone_deletion
from tests.test_zone_metadata_postgresql import (
    zone_db,
    reports_db,
    quote_db,
    currency_db,
)  # noqa:F401


def migration():
    spec = importlib.util.spec_from_file_location(
        "zone_receipts201",
        Path(__file__).parents[1]
        / "alembic/versions/20261221_zone_deletion_receipts.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
async def receipt_db(zone_db):
    f = zone_db
    async with f[3].begin() as connection:

        def apply(c):
            with Operations.context(MigrationContext.configure(c)):
                migration().upgrade()

        await connection.run_sync(apply)
    async with f[1]() as db:
        await db.execute(
            update(Rider)
            .where(Rider.id == f[2]["rider"])
            .values(zone_id=f[2]["zone"], operating_zone="Z109")
        )
        await db.commit()
    return f


def request(
    f,
    method="GET",
    key=None,
    revision=None,
    role="GERENTE",
    version=0,
    body=None,
    zone=None,
    params=None,
):
    headers = {
        "Authorization": "Bearer "
        + create_access_token(f[2][role], token_version=version)
    }
    if revision is not None:
        headers["If-Match"] = '"' + revision + '"'
    key = key or uuid4()
    path = (
        f"/api/v1/zones/deletion-requests/{key}"
        if method == "GET"
        else f"/api/v1/zones/{zone or f[2]['zone']}/deletion-requests/{key}"
    )
    return f[0].request(method, path, headers=headers, json=body, params=params)


def revision(f):
    return (
        f[0]
        .get(
            f"/api/v1/zones/{f[2]['zone']}/metadata",
            headers={"Authorization": "Bearer " + create_access_token(f[2]["GERENTE"])},
        )
        .json()["metadata_revision"]
    )


@pytest.mark.asyncio
async def test_same_key_replays_original_receipt_after_zone_is_gone(receipt_db):
    f = receipt_db
    k = uuid4()
    rev = revision(f)
    first = request(f, "POST", k, rev)
    assert first.status_code == 200, first.text
    expected = first.json()
    assert expected["actor_id"] == str(f[2]["GERENTE"]) and expected[
        "request_key"
    ] == str(k)
    assert expected["result"] == dict(
        id=str(f[2]["zone"]),
        message="Zona eliminada exitosamente",
        metadata_revision=rev,
    )
    assert first.headers["cache-control"] == "private, no-store"
    async with f[1]() as db:
        assert await db.get(Zone, f[2]["zone"]) is None
        rider = await db.get(Rider, f[2]["rider"])
        assert rider.zone_id is None and rider.operating_zone is None
        stamp = rider.updated_at
    assert request(f, "POST", k, rev).json() == expected
    assert request(f, "GET", k).json() == expected
    async with f[1]() as db:
        assert (
            await db.scalar(select(func.count()).select_from(ZoneDeletionReceipt)) == 1
        )
        assert (await db.get(Rider, f[2]["rider"])).updated_at == stamp


@pytest.mark.asyncio
async def test_two_same_key_calls_delete_once_and_return_identical_acknowledgements(
    receipt_db,
):
    f = receipt_db
    k = uuid4()
    rev = revision(f)
    results = await asyncio.gather(
        *(asyncio.to_thread(request, f, "POST", k, rev) for _ in range(2))
    )
    assert [r.status_code for r in results] == [200, 200]
    assert results[0].json() == results[1].json()
    async with f[1]() as db:
        assert (
            await db.scalar(select(func.count()).select_from(ZoneDeletionReceipt)) == 1
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("different", ["zone", "revision"])
async def test_key_cannot_identify_a_different_request(receipt_db, different):
    f = receipt_db
    k = uuid4()
    rev = revision(f)
    assert request(f, "POST", k, rev).status_code == 200
    r = request(
        f,
        "POST",
        k,
        "a" * 64 if different == "revision" else rev,
        zone=uuid4() if different == "zone" else None,
    )
    assert (
        r.status_code == 409
        and r.json()["detail"]["code"] == "ZONE_DELETION_KEY_CONFLICT"
    )


@pytest.mark.asyncio
async def test_read_is_actor_scoped_and_survives_a_new_login_session(receipt_db):
    f = receipt_db
    k = uuid4()
    rev = revision(f)
    assert request(f, "POST", k, rev).status_code == 200
    assert request(f, "GET", k, role="SUPERADMIN").status_code == 404
    async with f[1]() as db:
        await db.execute(
            update(User).where(User.id == f[2]["GERENTE"]).values(token_version=1)
        )
        await db.commit()
    assert request(f, "GET", k).status_code == 401
    result = request(f, "GET", k, version=1)
    assert result.status_code == 200 and result.json()["request_key"] == str(k)
    assert result.headers["cache-control"] == "private, no-store"


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["OPERADOR", "REPARTIDOR", "CLIENTE", "AUDITOR"])
async def test_nonwriters_cannot_create_or_read_receipts(receipt_db, role):
    f = receipt_db
    k = uuid4()
    rev = revision(f)
    assert request(f, "POST", k, rev, role=role).status_code == 403
    assert request(f, "GET", k, role=role).status_code == 403
    async with f[1]() as db:
        assert await db.get(Zone, f[2]["zone"]) is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "mode,status", [("missing", 428), ("stale", 409), ("body", 422), ("query", 422)]
)
async def test_invalid_requests_leave_no_receipt_or_side_effect(
    receipt_db, mode, status
):
    f = receipt_db
    k = uuid4()
    rev = revision(f)
    r = request(
        f,
        "POST",
        k,
        None if mode == "missing" else "a" * 64 if mode == "stale" else rev,
        body={"unexpected": True} if mode == "body" else None,
        params={"actor_id": str(uuid4())} if mode == "query" else None,
    )
    assert r.status_code == status, r.text
    assert request(f, "GET", k).status_code == 404
    async with f[1]() as db:
        assert await db.get(Zone, f[2]["zone"]) is not None
        assert (await db.get(Rider, f[2]["rider"])).zone_id == f[2]["zone"]


@pytest.mark.asyncio
async def test_failure_after_delete_flush_rolls_back_zone_rider_and_receipt(
    receipt_db, monkeypatch
):
    f = receipt_db
    k = uuid4()
    rev = revision(f)
    monkeypatch.setattr(
        zone_deletion,
        "receipt_view",
        lambda row: (_ for _ in ()).throw(RuntimeError("synthetic receipt failure")),
    )
    assert request(f, "POST", k, rev).status_code == 500
    async with f[1]() as db:
        assert await db.get(Zone, f[2]["zone"]) is not None
        assert (await db.get(Rider, f[2]["rider"])).zone_id == f[2]["zone"]
        assert (
            await db.scalar(select(func.count()).select_from(ZoneDeletionReceipt)) == 0
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE zone_deletion_receipts SET metadata_revision=metadata_revision",
        "DELETE FROM zone_deletion_receipts",
        "TRUNCATE zone_deletion_receipts",
    ],
)
async def test_database_receipts_are_immutable(receipt_db, sql):
    f = receipt_db
    k = uuid4()
    rev = revision(f)
    assert request(f, "POST", k, rev).status_code == 200
    async with f[1]() as db:
        with pytest.raises(DBAPIError):
            await db.execute(text(sql))
        await db.rollback()
    assert request(f, "GET", k).status_code == 200


def test_downgrade_cannot_discard_receipts():
    with pytest.raises(RuntimeError, match="Conservar comprobantes"):
        migration().downgrade()
