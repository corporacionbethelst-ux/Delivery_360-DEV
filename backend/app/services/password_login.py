"""Verify only strings in a worker, then recheck the credential snapshot in SQL."""

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.password_work import run_password_work as run_in_threadpool

from app.models.user import User


async def verify_login_password(
    db: AsyncSession,
    user: User,
    password: str,
    verifier: Callable[[str, str], bool],
) -> User | None:
    # Capture before yielding: neither an ORM object nor its session crosses
    # the thread boundary, and a refresh must not bless a different password.
    uid, hashed, version = user.id, user.hashed_password, user.token_version
    email, role, active = user.email, user.role, user.is_active
    if not await run_in_threadpool(verifier, password, hashed):
        return None
    # populate_existing would otherwise erase the caller's unflushed changes.
    # Authentication must neither flush them nor silently discard them.
    if db.is_modified(user):
        return None
    return await db.scalar(
        select(User)
        .where(
            User.id == uid,
            User.hashed_password == hashed,
            User.token_version == version,
            User.email == email,
            User.role == role,
            User.is_active == active,
        )
        .execution_options(populate_existing=True)
    )
