"""Read-only zone pages and legacy metrics from one PostgreSQL statement."""

from sqlalchemy import and_, cast, func, literal, or_, select, values, column, String
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.zone import Zone
from app.models.rider import Rider
from app.models.order import Order, OrderStatus

PRIVATE = {"Cache-Control": "private, no-store", "Vary": "Authorization"}
ACTIVE_ORDERS = (
    OrderStatus.PENDIENTE,
    OrderStatus.ASIGNADO,
    OrderStatus.EN_RECOLECCION,
    OrderStatus.RECOLECTADO,
    OrderStatus.EN_RUTA,
)


def stat_columns(zone, *, direct_only=False, pre_normalized=False):
    """Preserve legacy ID/code/name matching, counting each rider/order once."""
    columns = zone.c if hasattr(zone, "c") else zone
    match = Rider.zone_id == columns.id
    if not direct_only:
        code = columns.code if pre_normalized else func.upper(columns.code)
        name = columns.name if pre_normalized else func.upper(columns.name)
        match = or_(
            match,
            func.upper(Rider.operating_zone) == code,
            func.upper(Rider.operating_zone) == name,
        )
    riders = select(func.count(Rider.id)).where(match).correlate(zone).scalar_subquery()
    orders = (
        select(func.count(Order.id))
        .select_from(Order)
        .join(Rider, Order.assigned_rider_id == Rider.id)
        .where(match, Order.status.in_(ACTIVE_ORDERS))
        .correlate(zone)
        .scalar_subquery()
    )
    return riders.label("riders_count"), orders.label("active_orders_count")


def legacy_statement(zones):
    names = (
        values(
            column("id", PGUUID(as_uuid=True)),
            column("name", String),
            column("code", String),
        )
        .data([(zone.id, zone.name.upper(), zone.code.upper()) for zone in zones])
        .alias("legacy_zone_names")
    )
    return select(names.c.id, *stat_columns(names, pre_normalized=True)).select_from(
        names
    )


async def legacy_metrics(db: AsyncSession, zones):
    if not zones:
        return {}
    rows = (await db.execute(legacy_statement(zones))).all()
    return {id: (riders, orders) for id, riders, orders in rows}


def normalized(active=None, priority=None, search=""):
    return dict(active=active, priority=priority, search=search.strip())


def statement(filters: dict, limit: int, offset: int):
    center = and_(Zone.center_lat.between(-90, 90), Zone.center_lng.between(-180, 180))
    candidate = select(
        Zone.id,
        Zone.name,
        Zone.code,
        Zone.is_active,
        Zone.is_priority,
        func.coalesce(center, False).label("has_center"),
    )
    for field, column in [("active", Zone.is_active), ("priority", Zone.is_priority)]:
        if filters[field] is not None:
            candidate = candidate.where(column.is_(filters[field]))
    if filters["search"]:
        term = (
            filters["search"].replace("!", "!!").replace("%", "!%").replace("_", "!_")
        )
        candidate = candidate.where(
            or_(
                Zone.name.ilike("%" + term + "%", escape="!"),
                Zone.code.ilike("%" + term + "%", escape="!"),
            )
        )
    candidates = candidate.cte("matching_zones")
    page = (
        select(candidates)
        .order_by(candidates.c.is_priority.desc(), candidates.c.name, candidates.c.id)
        .limit(limit)
        .offset(offset)
        .cte("zone_page")
    )
    metrics = stat_columns(page, direct_only=True)
    enriched = select(page, *metrics).cte("zone_page_metrics")
    keys = [
        "id",
        "name",
        "code",
        "is_active",
        "is_priority",
        "has_center",
        "riders_count",
        "active_orders_count",
    ]
    row = func.jsonb_build_object(
        *[v for key in keys for v in [literal(key), getattr(enriched.c, key)]]
    )
    rows = (
        select(
            func.coalesce(
                func.jsonb_agg(
                    aggregate_order_by(
                        row,
                        enriched.c.is_priority.desc(),
                        enriched.c.name,
                        enriched.c.id,
                    )
                ),
                cast(literal("[]"), JSONB),
            )
        )
        .select_from(enriched)
        .scalar_subquery()
    )
    return select(
        func.statement_timestamp().label("generated_at"),
        func.count().label("total"),
        func.count().filter(candidates.c.is_active.is_(True)).label("active"),
        func.count().filter(candidates.c.is_active.is_(False)).label("inactive"),
        func.count().filter(candidates.c.is_priority.is_(True)).label("priority"),
        func.count().filter(candidates.c.has_center.is_(True)).label("with_center"),
        rows.label("items"),
    ).select_from(candidates)


async def directory(
    db: AsyncSession, *, active=None, priority=None, search="", limit=50, offset=0
):
    if not 1 <= limit <= 100 or not 0 <= offset <= 2147483647:
        raise ValueError("Invalid zone page")
    filters = normalized(active, priority, search)
    row = (await db.execute(statement(filters, limit, offset))).mappings().one()
    return dict(
        version=1,
        metric_scope="direct_zone_id",
        snapshot_scope="single_statement_per_page",
        generated_at=row["generated_at"],
        filters=dict(
            active=active, priority=priority, search_applied=bool(filters["search"])
        ),
        counts={
            key: row[key]
            for key in ["total", "active", "inactive", "priority", "with_center"]
        },
        limit=limit,
        offset=offset,
        items=row["items"],
        has_more=offset + len(row["items"]) < row["total"],
    )
