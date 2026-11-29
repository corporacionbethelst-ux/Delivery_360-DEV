"""Create once for the same actor/key/payload, inside the caller's transaction.

PostgreSQL's actor row lock serializes keyed creations by that actor. The receipt
and shift commit together, and the composite primary key is a second guard.
Authorization belongs to the HTTP caller and is checked on every attempt.
"""

import hashlib
import json
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.shift_rules import (
    create_scheduled_shift,
    schedule_columns,
    validate_notes,
)
from app.models.shift import Shift
from app.models.rider import Rider
from app.models.shift_creation import ShiftCreation
from app.models.user import User


def parse_creation_key(value: str) -> UUID:
    if not isinstance(value, str) or len(value) not in (32, 36):
        raise HTTPException(status_code=422, detail="Idempotency-Key debe ser un UUID")
    try:
        return UUID(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail="Idempotency-Key debe ser un UUID"
        ) from exc


def creation_digest(
    rider_id: UUID,
    start: datetime,
    end: datetime | None,
    notes: str | None,
    zone: str | None,
) -> str:
    validate_notes(notes)
    normalized, _, end_time = schedule_columns(start, end)
    # Use effective persisted schedule, so equivalent UTC offsets/default end
    # have the same identity. Zone is retained in the identity despite the legacy
    # endpoint deriving the displayed zone from the rider, not this input.
    payload = {
        "v": 1,
        "rider": str(rider_id),
        "start": normalized.isoformat(),
        "end": end_time.isoformat(),
        "notes": notes,
        "zone": zone,
    }
    return hashlib.sha256(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


async def create_keyed_shift(
    db: AsyncSession,
    actor_id: UUID,
    request_key: UUID,
    rider_id: UUID,
    start: datetime,
    end: datetime | None,
    notes: str | None,
    zone: str | None,
) -> Shift:
    digest = creation_digest(rider_id, start, end, notes, zone)
    if (
        await db.scalar(select(User.id).where(User.id == actor_id).with_for_update())
        is None
    ):
        raise HTTPException(status_code=401, detail="Identidad no disponible")
    receipt = await db.get(
        ShiftCreation, (actor_id, request_key), populate_existing=True
    )
    if receipt is not None:
        if receipt.payload_sha256 != digest:
            raise HTTPException(
                status_code=409, detail="La clave ya identifica otra programación"
            )
        shift = await db.get(Shift, receipt.shift_id, populate_existing=True)
        if shift is None:
            # Never treat a missing or damaged result as permission to recreate.
            raise HTTPException(
                status_code=409, detail="El comprobante del turno requiere revisión"
            )
        return shift
    # Coordinate with permanent rider deletion. Actor -> Rider is the lock order;
    # a deletion that won first must return 404, not fail later at the FK insert.
    if (
        await db.scalar(select(Rider.id).where(Rider.id == rider_id).with_for_update())
        is None
    ):
        raise HTTPException(status_code=404, detail="Repartidor no encontrado")
    shift = await create_scheduled_shift(db, rider_id, start, end, notes)
    db.add(
        ShiftCreation(
            actor_id=actor_id,
            request_key=request_key,
            payload_sha256=digest,
            shift_id=shift.id,
        )
    )
    await db.flush()
    return shift


async def ensure_rider_deletable(db: AsyncSession, rider_id: UUID) -> None:
    """Retain receipted shifts and coordinate deletion with new keyed creates.

    The caller must keep this rider lock until its DELETE commits or rolls back.
    There is no automatic suspension or deletion of a receipt.
    """
    if (
        await db.scalar(select(Rider.id).where(Rider.id == rider_id).with_for_update())
        is None
    ):
        raise HTTPException(status_code=404, detail="Repartidor no encontrado")
    receipt = await db.scalar(
        select(ShiftCreation.shift_id)
        .join(Shift, Shift.id == ShiftCreation.shift_id)
        .where(Shift.rider_id == rider_id)
        .limit(1)
    )
    if receipt is not None:
        raise HTTPException(
            status_code=409,
            detail="El repartidor tiene turnos con comprobante conservado. Revisa o suspende su perfil; no se eliminó su historial.",
        )
