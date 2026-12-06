"""Real HTTP GPS boundaries, stored precision, owner scope and safe service calls."""

import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select, update

from app.api.v1 import riders, telemetry, tracking
from app.api.v1.auth import get_current_user
from app.core.database import get_db
from app.core.exception_handlers import register_exception_handlers
from app.models.location import RiderLiveLocation
from app.models.rider import Rider, RiderStatus
from app.models.rider_document import RiderDocument, DocumentStatus
from app.services.tracking_service import TrackingService
from tests.test_document_review import ready_set
from tests.test_document_uploads import submissions  # noqa: F401
from tests.test_private_documents import documents  # noqa: F401

INGRESS = ["location", "heartbeat", "telemetry", "tracking"]


@pytest.fixture
async def gps(submissions, monkeypatch):
    _, db, ctx = submissions
    await ready_set(db, ctx, rider_status=RiderStatus.OCUPADO)
    await db.execute(
        update(RiderDocument).values(
            status=DocumentStatus.APROBADO, updated_at=datetime.utcnow()
        )
    )
    conn = await db.connection()
    await conn.run_sync(RiderLiveLocation.__table__.create)

    def geometry(connection):
        raw = connection.connection.dbapi_connection
        raw.create_function("AsEWKB", 1, lambda value: None)
        raw.create_function("ST_MakePoint", 2, lambda lng, lat: None)
        raw.create_function("ST_SetSRID", 2, lambda point, srid: None)

    await conn.run_sync(geometry)
    await db.commit()
    redis = SimpleNamespace(publish=AsyncMock())
    service = TrackingService(db, redis_client=redis)
    app = FastAPI()
    register_exception_handlers(app)
    for router in [riders.router, telemetry.router, tracking.router]:
        app.include_router(router, prefix="/api/v1")

    async def database():
        yield db

    async def identity():
        return ctx["current"][0]

    async def tracker():
        return service

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = identity
    app.dependency_overrides[tracking._get_tracking_service] = tracker
    monkeypatch.setattr(tracking, "_update_windows", {})
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client, db, ctx, redis


async def snapshot(db):
    rider = (
        await db.execute(
            select(
                Rider.id,
                Rider.status,
                Rider.is_online,
                Rider.last_lat,
                Rider.last_lng,
                Rider.last_location_at,
            ).order_by(Rider.id)
        )
    ).all()
    rows = (
        (await db.execute(select(RiderLiveLocation).order_by(RiderLiveLocation.id)))
        .scalars()
        .all()
    )
    history = [
        (
            r.id,
            r.rider_id,
            r.latitude,
            r.longitude,
            r.accuracy_meters,
            r.speed_kmh,
            r.heading_degrees,
            r.recorded_at,
        )
        for r in rows
    ]
    return rider, history


async def send(client, ctx, ingress, body, **params):
    rider_id = str(ctx["rider_id"])
    if ingress == "tracking":
        method, path = "POST", "/api/v1/tracking/update-location"
        params["rider_id"] = rider_id
    elif ingress == "telemetry":
        method, path = "POST", f"/api/v1/telemetry/riders/{rider_id}/heartbeat"
    else:
        method, path = "PATCH", f"/api/v1/riders/{rider_id}/{ingress}"
    # Include overflow and non-finite numbers as actual HTTP JSON tokens.
    payload = json.dumps(body).replace("Infinity", "1e309")
    return await client.request(
        method,
        path,
        params=params,
        content=payload,
        headers={"Content-Type": "application/json"},
    )


