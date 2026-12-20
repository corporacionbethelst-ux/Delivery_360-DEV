"""Operational preconditions, real HTTP writes and preserved legacy callers."""

from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from app.core.zone_metadata import (
    zone_metadata_revision,
    zone_metadata_view,
    metadata_precondition,
    ensure_zone_metadata_revision,
)
from app.schemas.zone import ZoneMetadataUpdate
from app.models.zone import Zone
from app.models.user import User, UserRole
from app.models.rider import Rider, RiderStatus
from app.core.security import create_access_token


def sample():
    return SimpleNamespace(
        id=uuid4(),
        name="Centro",
        code="CTR",
        description=None,
        estimated_time_min=30.0,
        is_active=True,
        is_priority=False,
        color_hex="#6b7280",
        center_lat=None,
        center_lng=0,
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", uuid4()),
        ("name", "Otra"),
        ("code", "Z X"),
        ("description", "nota"),
        ("estimated_time_min", 45),
        ("is_active", False),
        ("is_priority", True),
        ("color_hex", "#a855f7"),
        ("center_lat", 0),
        ("center_lng", None),
    ],
)
def test_each_operational_value_changes_the_precondition(field, value):
    row = sample()
    before = zone_metadata_revision(row)
    setattr(row, field, value)
    assert zone_metadata_revision(row) != before


@pytest.mark.parametrize(
    "field",
    [
        "tariff_revision",
        "bonus_factor_revision",
        "delivery_fee_base",
        "cost_per_km",
        "bonus_multiplier",
        "updated_at",
        "riders_count",
        "active_orders_count",
    ],
)
def test_nonmetadata_changes_do_not_replace_the_operational_revision(field):
    row = sample()
    before = zone_metadata_revision(row)
    setattr(row, field, "unrelated")
    assert zone_metadata_revision(row) == before


def test_view_is_scoped_and_round_trips_identical_state_without_claiming_an_event_counter():
    row = sample()
    before = zone_metadata_view(row)
    row.name = "Other"
    row.name = "Centro"
    assert zone_metadata_view(row) == before
    assert set(before) == {
        "id",
        "name",
        "code",
        "description",
        "estimated_time_min",
        "is_active",
        "is_priority",
        "color_hex",
        "center_lat",
        "center_lng",
        "metadata_revision",
    }


@pytest.mark.parametrize("header", ["a" * 64, '"' + "a" * 64 + '"'])
def test_raw_and_strong_quoted_metadata_preconditions(header):
    assert metadata_precondition(header) == "a" * 64


@pytest.mark.parametrize(
    "header,status",
    [
        (None, 428),
        ("", 422),
        ("*", 422),
        ("a" * 63, 422),
        ("A" * 64, 422),
        ('W/"' + "a" * 64 + '"', 422),
        ("a" * 64 + ", " + "b" * 64, 422),
    ],
)
def test_missing_weak_wildcard_or_ambiguous_preconditions_do_not_write(header, status):
    with pytest.raises(HTTPException) as e:
        metadata_precondition(header)
    assert e.value.status_code == status


def test_conflict_is_typed_and_does_not_disclose_metadata():
    with pytest.raises(HTTPException) as e:
        ensure_zone_metadata_revision(sample(), "a" * 64)
    assert (
        e.value.status_code == 409
        and e.value.detail["code"] == "ZONE_METADATA_CONFLICT"
    )
    assert "Centro" not in str(e.value.detail)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": None},
        {"code": None},
        {"is_active": None},
        {"is_priority": None},
        {"color_hex": None},
        {"estimated_time_min": None},
        {"name": " "},
        {"code": " "},
        {"delivery_fee_base": 1},
        {"cost_per_km": 1},
        {"bonus_multiplier": 2},
        {"metadata_revision": "a" * 64},
        {"unexpected": 1},
        {"is_active": 1},
        {"center_lat": 91},
        {"center_lng": float("nan")},
        {"description": "x" * 1001},
    ],
)
def test_scoped_metadata_schema_rejects_null_required_fields_money_and_unknown_keys(
    body,
):
    with pytest.raises(ValidationError):
        ZoneMetadataUpdate(**body)


def test_sparse_metadata_keeps_explicit_null_and_normalizes_without_money():
    assert ZoneMetadataUpdate(
        name=" Centro ", code=" z x ", description=" ", center_lat=None
    ).model_dump(exclude_unset=True) == dict(
        name="Centro", code="Z X", description=None, center_lat=None
    )


