"""Complete private inbox pages, stable ties and a projection without dispatch secrets."""

from datetime import datetime
from types import SimpleNamespace
from uuid import UUID
import pytest
from sqlalchemy import MetaData, update
from app.api.v1.notifications import get_inbox
from app.models.notification import (
    NotificationLog,
    NotificationChannel as Channel,
    OmnichannelStatus as Status,
)
from tests.test_tracking_permissions import sockets  # noqa: F401
from tests.test_rider_read_graphs import Statements
from app.core.security import create_access_token


@pytest.fixture
async def inbox(sockets):
    client, sessions, ids, _ = sockets
    engine = sessions.kw["bind"]
    # Clone metadata only; never relax the production model or a shared database.
    metadata = MetaData()
    for table in NotificationLog.metadata.tables.values():
        table.to_metadata(metadata)
    metadata.tables["notification_logs"].c.created_at.nullable = True
    async with engine.begin() as conn:
        await conn.run_sync(metadata.tables["notification_logs"].create)
    async with sessions() as db:
        for n in range(23):
            db.add(
                NotificationLog(
                    id=UUID(int=1000 + n),
                    user_id=ids["owner"],
                    channel=Channel.IN_APP if n < 21 else Channel.EMAIL,
                    status=Status.LEIDO if n % 2 else Status.ENVIADO,
                    title=f"Own {n}",
                    body="Stored notice",
                    created_at=datetime(2026, 10, 29, 12),
                    payload_json="PRIVATE_DISPATCH_PAYLOAD" * 1000,
                    provider_message_id="PRIVATE_PROVIDER_ID",
                    error_message="PRIVATE_DISPATCH_ERROR",
                )
            )
        db.add(
            NotificationLog(
                id=UUID(int=9000),
                user_id=ids["rival"],
                channel=Channel.IN_APP,
                status=Status.ENVIADO,
                title="Foreign notice",
            )
        )
        await db.flush()
        await db.execute(
            update(NotificationLog)
            .where(NotificationLog.id == UUID(int=1020))
            .values(created_at=None)
        )
        await db.commit()
    return client, sessions, ids, engine


@pytest.mark.parametrize("all_channels,total", [(False, 21), (True, 23)])
@pytest.mark.parametrize("page,count", [(1, 10), (2, 10), (3, None), (100, 0)])
async def test_coherent_owner_counts_projection_and_stable_pages(
    inbox, all_channels, total, page, count
):
    _, sessions, ids, engine = inbox
    async with sessions() as db:
        with Statements(engine) as statements:
            result = await get_inbox(
                page, 10, all_channels, SimpleNamespace(id=ids["owner"]), db
            )
        assert len(statements) == 1
        query = statements[0]
        for name in [
            "error_message",
            "users",
            "deliveries",
            "payouts",
        ]:
            assert name not in query
        if all_channels:
            # External receipt metadata is conditional on WHATSAPP and the
            # legacy JSON body is bounded; unrelated channels project NULL.
            assert query.count("case when") == 2
            assert "then substr(notification_logs.payload_json" in query
            assert "then notification_logs.provider_message_id else null" in query
        else:
            assert "payload_json" not in query
            assert "provider_message_id" not in query
        assert (
            result["total"] == total
            and result["unread_count"] == 11
            and result["pages"] == 3
        )
        assert result["page"] == page and result["size"] == 10
        assert len(result["items"]) == (total - 20 if count is None else count)
        assert all(row["title"].startswith("Own ") for row in result["items"])
        if page == 1:
            assert result["items"][0]["id"] == str(
                UUID(int=1022 if all_channels else 1019)
            )
        if page == 3:
            assert result["items"][-1]["id"] == str(UUID(int=1020))
            assert result["items"][-1]["created_at"] is None
        assert not db.new and not db.dirty and not db.deleted


async def test_other_owner_and_confirmed_empty_have_complete_counters(inbox):
    _, sessions, ids, _ = inbox
    async with sessions() as db:
        rival = await get_inbox(1, 10, True, SimpleNamespace(id=ids["rival"]), db)
        assert (
            rival["total"] == rival["unread_count"] == 1
            and rival["items"][0]["title"] == "Foreign notice"
        )
        empty = await get_inbox(1, 10, True, SimpleNamespace(id=ids["manager"]), db)
        assert empty == {
            "items": [],
            "page": 1,
            "size": 10,
            "total": 0,
            "pages": 0,
            "unread_count": 0,
        }


async def test_http_existing_wire_authorization_and_extreme_offset(inbox):
    client, _, ids, _ = inbox
    headers = {"Authorization": "Bearer " + create_access_token(ids["owner"])}
    response = client.get(
        "/api/v1/notifications/inbox?page=3&size=10&include_all_channels=true",
        headers=headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert set(data) == {"items", "page", "size", "total", "pages", "unread_count"}
    assert len(data["items"]) == 3 and data["total"] == 23
    assert set(data["items"][0]) == {
        "id",
        "template_code",
        "channel",
        "status",
        "title",
        "body",
        "created_at",
        "read_at",
    }
    assert "PRIVATE_" not in response.text
    assert client.get("/api/v1/notifications/inbox").status_code == 401
    assert (
        client.get(
            "/api/v1/notifications/inbox?page=99999999999999999999999", headers=headers
        ).status_code
        == 422
    )



@pytest.mark.parametrize("oversized", [False, True])
async def test_whatsapp_receipts_project_only_bounded_owner_metadata(inbox, oversized):
    import json
    _, sessions, ids, _ = inbox
    private = {
        "_meta_whatsapp_dispatch": {"state": "accepted", "attempt_id": "PRIVATE_ATTEMPT"},
        "private_context": "PRIVATE_CONTEXT" * (5000 if oversized else 1),
    }
    async with sessions() as db:
        await db.execute(
            update(NotificationLog).where(NotificationLog.id == UUID(int=1022)).values(
                channel=Channel.WHATSAPP, status=Status.ENVIADO,
                payload_json=json.dumps(private), provider_message_id="wamid.owner-only"
            )
        )
        await db.execute(
            update(NotificationLog).where(NotificationLog.id == UUID(int=9000)).values(
                channel=Channel.WHATSAPP, status=Status.ENVIADO,
                payload_json=json.dumps(private), provider_message_id="wamid.FOREIGN"
            )
        )
        await db.commit()
        result = await get_inbox(1, 10, True, SimpleNamespace(id=ids["owner"]), db)
        own = result["items"][0]
        assert own["id"] == str(UUID(int=1022))
        assert own["channel"] == "WHATSAPP"
        assert own["acceptance_state"] == ("unconfirmed" if oversized else "accepted")
        assert own["provider_reference"] == (None if oversized else "wamid.owner-only")
        wire = json.dumps(result)
        assert "PRIVATE_" not in wire and "FOREIGN" not in wire
        assert "_meta_whatsapp_dispatch" not in wire
        assert len(wire) < 10000
        internal = await get_inbox(1, 10, False, SimpleNamespace(id=ids["owner"]), db)
        assert all(row["channel"] == "IN_APP" for row in internal["items"])
