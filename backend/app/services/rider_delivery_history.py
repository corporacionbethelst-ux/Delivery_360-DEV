"""One PostgreSQL statement snapshot for complete owner counts and bounded history."""

from datetime import datetime, timezone
from uuid import UUID
from sqlalchemy import select, func, true
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.business_calendar import aware_utc
from app.models.delivery import Delivery, DeliveryStatus
from app.models.order import Order
from app.schemas.rider_deliveries import RiderCompletedDelivery, RiderCompletedPage


async def completed_page(
    db: AsyncSession, rider_id: UUID, limit: int, offset: int
) -> RiderCompletedPage:
    conditions = (
        Delivery.rider_id == rider_id,
        Delivery.status == DeliveryStatus.COMPLETADA,
    )
    totals = (
        select(
            func.count(Delivery.id).label("total"),
            func.count(Delivery.id)
            .filter(Delivery.completed_at.is_(None))
            .label("undated_count"),
        )
        .where(*conditions)
        .cte("rider_completed_totals")
    )
    page = (
        select(
            Delivery.id.label("delivery_id"),
            Delivery.order_id,
            Delivery.rider_id,
            Delivery.completed_at,
            Delivery.created_at,
            Order.customer_name,
            Order.external_id,
        )
        .outerjoin(Order, Order.id == Delivery.order_id)
        .where(*conditions)
        .order_by(
            Delivery.completed_at.desc().nulls_last(),
            Delivery.created_at.desc().nulls_last(),
            Delivery.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .cte("rider_completed_rows")
    )
    rows = (
        (
            await db.execute(
                select(totals.c.total, totals.c.undated_count, page)
                .select_from(totals)
                .outerjoin(page, true())
                .order_by(
                    page.c.completed_at.desc().nulls_last(),
                    page.c.created_at.desc().nulls_last(),
                    page.c.delivery_id.desc(),
                )
            )
        )
        .mappings()
        .all()
    )
    return RiderCompletedPage(
        owner_rider_id=rider_id,
        total=rows[0]["total"],
        undated_count=rows[0]["undated_count"],
        limit=limit,
        offset=offset,
        timezone=settings.CELERY_TIMEZONE,
        generated_at=datetime.now(timezone.utc),
        items=[
            RiderCompletedDelivery(
                id=row["delivery_id"],
                order_id=row["order_id"],
                rider_id=row["rider_id"],
                completed_at=(
                    aware_utc(row["completed_at"])
                    if row["completed_at"] is not None
                    else None
                ),
                customer_name=row["customer_name"],
                external_id=row["external_id"],
            )
            for row in rows
            if row["delivery_id"] is not None
        ],
    )