@pytest.fixture
async def metadata_db(client, db_session, test_engine, monkeypatch):
    default = Zone.__table__.c.id.server_default
    Zone.__table__.c.id.server_default = None
    try:
        async with test_engine.begin() as c:
            await c.run_sync(lambda conn: Zone.__table__.create(conn, checkfirst=True))
    finally:
        Zone.__table__.c.id.server_default = default
    async with test_engine.connect() as connection:
        await connection.run_sync(
            lambda conn: conn.connection.dbapi_connection.create_function(
                "AsEWKB", 1, lambda value: None
            )
        )
    from app.api.v1 import zones

    monkeypatch.setattr(zones, "_zone_stats", AsyncMock(return_value=(0, 0)))
    users = {}
    for role in [
        UserRole.SUPERADMIN,
        UserRole.GERENTE,
        UserRole.OPERADOR,
        UserRole.REPARTIDOR,
        UserRole.CLIENTE,
    ]:
        user = User(
            id=uuid4(),
            email=role.value.lower() + "@example.test",
            hashed_password="unused",
            first_name="Synthetic",
            last_name=role.value,
            role=role,
            is_active=True,
            token_version=0,
        )
        db_session.add(user)
        users[role.value] = user
    row = Zone(
        id=uuid4(),
        name="Centro",
        code="CTR",
        delivery_fee_base=9.25,
        cost_per_km=1.125,
        bonus_multiplier=1.25,
    )
    db_session.add(row)
    await db_session.flush()
    rider = Rider(
        user_id=users["REPARTIDOR"].id,
        zone_id=row.id,
        operating_zone=row.code,
        status=RiderStatus.ACTIVO,
    )
    db_session.add(rider)
    await db_session.commit()
    return client, db_session, row, users, rider


def call(f, method="GET", body=None, revision=None, role="GERENTE", suffix="/metadata"):
    headers = {"Authorization": "Bearer " + create_access_token(f[3][role].id)}
    if revision is not None:
        headers["If-Match"] = '"' + revision + '"'
    return f[0].request(
        method, f"/api/v1/zones/{f[2].id}" + suffix, json=body, headers=headers
    )


@pytest.mark.asyncio
async def test_metadata_http_etag_and_matching_update_exclude_money(metadata_db):
    f = metadata_db
    r = call(f)
    assert r.status_code == 200
    r0 = r.json()["metadata_revision"]
    assert r.headers["etag"] == '"' + r0 + '"'
    updated = call(f, "PATCH", {"name": "Revisada", "center_lat": 0}, r0)
    assert updated.status_code == 200, updated.text
    assert (
        updated.json()["name"] == "Revisada"
        and updated.json()["metadata_revision"] != r0
        and updated.headers["etag"] == '"' + updated.json()["metadata_revision"] + '"'
    )
    await f[1].refresh(f[2])
    assert (
        f[2].delivery_fee_base == 9.25
        and f[2].cost_per_km == 1.125
        and f[2].bonus_multiplier == 1.25
    )
    assert (
        call(f, suffix="").json()["metadata_revision"]
        == updated.json()["metadata_revision"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
async def test_stale_http_operations_preserve_zone_and_rider_assignment(
    metadata_db, method
):
    f = metadata_db
    before = call(f).json()["metadata_revision"]
    r = call(f, "PATCH", {"name": "External"}, before)
    assert r.status_code == 200
    failed = call(f, method, {"name": "Stale"} if method == "PATCH" else None, before)
    assert (
        failed.status_code == 409
        and failed.json()["detail"]["code"] == "ZONE_METADATA_CONFLICT"
    )
    await f[1].refresh(f[2])
    await f[1].refresh(f[4])
    assert (
        f[2].name == "External"
        and f[4].zone_id == f[2].id
        and f[4].operating_zone == "CTR"
    )


@pytest.mark.asyncio
async def test_guarded_deletion_receipt_matches_the_removed_snapshot(metadata_db):
    f = metadata_db
    revision = call(f).json()["metadata_revision"]
    response = call(f, "DELETE", revision=revision)
    assert response.status_code == 200 and response.json() == dict(
        id=str(f[2].id),
        message="Zona eliminada exitosamente",
        metadata_revision=revision,
    )
    await f[1].refresh(f[4])
    assert f[4].zone_id is None and f[4].operating_zone is None
    assert call(f).status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
async def test_missing_header_never_falls_back_to_legacy_writes(metadata_db, method):
    f = metadata_db
    r = call(f, method, {"name": "No"} if method == "PATCH" else None)
    assert r.status_code == 428
    await f[1].refresh(f[2])
    await f[1].refresh(f[4])
    assert f[2].name == "Centro" and f[4].zone_id == f[2].id


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["OPERADOR", "REPARTIDOR", "CLIENTE"])
async def test_only_management_can_write_conditional_metadata(metadata_db, role):
    f = metadata_db
    revision = call(f).json()["metadata_revision"]
    assert call(f, "PATCH", {"name": "No"}, revision, role).status_code == 403
    assert call(f, "DELETE", revision=revision, role=role).status_code == 403
    assert call(f, role=role).status_code == (200 if role == "OPERADOR" else 403)


@pytest.mark.asyncio
async def test_legacy_metadata_routes_keep_their_existing_contract(metadata_db):
    f = metadata_db
    assert call(f, "PATCH", {"name": "Legacy"}, suffix="").status_code == 200
    response = call(f, "DELETE", suffix="")
    assert response.json() == dict(
        id=str(f[2].id), message="Zona eliminada exitosamente"
    )


@pytest.mark.asyncio
async def test_noop_keeps_the_state_precondition(metadata_db):
    f = metadata_db
    rev = call(f).json()["metadata_revision"]
    response = call(f, "PATCH", {"name": "Centro"}, rev)
    assert response.status_code == 200 and response.json()["metadata_revision"] == rev
