"""Actor-bound lookup of immutable financial requests; never mutate money."""

from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Select, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer_collection import CustomerCollection, CustomerCollectionReview
from app.models.customer_refund import CustomerRefund, CustomerRefundEvent
from app.models.user import User, UserRole

RequestKind = Literal[
    "collection_declare", "collection_review", "refund_request", "refund_event"
]
READ_ROLES = {
    UserRole.SUPERADMIN,
    UserRole.GERENTE,
    UserRole.OPERADOR,
    UserRole.AUDITOR,
}


async def lookup(
    db: AsyncSession, actor: User, order_id: UUID, kind: RequestKind, request_key: UUID
):
    if actor.role not in READ_ROLES:
        raise HTTPException(
            403,
            "Acceso financiero no autorizado",
            headers={"Cache-Control": "no-store"},
        )
    c, r = CustomerCollection, CustomerCollectionReview
    f, e = CustomerRefund, CustomerRefundEvent
    empty = literal(None)
    query: Select[Any]
    if kind == "collection_declare":
        key_column, owner = c.request_key, c.declared_by
        query = select(
            c.id.label("record_id"),
            c.id.label("collection_id"),
            empty.label("refund_id"),
            empty.label("action"),
            empty.label("revision"),
        ).select_from(c)
    elif kind == "collection_review":
        key_column, owner = r.request_key, r.reviewed_by
        query = (
            select(
                r.id.label("record_id"),
                c.id.label("collection_id"),
                empty.label("refund_id"),
                empty.label("action"),
                empty.label("revision"),
            )
            .select_from(r)
            .join(c, r.collection_id == c.id)
        )
    elif kind == "refund_request":
        key_column, owner = f.request_key, f.requested_by
        query = (
            select(
                f.id.label("record_id"),
                c.id.label("collection_id"),
                f.id.label("refund_id"),
                empty.label("action"),
                empty.label("revision"),
            )
            .select_from(f)
            .join(c, f.collection_id == c.id)
        )
    elif kind == "refund_event":
        key_column, owner = e.request_key, e.actor_id
        query = (
            select(
                e.id.label("record_id"),
                c.id.label("collection_id"),
                f.id.label("refund_id"),
                e.kind.label("action"),
                e.revision.label("revision"),
            )
            .select_from(e)
            .join(f, e.refund_id == f.id)
            .join(c, f.collection_id == c.id)
        )
    else:
        raise HTTPException(
            404,
            "Solicitud no encontrada para esta cuenta y orden",
            headers={"Cache-Control": "no-store"},
        )
    query = query.where(
        c.order_id == order_id, key_column == request_key, owner == actor.id
    )
    if actor.role == UserRole.OPERADOR:
        query = query.where(c.declared_by == actor.id)
    row = (await db.execute(query)).mappings().one_or_none()
    if row is None:
        # The same answer for unknown, foreign-account and foreign-order keys.
        raise HTTPException(
            404,
            "Solicitud no encontrada para esta cuenta y orden",
            headers={"Cache-Control": "no-store"},
        )
    return {
        "version": 1,
        "scope": "manual_financial_request",
        "bank_verified": False,
        "kind": kind,
        "request_key": str(request_key),
        "actor_id": str(actor.id),
        "order_id": str(order_id),
        "record_id": str(row["record_id"]),
        "collection_id": str(row["collection_id"]),
        "refund_id": str(row["refund_id"]) if row["refund_id"] is not None else None,
        "action": row["action"],
        "revision": row["revision"],
    }
