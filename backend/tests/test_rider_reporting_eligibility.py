"""Database checks for GPS writers and document eligibility."""

from unittest.mock import AsyncMock
from uuid import uuid4
from datetime import datetime
import pytest
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import load_only
from tests.test_document_review import ready_set, state
from tests.test_document_uploads import submissions  # noqa: F401
from tests.test_private_documents import documents  # noqa: F401
from app.api.v1.telemetry import rider_heartbeat
from app.models.rider import Rider, RiderStatus
from app.core.fleet_revision import assignment_revision
from app.models.rider_document import RiderDocument, DocumentStatus
from app.schemas.rider_location import HeartbeatRequest
from app.services.tracking_service import TrackingService
from app.services.document_review import ensure_rider_can_report_online


@pytest.mark.asyncio
@pytest.mark.parametrize("writer", ["telemetry", "tracking"])
@pytest.mark.parametrize(
    "status",
    [
        RiderStatus.PENDIENTE,
        RiderStatus.SUSPENDIDO,
        RiderStatus.INACTIVO,
        RiderStatus.ACTIVO,
        RiderStatus.OCUPADO,
    ],
)
async def test_invalid_reports_have_no_position_or_broadcast(
    submissions, writer, status
):
    _, db, ctx = submissions
    await db.execute(
        update(Rider)
        .where(Rider.id == ctx["rider_id"])
        .values(status=status, is_online=True)
    )
    await db.commit()
    service = TrackingService(db)
    service.broadcast_location_update = AsyncMock()
    with pytest.raises(HTTPException) as error:
        if writer == "telemetry":
            await rider_heartbeat(
                str(ctx["rider_id"]),
                HeartbeatRequest(lat=10, lng=-66),
                db,
                ctx["current"][0],
            )
        else:
            await service.record_location_update(ctx["rider_id"], 10, -66)
    assert error.value.status_code == 403
    expected = (
        RiderStatus.PENDIENTE
        if status in (RiderStatus.ACTIVO, RiderStatus.OCUPADO)
        else status
    )
    assert await state(db, ctx) == (expected, False)
    assert (
        await db.scalar(select(Rider.last_lat).where(Rider.id == ctx["rider_id"]))
        is None
    )
    service.broadcast_location_update.assert_not_awaited()
    assert not db.new


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [RiderStatus.ACTIVO, RiderStatus.OCUPADO])
async def test_ready_riders_can_report_during_delivery(submissions, status):
    _, db, ctx = submissions
    await ready_set(db, ctx, rider_status=status)
    await db.execute(
        update(RiderDocument).values(
            status=DocumentStatus.APROBADO, updated_at=datetime.utcnow()
        )
    )
    await db.commit()
    rider = await db.scalar(
        select(Rider)
        .options(load_only(Rider.id, Rider.status, Rider.is_online, Rider.approved_at))
        .where(Rider.id == ctx["rider_id"])
    )
    await ensure_rider_can_report_online(db, rider, allow_busy=True)
    assert rider.status == status
    await db.rollback()


@pytest.mark.asyncio
async def test_foreign_report_cannot_disconnect_owner(submissions):
    _, db, ctx = submissions
    ctx["current"][0].id = uuid4()
    await db.execute(
        update(Rider).where(Rider.id == ctx["rider_id"]).values(is_online=True)
    )
    await db.commit()
    with pytest.raises(HTTPException) as error:
        await rider_heartbeat(
            str(ctx["rider_id"]),
            HeartbeatRequest(lat=10, lng=-66),
            db,
            ctx["current"][0],
        )
    assert error.value.status_code == 403
    assert (await state(db, ctx))[1] is True