@pytest.mark.parametrize("ingress", INGRESS)
@pytest.mark.parametrize(
    "field,value",
    [
        ("lat", 91),
        ("lat", -91),
        ("lng", 181),
        ("lng", -181),
        ("lat", float("nan")),
        ("lng", float("inf")),
    ],
)
async def test_bad_coordinates_are_422_before_sql_and_leave_positions_unchanged(
    gps, ingress, field, value
):
    client, db, ctx, redis = gps
    before = await snapshot(db)
    statements = []

    def executed(*args):
        statements.append(args[2])

    engine = db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", executed)
    try:
        response = await send(client, ctx, ingress, {"lat": 0, "lng": 0, field: value})
    finally:
        event.remove(engine, "before_cursor_execute", executed)
    assert response.status_code == 422, response.text
    assert response.json()["error"] == "ValidationError"
    assert not statements
    assert await snapshot(db) == before
    redis.publish.assert_not_awaited()


BAD_TELEMETRY = [
    (path, field, value)
    for path in ["heartbeat", "telemetry"]
    for field, value in [
        ("accuracy", -1),
        ("accuracy", float("inf")),
        ("speed", -1),
        ("speed", float("inf")),
        ("battery_level", 101),
    ]
] + [
    ("telemetry", "heading", 361),
    ("telemetry", "heading", float("inf")),
    ("tracking", "accuracy", -1),
    ("tracking", "accuracy", float("inf")),
    ("tracking", "speed_kmh", "inf"),
    ("tracking", "heading", "inf"),
]


@pytest.mark.parametrize("ingress,field,value", BAD_TELEMETRY)
async def test_invalid_optional_telemetry_never_reaches_storage(
    gps, ingress, field, value
):
    client, db, ctx, redis = gps
    before = await snapshot(db)
    body, params = {"lat": 0, "lng": 0}, {}
    if ingress == "tracking" and field != "accuracy":
        params[field] = value
    else:
        body[field] = value
    response = await send(client, ctx, ingress, body, **params)
    assert response.status_code == 422, response.text
    assert await snapshot(db) == before
    redis.publish.assert_not_awaited()


@pytest.mark.parametrize(
    "lat,lng,accuracy,speed,heading",
    [(0, 0, 0, 0, 0), (90, -180, None, None, None), (-90, 180, 7.25, 12.5, 360)],
)
async def test_tracking_preserves_precision_units_zero_and_optional_measurements(
    gps, lat, lng, accuracy, speed, heading
):
    client, db, ctx, redis = gps
    params = {
        k: v for k, v in [("speed_kmh", speed), ("heading", heading)] if v is not None
    }
    response = await send(
        client,
        ctx,
        "tracking",
        {"lat": lat, "lng": lng, "accuracy": accuracy},
        **params,
    )
    assert response.status_code == 200, response.text
    row = (await db.scalars(select(RiderLiveLocation))).one()
    assert (
        row.latitude,
        row.longitude,
        row.accuracy_meters,
        row.speed_kmh,
        row.heading_degrees,
    ) == (lat, lng, accuracy, speed, heading)
    rider = (
        await db.execute(
            select(
                Rider.status,
                Rider.is_online,
                Rider.last_lat,
                Rider.last_lng,
                Rider.last_location_at,
            ).where(Rider.id == ctx["rider_id"])
        )
    ).one()
    assert rider == (RiderStatus.OCUPADO, True, lat, lng, row.recorded_at)
    frames = [json.loads(call.args[1]) for call in redis.publish.await_args_list]
    assert len(frames) == 2
    assert all(
        f["payload"]["timestamp"] == response.json()["recorded_at"] for f in frames
    )


@pytest.mark.parametrize("ingress", ["heartbeat", "telemetry"])
async def test_heartbeats_expose_the_persisted_utc_instant_in_caracas(
    gps, ingress, monkeypatch
):
    client, db, ctx, _ = gps
    now = datetime(2026, 12, 6, 1, 2, 3, 123456)
    monkeypatch.setattr(
        riders if ingress == "heartbeat" else telemetry, "utc_now_naive", lambda: now
    )
    response = await send(
        client,
        ctx,
        ingress,
        {"lat": 0, "lng": 0, "accuracy": 0, "speed": 0, "battery_level": 0},
    )
    assert response.status_code == 200, response.text
    stamp = response.json()["timestamp"]
    assert stamp == "2026-12-06T01:02:03.123456+00:00"
    assert (
        datetime.fromisoformat(stamp)
        .astimezone(ZoneInfo("America/Caracas"))
        .isoformat()
        == "2026-12-05T21:02:03.123456-04:00"
    )
    assert (
        await db.scalar(
            select(Rider.last_location_at).where(Rider.id == ctx["rider_id"])
        )
        == now
    )


