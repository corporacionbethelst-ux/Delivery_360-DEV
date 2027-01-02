"""Private inbox projection and complete counters from one statement snapshot."""

from uuid import UUID
from app.services.whatsapp_dispatch import receipt_metadata
from sqlalchemy import and_, case, func, literal, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.serialization import utc_isoformat
from app.models.notification import (
    NotificationLog,
    NotificationChannel,
    OmnichannelStatus,
)


async def read_inbox_page(
    db: AsyncSession, user_id: UUID, page: int, size: int, include_all_channels: bool
) -> dict:
    own = NotificationLog.user_id == user_id
    selected = (
        true()
        if include_all_channels
        else NotificationLog.channel == NotificationChannel.IN_APP
    )
    totals = (
        select(
            func.count(NotificationLog.id).filter(selected).label("total"),
            func.count(NotificationLog.id)
            .filter(
                and_(
                    NotificationLog.channel == NotificationChannel.IN_APP,
                    NotificationLog.status != OmnichannelStatus.LEIDO,
                )
            )
            .label("unread_count"),
        )
        .where(own)
        .cte("private_inbox_totals")
    )
    whatsapp_only = NotificationLog.channel == NotificationChannel.WHATSAPP
    reference = (
        case((whatsapp_only, NotificationLog.provider_message_id), else_=None)
        if include_all_channels
        else literal(None)
    )
    payload = (
        case(
            (whatsapp_only, func.substr(NotificationLog.payload_json, 1, 16384)),
            else_=None,
        )
        if include_all_channels
        else literal(None)
    )
    rows = (
        select(
            NotificationLog.id.label("notification_id"),
            NotificationLog.template_code,
            NotificationLog.channel,
            NotificationLog.status,
            NotificationLog.title,
            NotificationLog.body,
            NotificationLog.created_at,
            NotificationLog.read_at,
            reference.label("whatsapp_reference"),
            payload.label("whatsapp_payload"),
        )
        .where(own, selected)
        .order_by(
            NotificationLog.created_at.desc().nulls_last(), NotificationLog.id.desc()
        )
        .offset((page - 1) * size)
        .limit(size)
        .cte("private_inbox_rows")
    )
    result = (
        (
            await db.execute(
                select(totals.c.total, totals.c.unread_count, rows)
                .select_from(totals)
                .outerjoin(rows, true())
                .order_by(
                    rows.c.created_at.desc().nulls_last(), rows.c.notification_id.desc()
                )
            )
        )
        .mappings()
        .all()
    )
    total = result[0]["total"]
    return {
        "items": [
            {
                "id": str(row["notification_id"]),
                "template_code": row["template_code"],
                "channel": getattr(row["channel"], "value", str(row["channel"])),
                "status": getattr(row["status"], "value", str(row["status"])),
                "title": row["title"],
                "body": row["body"],
                "created_at": utc_isoformat(row["created_at"]),
                "read_at": utc_isoformat(row["read_at"]),
                **(
                    receipt_metadata(
                        row["whatsapp_payload"],
                        row["status"],
                        row["whatsapp_reference"],
                    )
                    if row["channel"] == NotificationChannel.WHATSAPP
                    else {}
                ),
            }
            for row in result
            if row["notification_id"] is not None
        ],
        "page": page,
        "size": size,
        "total": total,
        "pages": (total + size - 1) // size,
        "unread_count": result[0]["unread_count"],
    }