@pytest.mark.asyncio
async def test_unknown_rider_no_location_or_broadcast(submissions):
    _, db, _ = submissions
    service = TrackingService(db)
    service.broadcast_location_update = AsyncMock()
    with pytest.raises(HTTPException) as error:
        await service.record_location_update(uuid4(), 10, -66)
    assert error.value.status_code == 404
    assert not db.new
    service.broadcast_location_update.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        RiderStatus.ACTIVO,
        RiderStatus.OCUPADO,
        RiderStatus.SUSPENDIDO,
        RiderStatus.INACTIVO,
    ],
)
async def test_vehicle_change_preserves_closed_status(submissions, status):
    from app.api.v1.riders import update_my_rider_profile, RiderUpdate
    from app.models.audit_log import AuditLog
    from app.models.user import User

    _, db, ctx = submissions
    connection = await db.connection()
    await connection.run_sync(
        lambda conn: conn.connection.dbapi_connection.create_function(
            "AsEWKB", 1, lambda value: None
        )
    )
    default = AuditLog.__table__.c.id.server_default
    try:
        AuditLog.__table__.c.id.server_default = None
        await connection.run_sync(AuditLog.__table__.create)
    finally:
        AuditLog.__table__.c.id.server_default = default
    user = await db.get(User, ctx["current"][0].id)
    await ready_set(db, ctx, rider_status=status, online=True)
    await db.execute(
        update(RiderDocument).values(
            status=DocumentStatus.APROBADO, updated_at=datetime.utcnow()
        )
    )
    await db.commit()
    result = await update_my_rider_profile(
        RiderUpdate(
            vehicle_plate="NEW-123",
            expected_assignment_revision=assignment_revision(
                await db.scalar(select(Rider).where(Rider.id == ctx["rider_id"]))
            ),
        ),
        db,
        user,
    )
    expected = (
        RiderStatus.PENDIENTE
        if status in (RiderStatus.ACTIVO, RiderStatus.OCUPADO)
        else status
    )
    assert await state(db, ctx) == (expected, False)
    assert result["status"] == expected.value
    assert result["is_online"] is False
    assert set((await db.scalars(select(RiderDocument.status))).all()) == {
        DocumentStatus.RECHAZADO
    }
    audit = await db.scalar(select(AuditLog))
    assert audit.new_values["status_changed_to"] == expected.value


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [RiderStatus.ACTIVO, RiderStatus.OCUPADO])
@pytest.mark.parametrize("legacy", [False, True])
async def test_ready_telemetry_updates_coordinates_without_changing_job_status(
    submissions, status, legacy
):
    _, db, ctx = submissions
    await ready_set(db, ctx, rider_status=status)
    await db.execute(
        update(RiderDocument).values(
            status=DocumentStatus.APROBADO, updated_at=datetime.utcnow()
        )
    )
    connection = await db.connection()

    def geo_functions(conn):
        conn.connection.dbapi_connection.create_function(
            "AsEWKB", 1, lambda value: None
        )
        conn.connection.dbapi_connection.create_function(
            "ST_MakePoint", 2, lambda lng, lat: None
        )
        conn.connection.dbapi_connection.create_function(
            "ST_SetSRID", 2, lambda point, srid: None
        )

    await connection.run_sync(geo_functions)
    await db.commit()
    if legacy:
        from app.api.v1.riders import update_heartbeat

        result = await update_heartbeat(
            str(ctx["rider_id"]),
            HeartbeatRequest(lat=10, lng=-66),
            db,
            ctx["current"][0],
        )
    else:
        result = await rider_heartbeat(
            str(ctx["rider_id"]),
            HeartbeatRequest(lat=10, lng=-66),
            db,
            ctx["current"][0],
        )
    assert result["status"] == "ok"
    assert await state(db, ctx) == (status, True)
    assert (
        await db.execute(
            select(Rider.last_lat, Rider.last_lng).where(Rider.id == ctx["rider_id"])
        )
    ).one() == (10, -66)


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [RiderStatus.ACTIVO, RiderStatus.OCUPADO])
@pytest.mark.parametrize("assigned", [False, True])
async def test_legacy_heartbeat_avoids_vehicle_graph_and_preserves_assignment_money_and_job(
    submissions, status, assigned
):
    from sqlalchemy import event
    from app.api.v1.riders import update_heartbeat
    from app.models.vehicle import Vehicle

    _, db, ctx = submissions
    await ready_set(db, ctx, rider_status=status)
    await db.execute(
        update(RiderDocument).values(
            status=DocumentStatus.APROBADO, updated_at=datetime.utcnow()
        )
    )
    vehicle_id = None
    if assigned:
        vehicle = Vehicle(
            type="MOTO",
            plate="CAP298" + uuid4().hex[:8],
            model="Capacity fixture",
            color="Blue",
            year=2025,
            rider_id=ctx["current"][0].id,
        )
        db.add(vehicle)
        await db.flush()
        vehicle_id = vehicle.id
        await db.execute(
            update(Rider)
            .where(Rider.id == ctx["rider_id"])
            .values(assigned_vehicle_id=vehicle_id)
        )
    connection = await db.connection()

    def geo_functions(conn):
        for name, count in [("AsEWKB", 1), ("ST_MakePoint", 2), ("ST_SetSRID", 2)]:
            conn.connection.dbapi_connection.create_function(
                name, count, lambda *values: None
            )

    await connection.run_sync(geo_functions)
    await db.commit()
    protected = select(
        Rider.assigned_vehicle_id,
        Rider.wallet_balance,
        Rider.pending_balance,
        Rider.version,
    ).where(Rider.id == ctx["rider_id"])
    before = (await db.execute(protected)).one()
    db.sync_session.expunge_all()
    statements = []

    def observe(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement.lower())

    engine = db.sync_session.bind
    event.listen(engine, "before_cursor_execute", observe)
    try:
        result = await update_heartbeat(
            str(ctx["rider_id"]),
            HeartbeatRequest(lat=10, lng=-66),
            db,
            ctx["current"][0],
        )
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    assert (
        set(result) == {"status", "message", "timestamp"} and result["status"] == "ok"
    )
    assert (await state(db, ctx)) == (status, True)
    assert (
        await db.execute(
            select(Rider.last_lat, Rider.last_lng).where(Rider.id == ctx["rider_id"])
        )
    ).one() == (10, -66)
    assert (await db.execute(protected)).one() == before
    assert before[0] == vehicle_id
    assert statements and not any(
        "vehicles." in q or "join vehicles" in q or "from vehicles" in q
        for q in statements
    ), statements


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [RiderStatus.ACTIVO, RiderStatus.OCUPADO])
@pytest.mark.parametrize("online", [None, False, True])
async def test_reporting_refresh_uses_one_parent_select_and_preserves_pending_fields(
    submissions, status, online
):
    from sqlalchemy import event, inspect
    from sqlalchemy.orm import raiseload

    _, db, ctx = submissions
    await ready_set(db, ctx, rider_status=status, online=online)
    await db.execute(
        update(RiderDocument).values(
            status=DocumentStatus.APROBADO, updated_at=datetime.utcnow()
        )
    )
    await db.commit()
    rider = await db.scalar(
        select(Rider)
        .options(
            load_only(
                Rider.id, Rider.status, Rider.is_online, Rider.approved_at, Rider.notes
            ),
            raiseload("*"),
        )
        .where(Rider.id == ctx["rider_id"])
    )
    rider.notes = "pending-caller-note"
    statements = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(" ".join(statement.lower().split()))

    engine = db.sync_session.bind
    event.listen(engine, "before_cursor_execute", capture)
    try:
        with db.no_autoflush:
            await ensure_rider_can_report_online(db, rider, allow_busy=True)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    parent = [q for q in statements if q.startswith("select ") and " from riders " in q]
    assert len(parent) == 1, parent
    assert rider.status == status and rider.is_online is online
    assert (
        rider.notes == "pending-caller-note"
        and inspect(rider).attrs.notes.history.has_changes()
    )
    assert not inspect(rider).attrs.status.history.has_changes()
    assert not inspect(rider).attrs.is_online.history.has_changes()
    await db.rollback()


