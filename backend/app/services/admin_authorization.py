"""Recheck an admin snapshot after waits without acquiring another User lock."""

from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, UserRole


@dataclass(frozen=True)
class AdminAuthorization:
    user_id: UUID
    token_version: int
    role: UserRole

    @classmethod
    def capture(cls, user: User) -> "AdminAuthorization":
        if user.role not in (UserRole.SUPERADMIN, UserRole.GERENTE):
            raise HTTPException(403, "No tienes permisos para administrar usuarios")
        return cls(user.id, user.token_version, user.role)

    async def verify(
        self, db: AsyncSession, *, target_role: UserRole | None = None
    ) -> None:
        # Read columns, not an ORM identity that another refresh can mutate.
        # A non-locking read avoids actor/target and vehicle/User lock cycles.
        with db.no_autoflush:
            live = (
                await db.execute(
                    select(User.token_version, User.role, User.is_active).where(
                        User.id == self.user_id
                    )
                )
            ).one_or_none()
        if (
            live is None
            or not live.is_active
            or live.token_version != self.token_version
        ):
            raise HTTPException(401, "Credenciales no vigentes")
        if live.role != self.role:
            raise HTTPException(403, "Los permisos del administrador cambiaron")
        if target_role == UserRole.SUPERADMIN and self.role != UserRole.SUPERADMIN:
            raise HTTPException(
                403, "Solo un superadmin puede administrar cuentas superadmin"
            )
