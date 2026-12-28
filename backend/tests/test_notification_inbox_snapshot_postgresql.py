"""Real HTTP PostgreSQL snapshot, deterministic ties and unchanged private DTO."""

from datetime import datetime
from uuid import UUID
import pytest
from sqlalchemy import text, update
from tests.test_delivery_financial_postgresql import payment_db  # noqa: F401
from tests.test_rider_read_graphs import Statements
from app.api.v1.notifications import _log_out
from app.core.security import create_access_token
from app.models.notification import (
    NotificationLog,
    NotificationChannel as Channel,
    OmnichannelStatus as Status,
)


@pytest.mark.parametrize("all_channels,total", [(True, 23), (False, 21)])
async def test_http_postgresql_owner_snapshot_wire_and_out_of_range(
    payment_db, all_channels, total
):
    client, sessions, ids = payment_db
    engine = sessions.kw["bind"]
    async with sessions() as db:
        await db.execute(
            text("ALTER TABLE notification_logs ALTER COLUMN created_at DROP NOT NULL")
        )
        for n in range(23):
            db.add(
                NotificationLog(
                    id=UUID(int=1000 + n),
                    user_id=ids["owner"],
                    channel=Channel.IN_APP if n < 21 else Channel.EMAIL,
                    status=Status.LEIDO if n % 2 else Status.ENVIADO,
                    title=f"Own {n}",
                    created_at=datetime(2026, 10, 29, 12),
                    payload_json="PRIVATE_PAYLOAD",
                )
            )
        db.add(
            NotificationLog(
                id=UUID(int=9000),
                user_id=ids["staff"],
                channel=Channel.IN_APP,
                status=Status.ENVIADO,
                title="Foreign",
            )
        )
        await db.flush()
        await db.execute(
            update(NotificationLog)
            .where(NotificationLog.id == UUID(int=1020))
            .values(created_at=None)
        )
        await db.commit()
    headers = {"Authorization": "Bearer " + create_access_token(ids["owner"])}
    channel = str(all_channels).lower()
    with Statements(engine) as statements:
        response = client.get(
            "/api/v1/notifications/inbox?page=1&size=10&include_all_channels="
            + channel,
            headers=headers,
        )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == total and data["unread_count"] == 11
    assert len([q for q in statements if "private_inbox_totals" in q]) == 1
    assert data["items"][0]["id"] == str(UUID(int=1022 if all_channels else 1019))
    async with sessions() as db:
        stored = await db.get(NotificationLog, UUID(int=1022 if all_channels else 1019))
        assert data["items"][0] == _log_out(stored).model_dump()
    last = client.get(
        "/api/v1/notifications/inbox?page=3&size=10&include_all_channels=" + channel,
        headers=headers,
    ).json()
    assert last["items"][-1]["created_at"] is None and len(last["items"]) == total - 20
    outside = client.get(
        "/api/v1/notifications/inbox?page=100&size=10&include_all_channels=" + channel,
        headers=headers,
    ).json()
    assert (
        outside["total"] == total
        and outside["unread_count"] == 11
        and outside["items"] == []
    )
    staff = client.get(
        "/api/v1/notifications/inbox",
        headers={"Authorization": "Bearer " + create_access_token(ids["staff"])},
    ).json()
    assert (
        staff["total"] == staff["unread_count"] == 1
        and staff["items"][0]["title"] == "Foreign"
    )
