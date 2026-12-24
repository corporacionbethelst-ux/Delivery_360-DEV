"""Complete counts and a bounded profile page from one PostgreSQL MVCC statement."""

from datetime import datetime, timezone
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import and_, func, literal, or_, select, cast
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.rider import Rider
from app.models.user import User
from app.schemas.rider_directory import RiderDirectoryPage
from app.services.vehicle_inventory import cursor_encode, cursor_decode, PRIVATE


def normalized(status=None, online=None, account_active=None, search=""):
    return dict(
        status=getattr(status, "value", status),
        online=online,
        account_active=account_active,
        search=(search or "").strip(),
    )


def directory_statement(filters, limit, position=None):
    sort_at = func.coalesce(Rider.created_at, datetime(1, 1, 1)).label("sort_at")
    company = func.coalesce(
        and_(
            Rider.vehicle_ownership_type == "EMPRESA",
            Rider.assigned_vehicle_id.is_not(None),
        ),
        False,
    ).label("company_linked")
    q = select(
        Rider.id,
        func.concat_ws(" ", User.first_name, User.last_name).label("full_name"),
        Rider.status,
        Rider.is_online,
        User.is_active.label("account_active"),
        Rider.current_order_id.is_not(None).label("order_linked"),
        company,
        Rider.created_at.is_(None).label("undated"),
        sort_at,
    ).outerjoin(User, User.id == Rider.user_id)
    if filters["status"] is not None:
        q = q.where(Rider.status == filters["status"])
    if filters["online"] is not None:
        q = q.where(Rider.is_online.is_(filters["online"]))
    if filters["account_active"] is not None:
        q = q.where(User.is_active.is_(filters["account_active"]))
    if filters["search"]:
        term = (
            filters["search"].replace("!", "!!").replace("%", "!%").replace("_", "!_")
        )
        q = q.where(
            func.concat_ws(" ", User.first_name, User.last_name).ilike(
                "%" + term + "%", escape="!"
            )
        )
    c = q.cte("matching_rider_directory")
    page_query = select(c)
    if position:
        stamp, id = position
        page_query = page_query.where(
            or_(c.c.sort_at < stamp, and_(c.c.sort_at == stamp, c.c.id > id))
        )
    page = (
        page_query.order_by(c.c.sort_at.desc(), c.c.id)
        .limit(limit + 1)
        .cte("rider_directory_page")
    )
    fields = [
        "id",
        "full_name",
        "status",
        "is_online",
        "account_active",
        "order_linked",
        "company_linked",
        "undated",
        "sort_at",
    ]
    row = func.jsonb_build_object(
        *[value for key in fields for value in [literal(key), getattr(page.c, key)]]
    )
    rows = (
        select(
            func.coalesce(
                func.jsonb_agg(
                    aggregate_order_by(row, page.c.sort_at.desc(), page.c.id)
                ),
                cast(literal("[]"), JSONB),
            )
        )
        .select_from(page)
        .scalar_subquery()
    )
    expressions = [
        func.statement_timestamp().label("generated_at"),
        func.count().label("total"),
    ]
    for name, status in [
        ("active", "ACTIVO"),
        ("pending", "PENDIENTE"),
        ("inactive", "INACTIVO"),
        ("busy", "OCUPADO"),
        ("suspended", "SUSPENDIDO"),
    ]:
        expressions.append(func.count().filter(c.c.status == status).label(name))
    for name, condition in [
        ("status_unknown", c.c.status.is_(None)),
        ("online", c.c.is_online.is_(True)),
        ("online_unknown", c.c.is_online.is_(None)),
        ("accounts_active", c.c.account_active.is_(True)),
        ("accounts_unknown", c.c.account_active.is_(None)),
        ("order_linked", c.c.order_linked),
        ("company_linked", c.c.company_linked),
        ("undated", c.c.undated),
    ]:
        expressions.append(func.count().filter(condition).label(name))
    return select(*expressions, rows.label("items")).select_from(c)


async def directory(
    db: AsyncSession,
    *,
    status=None,
    online=None,
    account_active=None,
    search="",
    cursor=None,
    limit=50,
):
    filters = normalized(status, online, account_active, search)
    try:
        position = cursor_decode(cursor, filters)
    except HTTPException as exc:
        raise HTTPException(
            status_code=422,
            detail="Cursor de directorio inválido o de otros filtros",
            headers=PRIVATE,
        ) from exc
    if not 1 <= limit <= 100:
        raise ValueError("Invalid page limit")
    result = dict(
        (await db.execute(directory_statement(filters, limit, position)))
        .mappings()
        .one()
    )
    rows = result.pop("items")
    generated = result.pop("generated_at")
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = None
    if more:
        last = rows[-1]
        next_cursor = cursor_encode(
            datetime.fromisoformat(last["sort_at"]), UUID(last["id"]), filters
        )
    for row in rows:
        row.pop("sort_at")
    return RiderDirectoryPage.model_validate(
        dict(
            generated_at=generated.astimezone(timezone.utc),
            filters={k: v for k, v in filters.items() if k != "search"}
            | {"search_applied": bool(filters["search"])},
            counts=result,
            limit=limit,
            items=rows,
            next_cursor=next_cursor,
        )
    )
