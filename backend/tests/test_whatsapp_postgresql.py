"""PostgreSQL separates a durable WhatsApp attempt from provider acceptance."""

import asyncio
import json
from unittest.mock import AsyncMock
from uuid import uuid4
import pytest
from sqlalchemy import select

from tests.test_notification_dispatch_postgresql import dispatch_db  # noqa: F401
from tests.test_wallet_postgresql import pg_wallets  # noqa: F401
from tests.test_delivery_financial_postgresql import payment_db  # noqa: F401
from tests.test_order_cancellation_postgresql import cancel_db  # noqa: F401
from app.core.config import settings
from app.models.user import User
from app.models.notification import (
    NotificationChannel as Channel, NotificationTemplate, NotificationLog,
    NotificationPreference, OmnichannelStatus as Status,
)
from app.services.omnichannel_service import OmnichannelNotificationService as Service
from app.services.meta_whatsapp import WhatsAppResult
from app.services.whatsapp_dispatch import MARKER


@pytest.mark.asyncio
async def test_second_dispatcher_observes_committed_claim_and_cannot_send_twice(dispatch_db, monkeypatch):
    sessions, uid = dispatch_db
    for key, value in {
        "WHATSAPP_ENABLED": True, "WHATSAPP_ACCESS_TOKEN": "PRIVATE_META_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID": "123456789012345", "WHATSAPP_GRAPH_VERSION": "v23.0",
    }.items():
        monkeypatch.setattr(settings, key, value)
    async with sessions() as db:
        user = await db.get(User, uid)
        user.phone = "+584120000000"
        tpl = NotificationTemplate(code="wa_transaction_test", channel=Channel.WHATSAPP,
                                   language="es", body_template="Notice", is_active=True)
        row = NotificationLog(id=uuid4(), user_id=uid, template_code=tpl.code,
                              channel=Channel.WHATSAPP, status=Status.PENDIENTE,
                              retry_count=0, title="Notice", body="Notice", payload_json="{}")
        db.add_all([tpl, row, NotificationPreference(user_id=uid, event_code=tpl.code,
                                                    channel=Channel.WHATSAPP, enabled=True)])
        await db.commit()
        identity = row.id
        entered, release = asyncio.Event(), asyncio.Event()
        service = Service(db, redis_client=False)
        async def provider(*args):
            entered.set()
            await release.wait()
            return WhatsAppResult("accepted", "wamid.postgresql")
        service.dispatch_whatsapp = AsyncMock(side_effect=provider)
        first = asyncio.create_task(service._dispatch_one(row, user, tpl, "Notice"))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            async with sessions() as other:
                saved = await other.get(NotificationLog, identity)
                assert json.loads(saved.payload_json)[MARKER]["state"] == "uncertain"
                assert saved.next_retry_at is None and saved.provider_message_id is None
                user2 = await other.get(User, uid)
                tpl2 = await other.scalar(select(NotificationTemplate).where(NotificationTemplate.code==tpl.code))
                second = Service(other, redis_client=False)
                second.dispatch_whatsapp = AsyncMock(side_effect=AssertionError("No duplicate external I/O"))
                await asyncio.wait_for(second._dispatch_one(saved, user2, tpl2, "Notice"), 5)
                second.dispatch_whatsapp.assert_not_called()
        finally:
            release.set()
            await first
        service.dispatch_whatsapp.assert_awaited_once()
    async with sessions() as db:
        saved = await db.get(NotificationLog, identity)
        assert saved.status == Status.ENVIADO
        assert saved.provider_message_id == "wamid.postgresql"
        assert saved.delivered_at is None and saved.next_retry_at is None


from tests.test_terminal_external_postgresql import terminal_db, close, CODES, worker  # noqa: F401
from sqlalchemy import update


