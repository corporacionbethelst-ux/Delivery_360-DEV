"""GPS and availability writes require current reporting authority, before SQL."""

from uuid import uuid4

import jwt
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select, update

from app.api.v1 import riders, telemetry, tracking
from app.core.config import settings
from app.core.database import get_db
from app.core.exception_handlers import register_exception_handlers
from app.core.security import create_access_token
from app.models.rider import Rider, RiderStatus
from app.models.user import User, UserRole
from app.services.tracking_service import TrackingService
from tests.test_gps_input_integrity import gps, snapshot, send  # noqa: F401
from tests.test_document_uploads import submissions  # noqa: F401
from tests.test_private_documents import documents  # noqa: F401

COMMANDS = ["location", "heartbeat", "telemetry", "tracking", "online"]


@pytest.fixture
async def reporting(gps):
    client, db, ctx, redis = gps
    await db.execute(
        update(Rider)
        .where(Rider.id == ctx["rider_id"])
        .values(
            status=RiderStatus.ACTIVO,
            is_online=True,
            last_lat=10,
            last_lng=-66,
        )
    )
    await db.commit()
    return client, db, ctx, redis


async def command(client, ctx, operation):
    if operation == "online":
        return await client.patch(
            f"/api/v1/riders/{ctx['rider_id']}/online", params={"online": False}
        )
    return await send(client, ctx, operation, {"lat": 0, "lng": 0, "accuracy": 0})


@pytest.mark.parametrize("operation", COMMANDS)
@pytest.mark.parametrize(
    "role", [UserRole.CLIENTE, UserRole.AUDITOR, UserRole.OPERADOR, None]
)
@pytest.mark.parametrize("owner", [True, False])
async def test_non_reporting_roles_cannot_lookup_or_mutate_a_rider(
    reporting, operation, role, owner
):
    client, db, ctx, redis = reporting
    ctx["current"][0].role = role
    if not owner:
        ctx["current"][0].id = uuid4()
    before = await snapshot(db)
    queries = []

    def executed(*args):
        queries.append(args[2])

    engine = db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", executed)
    try:
        response = await command(client, ctx, operation)
    finally:
        event.remove(engine, "before_cursor_execute", executed)
    assert response.status_code == 403, response.text
    assert not queries
    assert await snapshot(db) == before
    redis.publish.assert_not_awaited()
    assert not tracking._update_windows


ALLOWED = [
    (UserRole.REPARTIDOR, True),
    (UserRole.GERENTE, True),
    (UserRole.GERENTE, False),
    (UserRole.SUPERADMIN, True),
    (UserRole.SUPERADMIN, False),
]


@pytest.mark.parametrize("operation", COMMANDS)
@pytest.mark.parametrize("role,owner", ALLOWED)
async def test_owner_and_management_keep_existing_reporting_results(
    reporting, operation, role, owner
):
    client, db, ctx, redis = reporting
    ctx["current"][0].role = role
    if not owner:
        ctx["current"][0].id = uuid4()
    response = await command(client, ctx, operation)
    assert response.status_code == 200, response.text
    row = (
        await db.execute(
            select(Rider.last_lat, Rider.last_lng, Rider.is_online, Rider.status).where(
                Rider.id == ctx["rider_id"]
            )
        )
    ).one()
    if operation == "online":
        assert response.json() == {"is_online": False}
        assert row == (10, -66, False, RiderStatus.ACTIVO)
    else:
        assert row == (0, 0, True, RiderStatus.ACTIVO)
    if operation == "tracking":
        assert redis.publish.await_count == 2
    else:
        redis.publish.assert_not_awaited()


@pytest.mark.parametrize("operation", COMMANDS)
async def test_rider_cannot_report_a_foreign_resource(reporting, operation):
    client, db, ctx, redis = reporting
    ctx["current"][0].role = UserRole.REPARTIDOR
    ctx["current"][0].id = uuid4()
    before = await snapshot(db)
    response = await command(client, ctx, operation)
    assert response.status_code == 403
    assert await snapshot(db) == before
    redis.publish.assert_not_awaited()
    assert not tracking._update_windows


@pytest.mark.parametrize("operation", COMMANDS)
@pytest.mark.parametrize(
    "role", [UserRole.CLIENTE, UserRole.AUDITOR, UserRole.OPERADOR]
)
async def test_mounted_auth_uses_database_role_even_with_a_signed_management_claim(
    reporting, operation, role
):
    _, db, ctx, redis = reporting
    uid = ctx["current"][0].id
    token = create_access_token(str(uid))
    claims = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    claims["role"] = "SUPERADMIN"
    token = jwt.encode(claims, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    await db.execute(update(User).where(User.id == uid).values(role=role))
    await db.commit()
    app = FastAPI()
    register_exception_handlers(app)
    for router in [riders.router, telemetry.router, tracking.router]:
        app.include_router(router, prefix="/api/v1")

    async def database():
        yield db

    async def tracker():
        return TrackingService(db, redis_client=redis)

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[tracking._get_tracking_service] = tracker
    before = await snapshot(db)
    queries = []

    def executed(*args):
        queries.append(args[2])

    engine = db.bind.sync_engine
    event.listen(engine, "before_cursor_execute", executed)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            headers={"Authorization": "Bearer " + token},
        ) as client:
            response = await command(client, ctx, operation)
    finally:
        event.remove(engine, "before_cursor_execute", executed)
    assert response.status_code == 403, response.text
    assert len(queries) == 1 and "FROM users" in queries[0]
    assert await snapshot(db) == before
    redis.publish.assert_not_awaited()
    assert not tracking._update_windows
