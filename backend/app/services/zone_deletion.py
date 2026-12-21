"""One transaction for deletion and acknowledgement; no automatic POST replay."""

import hashlib
import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User, UserRole
from app.models.zone_deletion import ZoneDeletionReceipt

WRITERS = (UserRole.SUPERADMIN, UserRole.GERENTE)
PRIVATE = {"Cache-Control": "private, no-store"}


def receipt_view(row: ZoneDeletionReceipt) -> dict:
    if (
        not re.fullmatch(r"[a-f0-9]{64}", row.metadata_revision)
        or not isinstance(row.created_at, datetime)
        or row.created_at.tzinfo is not None
    ):
        raise HTTPException(409, "El comprobante requiere revisión", headers=PRIVATE)
    return dict(
        version=1,
        request_key=str(row.request_key),
        actor_id=str(row.actor_id),
        zone_id=str(row.zone_id),
        metadata_revision=row.metadata_revision,
        created_at=row.created_at.isoformat() + "Z",
        result=dict(
            id=str(row.zone_id),
            message="Zona eliminada exitosamente",
            metadata_revision=row.metadata_revision,
        ),
    )


async def reauthorize(db: AsyncSession, actor_id: UUID, version: int) -> None:
    actor = await db.scalar(
        select(User)
        .where(User.id == actor_id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    if actor is None or not actor.is_active or actor.token_version != version:
        raise HTTPException(401, "Sesión no disponible", headers=PRIVATE)
    if actor.role not in WRITERS:
        raise HTTPException(403, "Acceso de configuración denegado", headers=PRIVATE)


async def delete_receipted(
    db: AsyncSession,
    actor_id: UUID,
    version: int,
    key: UUID,
    zone_id: UUID,
    revision: str,
    remove: Callable[[], Awaitable[dict]],
) -> dict:
    lock = int.from_bytes(
        hashlib.sha256(
            b"delivery360-zone-delete-v1:" + actor_id.bytes + key.bytes
        ).digest()[:8],
        "big",
        signed=True,
    )
    await db.execute(select(func.pg_advisory_xact_lock(lock)))
    row = await db.get(ZoneDeletionReceipt, (actor_id, key), populate_existing=True)
    if row is not None:
        await reauthorize(db, actor_id, version)
        if row.zone_id != zone_id or row.metadata_revision != revision:
            raise HTTPException(
                409,
                dict(
                    code="ZONE_DELETION_KEY_CONFLICT",
                    message="La clave identifica otra solicitud",
                ),
                headers=PRIVATE,
            )
        return receipt_view(row)
    await remove()
    await db.flush()
    # Resource locks precede this shared account lock, as in order receipts.
    await reauthorize(db, actor_id, version)
    row = ZoneDeletionReceipt(
        actor_id=actor_id, request_key=key, zone_id=zone_id, metadata_revision=revision
    )
    db.add(row)
    await db.flush()
    return receipt_view(row)


async def read_receipt(
    db: AsyncSession, actor_id: UUID, version: int, key: UUID
) -> dict:
    row = await db.scalar(
        select(ZoneDeletionReceipt)
        .join(User, User.id == ZoneDeletionReceipt.actor_id)
        .where(
            ZoneDeletionReceipt.actor_id == actor_id,
            ZoneDeletionReceipt.request_key == key,
            User.is_active.is_(True),
            User.token_version == version,
            User.role.in_(WRITERS),
        )
    )
    if row is None:
        raise HTTPException(404, "Comprobante no disponible", headers=PRIVATE)
    return receipt_view(row)
