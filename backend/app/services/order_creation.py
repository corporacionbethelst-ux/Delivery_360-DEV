"""Durable order acknowledgement; caller owns commit and rollback.

Serialize only matching actor/key requests using a transaction advisory lock.
Do not lock User exclusively before assignment: its existing lock order is
Order/Delivery/Rider/Users. Reauthorize under a shared User lock after the
creator finishes, before the receipt can commit. Nothing here retries a POST.
"""

import hashlib
import json
from collections.abc import Awaitable, Callable
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.operation_permissions import OPERATIONS_STAFF
from app.models.order import Order
from app.models.order_creation import OrderCreation
from app.models.user import User
from app.services import order_pricing


def creation_digest(payload: dict, price: order_pricing.Pricing) -> str:
    # Pydantic defaults are already expanded by the caller. Numeric price input
    # representations use the same canonical validated prospective prices.
    normalized = {
        k: v for k, v in payload.items() if k not in order_pricing.MONEY_FIELDS
    }
    normalized["pricing"] = price.view(1)
    try:
        raw = json.dumps(
            {"version": 1, "input": normalized},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=422, detail="Datos de creación inválidos"
        ) from exc
    return hashlib.sha256(raw.encode()).hexdigest()


def receipt_view(receipt: OrderCreation) -> dict:
    p = receipt.pricing_snapshot
    try:
        if not isinstance(p, dict) or set(p) != {
            "version",
            "revision",
            "currency",
            "subtotal",
            "delivery_fee",
            "total",
        }:
            raise ValueError("Invalid snapshot shape")
        if (
            type(p["version"]) is not int
            or type(p["revision"]) is not int
            or p["version"] != 1
            or p["revision"] != 1
            or p["currency"] != "USD"
        ):
            raise ValueError("Invalid snapshot version")
        amounts = [
            order_pricing.decimal_value(p[k])
            for k in ("subtotal", "delivery_fee", "total")
        ]
        if amounts[0] + amounts[1] != amounts[2] or not all(
            isinstance(p[k], str) and format(v, ".2f") == p[k]
            for k, v in zip(("subtotal", "delivery_fee", "total"), amounts)
        ):
            raise ValueError("Invalid snapshot amounts")
    except (ValueError, TypeError, KeyError, order_pricing.AppException) as exc:
        raise HTTPException(
            status_code=409,
            detail="El comprobante de la orden requiere revisión",
            headers={"Cache-Control": "private, no-store"},
        ) from exc
    return {
        "version": 1,
        "request_key": str(receipt.request_key),
        "actor_id": str(receipt.actor_id),
        "order_id": str(receipt.order_id),
        "created_at": receipt.created_at.isoformat() + "Z",
        "pricing": dict(p),
    }


async def reauthorize(db: AsyncSession, actor_id: UUID, expected_version: int) -> None:
    actor = await db.scalar(
        select(User)
        .where(User.id == actor_id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    if actor is None or not actor.is_active or actor.token_version != expected_version:
        raise HTTPException(status_code=401, detail="Sesión no disponible")
    if actor.role not in OPERATIONS_STAFF:
        raise HTTPException(status_code=403, detail="Acceso operativo denegado")


async def create_receipted_order(
    db: AsyncSession,
    actor_id: UUID,
    expected_version: int,
    key: UUID,
    digest: str,
    create: Callable[[], Awaitable[Order]],
) -> dict:
    lock = int.from_bytes(
        hashlib.sha256(
            b"delivery360-order-create-v1:" + actor_id.bytes + key.bytes
        ).digest()[:8],
        "big",
        signed=True,
    )
    await db.execute(select(func.pg_advisory_xact_lock(lock)))
    receipt = await db.get(OrderCreation, (actor_id, key), populate_existing=True)
    if receipt is not None:
        await reauthorize(db, actor_id, expected_version)
        if receipt.payload_sha256 != digest:
            raise HTTPException(
                status_code=409, detail="La clave ya identifica otra creación de orden"
            )
        return receipt_view(receipt)
    order = await create()
    await reauthorize(db, actor_id, expected_version)
    price = order_pricing.view(order)
    if price is None:
        raise HTTPException(status_code=409, detail="Precio original no disponible")
    receipt = OrderCreation(
        actor_id=actor_id,
        request_key=key,
        payload_sha256=digest,
        order_id=order.id,
        pricing_snapshot={
            k: price[k]
            for k in (
                "version",
                "revision",
                "currency",
                "subtotal",
                "delivery_fee",
                "total",
            )
        },
    )
    db.add(receipt)
    await db.flush()
    return receipt_view(receipt)


async def read_receipt(
    db: AsyncSession, actor_id: UUID, expected_version: int, key: UUID
) -> dict:
    # Actor identity comes exclusively from authentication, never from a query.
    receipt = await db.scalar(
        select(OrderCreation)
        .join(User, User.id == OrderCreation.actor_id)
        .where(
            OrderCreation.actor_id == actor_id,
            OrderCreation.request_key == key,
            User.is_active.is_(True),
            User.token_version == expected_version,
            User.role.in_(OPERATIONS_STAFF),
        )
    )
    if receipt is None:
        raise HTTPException(
            status_code=404,
            detail="Comprobante no disponible",
            headers={"Cache-Control": "private, no-store"},
        )
    return receipt_view(receipt)
