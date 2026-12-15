"""
Delivery360 - User CRUD Operations
"""

from typing import Optional, List
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import inspect, select
from app.crud.base import CRUDBase
from app.models.user import User, UserRole
from app.schemas.user import UserCreate, UserUpdate
from app.core.security import get_password_hash
from app.core.password_work import run_password_work
from app.services.token_revocation import revoke_user_tokens
from app.services.user_emails import claim_email, find_email_account, flush_email_change
from app.services.user_revision import lock_user


def require_clean_session(db: AsyncSession) -> None:
    """Refuse caller-owned pending changes without flushing or discarding them."""
    if db.new or db.deleted or any(db.is_modified(row) for row in db.dirty):
        raise HTTPException(
            status_code=409,
            detail="Guarde o descarte los cambios pendientes antes de modificar credenciales",
        )


def credential_target(db: AsyncSession, user: User):
    require_clean_session(db)
    state = inspect(user)
    if (
        not state.persistent
        or state.session is not db.sync_session
        or state.identity is None
    ):
        raise HTTPException(status_code=409, detail="Recargue la cuenta en esta sesión")
    # The identity does not lazy-load expired scalar attributes.
    return state.identity[0]


class CRUDUser(CRUDBase[User, UserCreate, UserUpdate]):
    """CRUD operations for User model"""

    def __init__(self):
        super().__init__(User)

    async def get_by_email(self, db: AsyncSession, email: str) -> Optional[User]:
        """Resolve canonical email without guessing among historical duplicates."""
        return await find_email_account(db, email)

    async def get_by_role(
        self, db: AsyncSession, role: UserRole, skip: int = 0, limit: int = 100
    ) -> List[User]:
        """Get users by role"""
        result = await db.execute(
            select(User).where(User.role == role).offset(skip).limit(limit)
        )
        return list(result.scalars().all())

    async def create_with_password(self, db: AsyncSession, obj_in: UserCreate) -> User:
        """Trusted adapter: canonical email claim, bounded hash and atomic commit."""
        require_clean_session(db)
        try:
            email = await claim_email(db, obj_in.email)
            hashed = await run_password_work(get_password_hash, obj_in.password)
            db_obj = User(
                email=email,
                first_name=obj_in.first_name,
                last_name=obj_in.last_name,
                hashed_password=hashed,
                role=obj_in.role,
                phone=obj_in.phone,
                is_active=True,
            )
            db.add(db_obj)
            await flush_email_change(db)
            await db.commit()
            await db.refresh(db_obj)
            return db_obj
        except BaseException:
            await db.rollback()
            raise

    async def update_password(
        self, db: AsyncSession, db_obj: User, new_password: str
    ) -> User:
        """Lock live credentials before yielding; only strings enter the worker."""
        uid = credential_target(db, db_obj)
        try:
            current = await lock_user(db, uid)
            current.hashed_password = await run_password_work(
                get_password_hash, new_password
            )
            current.reset_token = current.reset_token_expires = None
            await revoke_user_tokens(db, uid)
            await db.commit()
            await db.refresh(current)
            return current
        except BaseException:
            await db.rollback()
            raise

    async def deactivate(self, db: AsyncSession, db_obj: User) -> User:
        """Deactivate once under the row lock and retire outstanding tokens."""
        uid = credential_target(db, db_obj)
        try:
            current = await lock_user(db, uid)
            if current.is_active:
                current.is_active = False
                await revoke_user_tokens(db, uid)
            await db.commit()
            await db.refresh(current)
            return current
        except BaseException:
            await db.rollback()
            raise


# Singleton instance
user = CRUDUser()
