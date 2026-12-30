"""Read-only recovery of an original actor's financial request reference."""

from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import require_role
from app.core.database import get_db
from app.models.user import User, UserRole
from app.services.financial_request_lookup import RequestKind, lookup

router = APIRouter(prefix="/financial-requests", tags=["Financial Request Recovery"])


@router.get("/orders/{order_id}/{kind}/{request_key}")
async def find_request(
    order_id: UUID,
    kind: RequestKind,
    request_key: UUID,
    response: Response,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(
        require_role(
            UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR, UserRole.AUDITOR
        )
    ),
):
    response.headers["Cache-Control"] = "no-store"
    return await lookup(db, actor, order_id, kind, request_key)
