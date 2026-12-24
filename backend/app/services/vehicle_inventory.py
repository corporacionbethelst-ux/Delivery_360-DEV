"""Counts and bounded rows from the same PostgreSQL MVCC statement snapshot."""

import base64
import json
from datetime import datetime, timezone
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import Date, and_, cast, func, literal, or_, select
from sqlalchemy.dialects.postgresql import aggregate_order_by, JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.vehicle import Vehicle
from app.services.fleet_assignment import available_vehicle_condition
from app.schemas.vehicle_inventory import VehicleInventoryPage

PRIVATE = {"Cache-Control": "private, no-store", "Vary": "Authorization"}


def normalized(type=None, status=None, search="", available_only=False):
    return dict(
        type=getattr(type, "value", type),
        status=getattr(status, "value", status),
        search=(search or "").strip(),
        available_only=available_only,
    )


def cursor_encode(created_at: datetime, vehicle: UUID, filters: dict) -> str:
    raw = json.dumps(
        dict(
            version=1,
            created_at=created_at.isoformat(timespec="microseconds"),
            id=str(vehicle),
            filters=filters,
        ),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def cursor_decode(value: str | None, filters: dict):
    if value is None:
        return None
    try:
        if not isinstance(value, str) or len(value) > 2048 or "=" in value:
            raise ValueError()
        raw = base64.b64decode(
            value + "=" * (-len(value) % 4), altchars=b"-_", validate=True
        )
        d = json.loads(raw)
        if (
            not isinstance(d, dict)
            or set(d) != {"version", "created_at", "id", "filters"}
            or type(d["version"]) is not int
            or d["version"] != 1
            or d["filters"] != filters
        ):
            raise ValueError()
        created = datetime.fromisoformat(d["created_at"])
        vehicle = UUID(d["id"])
        if (
            created.tzinfo is not None
            or cursor_encode(created, vehicle, filters) != value
        ):
            raise ValueError()
        return created, vehicle
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError) as exc:
        raise HTTPException(
            status_code=422,
            detail="Cursor de inventario inválido o de otros filtros",
            headers=PRIVATE,
        ) from exc


def statement(filters: dict, limit: int, cursor=None):
    available = available_vehicle_condition().label("available")
    candidates = select(
        Vehicle.id,
        Vehicle.plate,
        Vehicle.type,
        Vehicle.model,
        Vehicle.color,
        Vehicle.year,
        Vehicle.status,
        Vehicle.insurance_expiry,
        Vehicle.created_at,
        available,
    )
    if filters["type"]:
        candidates = candidates.where(Vehicle.type == filters["type"])
    if filters["status"]:
        candidates = candidates.where(Vehicle.status == filters["status"])
    if filters["search"]:
        text = (
            filters["search"].replace("!", "!!").replace("%", "!%").replace("_", "!_")
        )
        candidates = candidates.where(
            or_(
                Vehicle.plate.ilike("%" + text + "%", escape="!"),
                Vehicle.model.ilike("%" + text + "%", escape="!"),
            )
        )
    if filters["available_only"]:
        candidates = candidates.where(available_vehicle_condition())
    c = candidates.cte("matching_inventory")
    page_query = select(c)
    if cursor:
        created, vehicle = cursor
        page_query = page_query.where(
            or_(
                c.c.created_at < created,
                and_(c.c.created_at == created, c.c.id > vehicle),
            )
        )
    page = (
        page_query.order_by(c.c.created_at.desc(), c.c.id)
        .limit(limit + 1)
        .cte("inventory_page")
    )
    asof = func.statement_timestamp()
    today = cast(func.timezone("UTC", asof), Date)
    row = func.jsonb_build_object(
        *[
            v
            for k in [
                "id",
                "plate",
                "type",
                "model",
                "color",
                "year",
                "status",
                "insurance_expiry",
                "available",
                "created_at",
            ]
            for v in [literal(k), getattr(page.c, k)]
        ]
    )
    rows = (
        select(
            func.coalesce(
                func.jsonb_agg(
                    aggregate_order_by(row, page.c.created_at.desc(), page.c.id)
                ),
                cast(literal("[]"), JSONB),
            )
        )
        .select_from(page)
        .scalar_subquery()
    )
    return select(
        asof.label("generated_at"),
        func.count().label("total"),
        func.count().filter(c.c.status == "ACTIVO").label("active"),
        func.count().filter(c.c.status == "MANTENIMIENTO").label("maintenance"),
        func.count().filter(c.c.status == "BAJA").label("inactive"),
        func.count().filter(c.c.available).label("available"),
        func.count().filter(c.c.insurance_expiry < today).label("insurance_expired"),
        func.count().filter(c.c.insurance_expiry.is_(None)).label("insurance_missing"),
        rows.label("items"),
    ).select_from(c)


async def inventory(
    db: AsyncSession,
    *,
    limit=50,
    cursor=None,
    type=None,
    status=None,
    search="",
    available_only=False,
):
    filters = normalized(type, status, search, available_only)
    after = cursor_decode(cursor, filters)
    if not 1 <= limit <= 100:
        raise ValueError("Invalid page limit")
    row = (await db.execute(statement(filters, limit, after))).mappings().one()
    data = dict(row)
    rows = data.pop("items")
    generated = data.pop("generated_at")
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = None
    if more:
        last = rows[-1]
        next_cursor = cursor_encode(
            datetime.fromisoformat(last["created_at"]), UUID(last["id"]), filters
        )
    for r in rows:
        r.pop("created_at")
    return VehicleInventoryPage.model_validate(
        dict(
            generated_at=generated.astimezone(timezone.utc),
            filters={k: v for k, v in filters.items() if k != "search"}
            | {"search_applied": bool(filters["search"])},
            counts=data,
            limit=limit,
            items=rows,
            next_cursor=next_cursor,
        )
    )