@pytest.mark.asyncio
async def test_reporting_refresh_rejects_stale_suspension_without_committing_payload(
    submissions,
):
    from sqlalchemy.orm import raiseload

    _, db, ctx = submissions
    await ready_set(db, ctx, rider_status=RiderStatus.ACTIVO, online=True)
    rider = await db.scalar(
        select(Rider)
        .options(
            load_only(
                Rider.id, Rider.status, Rider.is_online, Rider.approved_at, Rider.notes
            ),
            raiseload("*"),
        )
        .where(Rider.id == ctx["rider_id"])
    )
    await db.execute(
        update(Rider)
        .where(Rider.id == rider.id)
        .values(status=RiderStatus.SUSPENDIDO)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    assert rider.status == RiderStatus.ACTIVO
    with pytest.raises(HTTPException) as error:
        await ensure_rider_can_report_online(db, rider, allow_busy=True)
    assert error.value.status_code == 403 and rider.status == RiderStatus.SUSPENDIDO
    assert await state(db, ctx) == (RiderStatus.SUSPENDIDO, False)
    assert await db.scalar(select(Rider.last_lat).where(Rider.id == rider.id)) is None


@pytest.mark.asyncio
async def test_reporting_refresh_missing_parent_preserves_404_without_commit(
    submissions,
):
    from unittest.mock import patch

    _, db, ctx = submissions
    rider = Rider(id=uuid4(), user_id=ctx["current"][0].id, status=RiderStatus.ACTIVO)
    with patch.object(db, "commit", wraps=db.commit) as commit:
        with pytest.raises(HTTPException) as error:
            await ensure_rider_can_report_online(db, rider, allow_busy=True)
        assert error.value.status_code == 404
        commit.assert_not_awaited()
