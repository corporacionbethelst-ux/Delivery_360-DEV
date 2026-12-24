"""Actor/key serialisation and original receipts inside the caller transaction."""

import hashlib
from collections.abc import Awaitable, Callable
from datetime import timezone
from uuid import UUID
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.vehicle_creation import canonical, digest
from app.models.user import User
from app.models.vehicle_creation import VehicleCreation

PRIVATE = {"Cache-Control": "private, no-store", "Vary": "Authorization"}


async def authorize(db: AsyncSession, actor: UUID, version: int):
    user = await db.scalar(
        select(User)
        .where(User.id == actor)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    if user is None or not user.is_active or user.token_version != version:
        raise HTTPException(
            status_code=401, detail="Sesión no disponible", headers=PRIVATE
        )
    if user.role not in {"SUPERADMIN", "GERENTE"}:
        raise HTTPException(
            status_code=403, detail="Acceso de flota denegado", headers=PRIVATE
        )


def view(receipt: VehicleCreation) -> dict:
    try:
        snapshot = receipt.original_snapshot
        if not isinstance(snapshot, dict):
            raise ValueError("Invalid snapshot")
        original = canonical(snapshot)
        if (
            original != receipt.original_snapshot
            or digest(original) != receipt.payload_sha256
        ):
            raise ValueError("Invalid original")
    except (ValueError, TypeError, ValidationError) as exc:
        raise HTTPException(
            status_code=409,
            detail="El comprobante del vehículo requiere revisión",
            headers=PRIVATE,
        ) from exc
    return dict(
        version=1,
        actor_id=str(receipt.actor_id),
        request_key=str(receipt.request_key),
        vehicle_id=str(receipt.vehicle_id),
        created_at=receipt.created_at.replace(tzinfo=timezone.utc)
        .isoformat()
        .replace("+00:00", "Z"),
        original=original,
        current_state_verified=False,
    )


async def create(
    db: AsyncSession,
    actor: UUID,
    version: int,
    key: UUID,
    payload: dict,
    insert: Callable[[], Awaitable[UUID]],
) -> dict:
    original = canonical(payload)
    fingerprint = digest(original)
    lock = int.from_bytes(
        hashlib.sha256(
            b"delivery360-vehicle-create-v1:" + actor.bytes + key.bytes
        ).digest()[:8],
        "big",
        signed=True,
    )
    await db.execute(select(func.pg_advisory_xact_lock(lock)))
    receipt = await db.get(VehicleCreation, (actor, key), populate_existing=True)
    if receipt is not None:
        await authorize(db, actor, version)
        if receipt.payload_sha256 != fingerprint:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "VEHICLE_CREATION_KEY_CONFLICT",
                    "message": "La clave identifica otro registro de vehículo",
                },
                headers=PRIVATE,
            )
        return view(receipt)
    vehicle_id = await insert()
    # Recheck under a shared actor lock after plate/audit waits and before commit.
    # A revoked role/session rolls back vehicle, audit and receipt together.
    await authorize(db, actor, version)
    receipt = VehicleCreation(
        actor_id=actor,
        request_key=key,
        vehicle_id=vehicle_id,
        payload_sha256=fingerprint,
        original_snapshot=original,
    )
    db.add(receipt)
    await db.flush()
    return view(receipt)


async def read(db: AsyncSession, actor: UUID, version: int, key: UUID) -> dict:
    await authorize(db, actor, version)
    receipt = await db.get(VehicleCreation, (actor, key), populate_existing=True)
    if receipt is None:
        raise HTTPException(
            status_code=404,
            detail="Comprobante no encontrado para esta cuenta",
            headers=PRIVATE,
        )
    return view(receipt)
