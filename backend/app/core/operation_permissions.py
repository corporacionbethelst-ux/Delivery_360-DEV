"""Shared access policy for operational orders and deliveries.

Customers have no ownership relation in the current operational API. They must
not inherit staff access merely because they are authenticated.
"""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.rider import Rider
from app.models.user import User, UserRole

OPERATIONS_STAFF = frozenset((UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR))


def ensure_operation_role(user: User, *, write: bool = False) -> None:
    allowed = OPERATIONS_STAFF | {UserRole.REPARTIDOR}
    if not write:
        allowed = allowed | {UserRole.AUDITOR}
    if user.role not in allowed:
        raise HTTPException(status_code=403, detail="Acceso operativo denegado")


def ensure_rider_reporting_role(user: User) -> None:
    """Location and availability reporting belongs to riders and management."""
    if user.role not in (
        UserRole.REPARTIDOR,
        UserRole.GERENTE,
        UserRole.SUPERADMIN,
    ):
        raise HTTPException(
            status_code=403,
            detail="No autorizado para reportar ubicación o conexión",
        )


def ensure_rider_reporting_access(user: User, rider: Rider) -> None:
    """A rider reports only its own profile; management retains staff access."""
    ensure_rider_reporting_role(user)
    if user.role == UserRole.REPARTIDOR and rider.user_id != user.id:
        raise HTTPException(
            status_code=403,
            detail="No tienes permiso para reportar este repartidor",
        )


async def ensure_rider_resource_access(
    db: AsyncSession, user: User, assigned_rider_id, *, write: bool = False
) -> None:
    """Allow staff, read-only auditors, or the assigned rider; deny all others."""
    ensure_operation_role(user, write=write)
    if user.role != UserRole.REPARTIDOR:
        return
    result = await db.execute(select(Rider).where(Rider.user_id == user.id))
    rider = result.scalar_one_or_none()
    if (
        rider is None
        or assigned_rider_id is None
        or str(rider.id) != str(assigned_rider_id)
    ):
        raise HTTPException(
            status_code=403, detail="No tienes permiso para acceder a este recurso"
        )