@pytest.mark.asyncio
@pytest.mark.parametrize("event", list(CODES))
@pytest.mark.parametrize("permission", [None, False, True])
async def test_managed_closure_preserves_primary_email_and_requires_explicit_whatsapp_permission(
    terminal_db, monkeypatch, event, permission
):
    client, sessions, ids = terminal_db
    monkeypatch.setattr(settings, "WHATSAPP_ENABLED", True)
    monkeypatch.setattr(settings, "WHATSAPP_ACCESS_TOKEN", "PRIVATE_META_TOKEN")
    monkeypatch.setattr(settings, "WHATSAPP_PHONE_NUMBER_ID", "123456789012345")
    monkeypatch.setattr(settings, "WHATSAPP_GRAPH_VERSION", "v23.0")
    provider = AsyncMock(return_value=WhatsAppResult("accepted", "wamid.managed"))
    monkeypatch.setattr(Service, "dispatch_whatsapp", provider)
    async with sessions() as db:
        if permission is not None:
            db.add(NotificationPreference(user_id=ids["owner"], event_code=CODES[event],
                                          channel=Channel.WHATSAPP, enabled=permission))
        await db.commit()
    response = close(client, ids, event)
    assert response.status_code == 200, response.text
    provider.assert_not_awaited()
    async with sessions() as db:
        rows = list((await db.scalars(select(NotificationLog))).all())
        assert sum(row.channel == Channel.IN_APP for row in rows) == 1
        assert sum(row.channel == Channel.EMAIL for row in rows) == 1
        assert sum(row.channel == Channel.WHATSAPP for row in rows) == int(permission is True)
    assert await worker(sessions) == (2 if permission is True else 1)
    if permission is True:
        provider.assert_awaited_once()
        async with sessions() as db:
            row = await db.scalar(select(NotificationLog).where(NotificationLog.channel == Channel.WHATSAPP))
            assert row.status == Status.ENVIADO and row.provider_message_id == "wamid.managed"
            assert row.delivered_at is None and row.next_retry_at is None
            assert json.loads(row.payload_json)["dispatch"]["state"] == "accepted"
    else:
        provider.assert_not_awaited()
    assert await worker(sessions) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["revoked", "uncertain", "disabled"])
async def test_managed_whatsapp_rechecks_permission_and_never_replays_uncertain_ack(
    terminal_db, monkeypatch, mode
):
    client, sessions, ids = terminal_db
    for key, value in {"WHATSAPP_ENABLED": True, "WHATSAPP_ACCESS_TOKEN": "PRIVATE_META_TOKEN",
                       "WHATSAPP_PHONE_NUMBER_ID": "123456789012345", "WHATSAPP_GRAPH_VERSION": "v23.0"}.items():
        monkeypatch.setattr(settings, key, value)
    provider = AsyncMock(return_value=WhatsAppResult("uncertain"))
    monkeypatch.setattr(Service, "dispatch_whatsapp", provider)
    async with sessions() as db:
        db.add(NotificationPreference(user_id=ids["owner"], event_code=CODES["complete"],
                                      channel=Channel.WHATSAPP, enabled=True))
        await db.commit()
    assert close(client, ids, "complete").status_code == 200
    if mode == "revoked":
        async with sessions() as db:
            await db.execute(update(NotificationPreference).where(
                NotificationPreference.user_id == ids["owner"],
                NotificationPreference.channel == Channel.WHATSAPP
            ).values(enabled=False))
            await db.commit()
    if mode == "disabled":
        monkeypatch.setattr(settings, "WHATSAPP_ENABLED", False)
    await worker(sessions)
    if mode == "uncertain":
        provider.assert_awaited_once()
        async with sessions() as db:
            row = await db.scalar(select(NotificationLog).where(NotificationLog.channel == Channel.WHATSAPP))
            assert row.status == Status.PENDIENTE and row.next_retry_at is None
            assert json.loads(row.payload_json)["dispatch"]["state"] == "uncertain"
        assert await worker(sessions) == 0
        provider.assert_awaited_once()
    else:
        provider.assert_not_awaited()