@pytest.mark.parametrize(
    "values",
    [
        {"lat": 91},
        {"lat": float("nan")},
        {"accuracy_meters": -1},
        {"accuracy_meters": float("inf")},
        {"speed_kmh": float("inf")},
        {"heading_degrees": 361},
    ],
)
async def test_service_rejects_invalid_samples_before_any_database_or_broadcast(values):
    db = SimpleNamespace(execute=AsyncMock(), add=Mock(), commit=AsyncMock())
    redis = SimpleNamespace(publish=AsyncMock())
    packet = dict(rider_id=uuid4(), lat=0, lng=0)
    packet.update(values)
    with pytest.raises(HTTPException) as error:
        await TrackingService(db, redis_client=redis).record_location_update(**packet)
    assert error.value.status_code == 422
    assert error.value.detail == "Coordenadas o telemetría GPS inválidas"
    db.execute.assert_not_awaited()
    db.add.assert_not_called()
    db.commit.assert_not_awaited()
    redis.publish.assert_not_awaited()


@pytest.mark.parametrize("ingress", INGRESS)
async def test_valid_gps_packet_cannot_update_a_foreign_rider(gps, ingress):
    client, db, ctx, redis = gps
    before = await snapshot(db)
    ctx["current"][0].id = uuid4()
    response = await send(client, ctx, ingress, {"lat": 0, "lng": 0})
    assert response.status_code == 403
    assert await snapshot(db) == before
    redis.publish.assert_not_awaited()


@pytest.mark.parametrize("ingress", ["heartbeat", "telemetry", "tracking"])
async def test_valid_samples_preserve_suspension_and_existing_safety_disconnect(
    gps, ingress
):
    client, db, ctx, redis = gps
    await db.execute(
        update(Rider)
        .where(Rider.id == ctx["rider_id"])
        .values(status=RiderStatus.SUSPENDIDO, is_online=True)
    )
    await db.commit()
    response = await send(client, ctx, ingress, {"lat": 0, "lng": 0})
    assert response.status_code == 403
    assert (
        await db.execute(
            select(Rider.status, Rider.is_online, Rider.last_lat, Rider.last_lng).where(
                Rider.id == ctx["rider_id"]
            )
        )
    ).one() == (RiderStatus.SUSPENDIDO, False, None, None)
    assert not (await db.scalars(select(RiderLiveLocation))).all()
    redis.publish.assert_not_awaited()


def test_gps_schema_delta_is_limited_to_reviewed_constraints_and_optional_accuracy():
    delta = json.loads(
        (Path(__file__).parent / "fixtures/gps_input_integrity_delta.json").read_text()
    )
    legacy = "app__api__v1__riders__"
    common = "app__schemas__rider_location__LocationUpdate"
    assert set(delta) == {
        legacy + "LocationUpdate",
        legacy + "HeartbeatRequest",
        common,
    }
    for name, change in delta.items():
        expected = deepcopy(change["before"])
        props = expected["properties"]
        if name == common:
            props["accuracy"] = {
                "anyOf": [{"type": "number", "minimum": 0.0}, {"type": "null"}],
                "title": "Accuracy",
                "description": "Precisión en metros",
            }
        else:
            props["lat"].update(minimum=-90.0, maximum=90.0)
            props["lng"].update(minimum=-180.0, maximum=180.0)
            if name.endswith("HeartbeatRequest"):
                for field in ["accuracy", "speed"]:
                    props[field]["anyOf"][0]["minimum"] = 0.0
                props["battery_level"]["anyOf"][0].update(minimum=0, maximum=100)
        assert change["after"] == expected
