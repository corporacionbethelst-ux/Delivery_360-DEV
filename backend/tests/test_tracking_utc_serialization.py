"""GPS reads and Redis preserve UTC instants and persisted coordinates."""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, update

from app.core.security import create_access_token
from app.api.v1 import tracking
from app.main import app
from app.models.location import RiderLiveLocation
from app.models.rider import Rider
from app.services.tracking_service import TrackingService
from tests.test_tracking_permissions import sockets  # noqa: F401

EXPECTED = "2026-12-06T01:02:03.123456+00:00"
INSTANTS = [
    datetime(2026, 12, 6, 1, 2, 3, 123456),
    datetime(2026, 12, 5, 21, 2, 3, 123456, timezone(timedelta(hours=-4))),
    datetime(2026, 12, 6, 4, 2, 3, 123456, timezone(timedelta(hours=3))),
]


def assert_instant(value):
    assert value == EXPECTED
    parsed = datetime.fromisoformat(value)
    assert parsed.utcoffset() == timedelta(0)
    assert parsed.astimezone(ZoneInfo("America/Caracas")).isoformat() == (
        "2026-12-05T21:02:03.123456-04:00"
    )


@pytest.mark.parametrize("recorded", INSTANTS)
async def test_redis_topics_publish_the_same_explicit_instant(recorded):
    redis = SimpleNamespace(publish=AsyncMock())
    service = TrackingService(None, redis_client=redis)
    await service.broadcast_location_update("rider-id", 0, 0, recorded)
    calls = redis.publish.await_args_list
    assert [c.args[0] for c in calls] == [
        service.channel_prefix + ":dashboard",
        service.channel_prefix + ":rider:rider-id",
    ]
    for call in calls:
        frame = json.loads(call.args[1])
        assert frame["type"] == "POSITION_UPDATE"
        assert frame["payload"]["lat"] == frame["payload"]["lng"] == 0
        assert_instant(frame["payload"]["timestamp"])


@pytest.mark.parametrize("recorded", [*INSTANTS, None])
async def test_latest_positions_normalize_instants_and_preserve_missing_dates(recorded):
    row = SimpleNamespace(
        rider_id="rider-id",
        latitude=0,
        longitude=0,
        speed_kmh=None,
        heading_degrees=None,
        accuracy_meters=None,
        recorded_at=recorded,
    )
    db = SimpleNamespace(
        execute=AsyncMock(
            return_value=SimpleNamespace(
                scalars=lambda: SimpleNamespace(all=lambda: [row]),
            )
        )
    )
    rows = await TrackingService(db).get_latest_positions()
    assert len(rows) == 1 and rows[0]["lat"] == rows[0]["lng"] == 0
    if recorded is None:
        assert rows[0]["timestamp"] is None
    else:
        assert_instant(rows[0]["timestamp"])


@pytest.mark.parametrize("has_timestamp", [True, False])
async def test_rest_live_and_history_preserve_persisted_utc_without_writes(
    sockets, has_timestamp, monkeypatch
):
    client, sessions, ids, _ = sockets

    async def service():
        return SimpleNamespace(calculate_eta=AsyncMock(return_value=2))

    monkeypatch.setitem(
        app.dependency_overrides, tracking._get_tracking_service, service
    )
    stored = INSTANTS[0]
    async with sessions() as db:
        await db.execute(
            update(Rider)
            .where(Rider.id == ids["rider"])
            .values(
                last_lat=0,
                last_lng=0,
                last_location_at=stored if has_timestamp else None,
            )
        )
        db.add(
            RiderLiveLocation(
                rider_id=ids["rider"], latitude=0, longitude=0, recorded_at=stored
            )
        )
        await db.commit()

        async def snapshot():
            position = (
                await db.execute(
                    select(
                        Rider.last_lat, Rider.last_lng, Rider.last_location_at
                    ).where(Rider.id == ids["rider"])
                )
            ).one()
            history = (
                await db.execute(
                    select(
                        RiderLiveLocation.id,
                        RiderLiveLocation.latitude,
                        RiderLiveLocation.longitude,
                        RiderLiveLocation.recorded_at,
                    ).order_by(RiderLiveLocation.id)
                )
            ).all()
            return position, history

        before = await snapshot()
        headers = {"Authorization": "Bearer " + create_access_token(ids["owner"])}
        live = client.get(f"/api/v1/tracking/live/{ids['order']}", headers=headers)
        history = client.get(
            f"/api/v1/tracking/history/{ids['rider']}", headers=headers
        )
        assert live.status_code == history.status_code == 200
        position = live.json()["position"]
        assert position["lat"] == position["lng"] == 0
        if has_timestamp:
            assert_instant(position["recorded_at"])
        else:
            assert position["recorded_at"] is None
        trace = history.json()["trace"]
        assert len(trace) == 1 and trace[0]["lat"] == trace[0]["lng"] == 0
        assert_instant(trace[0]["recordedAt"])
        assert await snapshot() == before
