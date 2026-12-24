"""Opt-in sparse edits: receipt, inventory and audit commit or roll back together."""

import hashlib
from datetime import timezone
from uuid import UUID
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.vehicle_change import canonical, digest, snapshot_digest
from app.core.vehicle_revision import (
    ensure_vehicle_edit_revision,
    vehicle_edit_revision,
)
from app.models.audit_log import AuditLog
from app.models.user import User
from app.models.vehicle import Vehicle, utc_now_naive
from app.models.vehicle_change import VehicleChange
from app.schemas.vehicle_change import (
    VehicleAdministrativePatch,
    VehicleAdministrativeState,
    VehicleChangeOriginal,
)
from app.services.fleet_assignment import lock_vehicles, ensure_vehicle_unassigned
from app.services.vehicle_creation import authorize, PRIVATE
from app.services.vehicle_inventory_audit import (
    inventory_snapshot,
    record_inventory_change,
)

FIELDS = ("model", "color", "year", "insurance_expiry", "notes")


def state(vehicle: Vehicle) -> dict:
    return VehicleAdministrativeState.model_validate(
        {k: getattr(vehicle, k) for k in FIELDS}
    ).model_dump(mode="json")


def view(receipt: VehicleChange) -> dict:
    try:
        raw = receipt.original_snapshot
        if not isinstance(raw, dict):
            raise ValueError("Invalid snapshot")
        original = VehicleChangeOriginal.model_validate(raw).model_dump(mode="json")
        payload = dict(
            expected_revision=original["expected_revision"], changes=original["changes"]
        )
        expected_after = {**original["before"], **original["changes"]}
        if (
            original != raw
            or expected_after != original["after"]
            or digest(receipt.vehicle_id, payload) != receipt.payload_sha256
            or snapshot_digest(original) != receipt.original_sha256
        ):
            raise ValueError("Invalid original")
    except (ValueError, TypeError, ValidationError) as exc:
        raise HTTPException(
            status_code=409,
            detail="El comprobante del cambio requiere revisión",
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


async def check_actor(db: AsyncSession, actor: UUID, version: int) -> User:
    # Read after the vehicle wait without retaining a lock across audit waits.
    user = await db.scalar(
        select(User).where(User.id == actor).execution_options(populate_existing=True)
    )
    if user is None or not user.is_active or user.token_version != version:
        raise HTTPException(
            status_code=401, detail="Sesión no disponible", headers=PRIVATE
        )
    if user.role not in {"SUPERADMIN", "GERENTE"}:
        raise HTTPException(
            status_code=403, detail="Acceso de flota denegado", headers=PRIVATE
        )
    return user


async def change(
    db: AsyncSession,
    actor: UUID,
    version: int,
    key: UUID,
    vehicle_id: UUID,
    payload: dict,
) -> dict:
    intent = canonical(payload)
    fingerprint = digest(vehicle_id, intent)
    lock = int.from_bytes(
        hashlib.sha256(
            b"delivery360-vehicle-change-v1:" + actor.bytes + key.bytes
        ).digest()[:8],
        "big",
        signed=True,
    )
    await db.execute(select(func.pg_advisory_xact_lock(lock)))
    receipt = await db.get(VehicleChange, (actor, key), populate_existing=True)
    if receipt is not None:
        await authorize(db, actor, version)
        if receipt.vehicle_id != vehicle_id or receipt.payload_sha256 != fingerprint:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "VEHICLE_CHANGE_KEY_CONFLICT",
                    "message": "La clave identifica otra solicitud de cambio",
                },
                headers=PRIVATE,
            )
        return view(receipt)
    vehicle = (await lock_vehicles(db, {vehicle_id}))[vehicle_id]
    user = await check_actor(db, actor, version)
    ensure_vehicle_edit_revision(vehicle, intent["expected_revision"])
    try:
        before = state(vehicle)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(
            status_code=409,
            detail="La ficha requiere revisión antes de usar este protocolo",
            headers=PRIVATE,
        ) from exc
    changes = VehicleAdministrativePatch.model_validate(intent["changes"]).model_dump(
        exclude_unset=True
    )
    if any(
        getattr(vehicle, k) != value
        for k, value in changes.items()
        if k in {"model", "year", "insurance_expiry"}
    ):
        await ensure_vehicle_unassigned(db, vehicle)
    audit_before = inventory_snapshot(vehicle)
    for field, value in changes.items():
        setattr(vehicle, field, value)
    vehicle.updated_at = utc_now_naive()
    await db.flush()
    event_id = await record_inventory_change(
        db,
        user,
        vehicle_id=vehicle.id,
        before=audit_before,
        after=inventory_snapshot(vehicle),
    )
    if event_id is not None:
        await db.execute(
            update(AuditLog)
            .where(AuditLog.id == event_id)
            .values(
                request_method="POST",
                request_path=f"/api/v1/vehicles/{vehicle_id}/changes",
                status_code=201,
            )
        )
        await db.flush()
    # Final shared actor lock binds permissions to commit, after all waits.
    await authorize(db, actor, version)
    original = VehicleChangeOriginal(
        expected_revision=intent["expected_revision"],
        result_revision=vehicle_edit_revision(vehicle),
        changes=VehicleAdministrativePatch.model_validate(intent["changes"]),
        before=VehicleAdministrativeState.model_validate(before),
        after=VehicleAdministrativeState.model_validate(state(vehicle)),
    ).model_dump(mode="json")
    receipt = VehicleChange(
        actor_id=actor,
        request_key=key,
        vehicle_id=vehicle_id,
        payload_sha256=fingerprint,
        original_sha256=snapshot_digest(original),
        original_snapshot=original,
    )
    db.add(receipt)
    await db.flush()
    return view(receipt)


async def read(db: AsyncSession, actor: UUID, version: int, key: UUID) -> dict:
    await authorize(db, actor, version)
    receipt = await db.get(VehicleChange, (actor, key), populate_existing=True)
    if receipt is None:
        raise HTTPException(
            status_code=404,
            detail="Comprobante no encontrado para esta cuenta",
            headers=PRIVATE,
        )
    return view(receipt)
