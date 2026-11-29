"""HTTP authorization, identity conflicts and legacy compatibility for creation."""
from datetime import datetime
from uuid import uuid4
from unittest.mock import patch

import pytest
from sqlalchemy import func, select

from tests.test_shift_safety import shift_context  # noqa: F401
from app.models.shift import Shift
from app.models.shift_creation import ShiftCreation
from app.models.rider import Rider
from app.models.user import UserRole
from app.services.shift_creation import creation_digest, ensure_rider_deletable


@pytest.fixture
async def keyed_context(shift_context, test_engine):
    async with test_engine.begin() as connection:
        await connection.run_sync(ShiftCreation.__table__.create)
    yield shift_context


async def post(context, key=None, **changes):
    client, _, rider, _ = context
    payload = dict(rider_id=str(rider), start_time="2026-11-28T12:00:00Z",
                   end_time="2026-11-28T20:00:00Z", notes="Original")
    payload.update(changes)
    return await client.post("/shifts", json=payload,
                             headers={} if key is None else {"Idempotency-Key": key})


@pytest.mark.asyncio
async def test_replay_returns_original_identity_without_changing_schedule(keyed_context):
    key = str(uuid4())
    first = await post(keyed_context, key)
    repeat = await post(keyed_context, key, start_time="2026-11-28T08:00:00-04:00")
    assert first.status_code == repeat.status_code == 201
    assert first.json() == repeat.json()
    _, db, _, _ = keyed_context
    assert await db.scalar(select(func.count()).select_from(Shift)) == 1
    assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [{"notes": "Changed"}, {"end_time": "2026-11-28T21:00:00Z"}, {"zone": "Ignored legacy zone"}, {"rider_id": str(uuid4())}])
async def test_changed_payload_cannot_reuse_key(keyed_context, change):
    key = str(uuid4())
    first = await post(keyed_context, key)
    assert first.status_code == 201
    repeat = await post(keyed_context, key, **change)
    assert repeat.status_code == 409
    assert (await keyed_context[0].get("/shifts/" + first.json()["id"])).json() == first.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["", "bad", "x" * 32, " " + uuid4().hex, "a" * 100])
async def test_invalid_key_never_creates_shift(keyed_context, key):
    assert (await post(keyed_context, key)).status_code == 422
    assert await keyed_context[1].scalar(select(func.count()).select_from(Shift)) == 0


@pytest.mark.asyncio
async def test_legacy_requests_keep_independent_creation_semantics(keyed_context):
    first, second = await post(keyed_context), await post(keyed_context)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    assert await keyed_context[1].scalar(select(func.count()).select_from(ShiftCreation)) == 0


@pytest.mark.asyncio
async def test_replay_reauthorizes_actor_and_returns_current_state(keyed_context):
    key = str(uuid4())
    first = await post(keyed_context, key)
    identity = first.json()["id"]
    assert (await keyed_context[0].patch("/shifts/" + identity + "/cancel")).status_code == 200
    replay = await post(keyed_context, key)
    assert replay.json()["id"] == identity and replay.json()["status"] == "CANCELADO"
    keyed_context[3][0].role = UserRole.REPARTIDOR
    assert (await post(keyed_context, key)).status_code == 403


@pytest.mark.asyncio
async def test_serialization_failure_rolls_back_receipt_and_shift(keyed_context):
    from app.api.v1 import shifts as api
    key = str(uuid4())
    with patch.object(api, "_get_shift_row", return_value=None):
        assert (await post(keyed_context, key)).status_code == 500
    db = keyed_context[1]
    assert await db.scalar(select(func.count()).select_from(Shift)) == 0
    assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 0
    assert (await post(keyed_context, key)).status_code == 201


@pytest.mark.asyncio
async def test_receipted_rider_deletion_is_a_clear_conflict_and_preserves_data(keyed_context):
    from fastapi import HTTPException
    key = str(uuid4())
    response = await post(keyed_context, key)
    assert response.status_code == 201
    _, db, rider, _ = keyed_context
    with pytest.raises(HTTPException) as conflict:
        await ensure_rider_deletable(db, rider)
    assert conflict.value.status_code == 409 and "no se eliminó" in conflict.value.detail
    assert await db.scalar(select(Rider.id).where(Rider.id == rider)) == rider
    assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 1
    assert (await post(keyed_context, key)).json()["id"] == response.json()["id"]


@pytest.mark.asyncio
async def test_missing_rider_does_not_consume_key_or_prevent_a_valid_request(keyed_context):
    key = str(uuid4())
    assert (await post(keyed_context, key, rider_id=str(uuid4()))).status_code == 404
    assert await keyed_context[1].scalar(select(func.count()).select_from(ShiftCreation)) == 0
    assert (await post(keyed_context, key)).status_code == 201


@pytest.mark.asyncio
async def test_receipt_binds_actor_key_and_current_shift_in_one_read(keyed_context):
    key = uuid4()
    first = await post(keyed_context, str(key))
    assert first.status_code == 201
    client, db, _, current = keyed_context
    with patch.object(db, "execute", wraps=db.execute) as execute, patch.object(db, "commit", wraps=db.commit) as commit:
        response = await client.get("/shifts/creation-requests/" + key.hex.upper())
        execute.assert_awaited_once()
        commit.assert_not_awaited()
    assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
    assert response.json() == {"request_key": str(key), "actor_id": str(current[0].id), "shift_id": first.json()["id"], "shift": first.json()}
    assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 1
    assert await db.scalar(select(func.count()).select_from(Shift)) == 1


@pytest.mark.asyncio
async def test_receipt_returns_current_terminal_state_without_mutation(keyed_context):
    key = uuid4()
    first = await post(keyed_context, key.hex)
    client, db, _, _ = keyed_context
    assert (await client.patch("/shifts/" + first.json()["id"] + "/cancel")).status_code == 200
    response = await client.get("/shifts/creation-requests/" + str(key))
    assert response.status_code == 200
    assert response.json()["shift"]["status"] == "CANCELADO"
    assert response.json()["shift_id"] == first.json()["id"]
    assert await db.scalar(select(func.count()).select_from(Shift)) == 1


@pytest.mark.asyncio
async def test_another_staff_actor_cannot_discover_receipt_even_as_superadmin(keyed_context):
    from types import SimpleNamespace
    from app.models.user import User
    client, db, _, current = keyed_context
    key = uuid4()
    original = await post(keyed_context, str(key))
    assert original.status_code == 201
    other = User(email="other-receipt@example.test", hashed_password="unused", first_name="Other", last_name="Actor", role=UserRole.SUPERADMIN, is_active=True)
    db.add(other); await db.commit()
    current[0] = SimpleNamespace(id=other.id, role=other.role)
    hidden = await client.get("/shifts/creation-requests/" + str(key))
    missing = await client.get("/shifts/creation-requests/" + str(uuid4()))
    assert hidden.status_code == missing.status_code == 404 and hidden.json() == missing.json()
    assert hidden.headers["cache-control"] == missing.headers["cache-control"] == "private, no-store"
    assert (await post(keyed_context, str(key))).status_code == 201
    own = await client.get("/shifts/creation-requests/" + str(key))
    assert own.json()["actor_id"] == str(other.id)
    assert own.json()["shift_id"] != original.json()["id"]
    assert await db.scalar(select(func.count()).select_from(ShiftCreation)) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [UserRole.REPARTIDOR, UserRole.CLIENTE, UserRole.AUDITOR])
async def test_receipt_read_requires_staff_on_each_request(keyed_context, role):
    key = uuid4()
    assert (await post(keyed_context, str(key))).status_code == 201
    keyed_context[3][0].role = role
    response = await keyed_context[0].get("/shifts/creation-requests/" + str(key))
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_legacy_request_is_not_backfilled_by_receipt_lookup(keyed_context):
    assert (await post(keyed_context)).status_code == 201
    response = await keyed_context[0].get("/shifts/creation-requests/" + str(uuid4()))
    assert response.status_code == 404
    assert await keyed_context[1].scalar(select(func.count()).select_from(ShiftCreation)) == 0
    assert await keyed_context[1].scalar(select(func.count()).select_from(Shift)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["not-a-key", "x" * 32, "abcd"])
async def test_receipt_lookup_rejects_invalid_uuid_without_writes(keyed_context, key):
    response = await keyed_context[0].get("/shifts/creation-requests/" + key)
    assert response.status_code == 422
    assert await keyed_context[1].scalar(select(func.count()).select_from(ShiftCreation)) == 0


def test_digest_normalizes_default_end_and_offsets_but_preserves_notes():
    rider = uuid4()
    start = datetime.fromisoformat("2026-11-28T08:00:00-04:00")
    explicit = datetime.fromisoformat("2026-11-28T23:59:00Z")
    assert creation_digest(rider, start, None, None, None) == creation_digest(rider, start, explicit, None, None)
    assert creation_digest(rider, start, None, "", None) != creation_digest(rider, start, None, None, None)


@pytest.mark.asyncio
async def test_real_cors_preflight_accepts_key_only_for_allowed_origin():
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from app.middleware.cors_middleware import setup_cors_middleware, get_default_cors_config
    app = FastAPI()
    setup_cors_middleware(app, allow_origins=["http://localhost:3000"])
    assert "Idempotency-Key" in get_default_cors_config()["allow_headers"]
    async with AsyncClient(transport=ASGITransport(app), base_url="http://api.test") as client:
        headers = {"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST",
                   "Access-Control-Request-Headers": "authorization,content-type,idempotency-key"}
        good = await client.options("/shifts", headers=headers)
        assert good.status_code == 200 and good.headers["access-control-allow-origin"] == headers["Origin"]
        bad = await client.options("/shifts", headers={**headers, "Origin": "https://untrusted.test"})
        assert bad.status_code == 400 and "access-control-allow-origin" not in bad.headers
