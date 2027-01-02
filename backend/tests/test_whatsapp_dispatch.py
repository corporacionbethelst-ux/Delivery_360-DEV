"""Durable WhatsApp claims, opt-in and private acceptance states."""

import asyncio
import json
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.models.notification import (
    NotificationChannel as Channel, NotificationLog, NotificationPreference,
    NotificationTemplate, OmnichannelStatus as Status, utc_now_naive,
)
from app.services.omnichannel_service import OmnichannelNotificationService as Service
from app.services.meta_whatsapp import WhatsAppResult
from app.services.whatsapp_dispatch import MARKER, receipt_metadata


@pytest.fixture
async def prepared(db_session, test_user, monkeypatch):
    for name, value in {
        "NOTIFICATIONS_ENABLED": True, "WHATSAPP_ENABLED": True,
        "WHATSAPP_ACCESS_TOKEN": "PRIVATE_META_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID": "123456789012345", "WHATSAPP_GRAPH_VERSION": "v23.0",
    }.items():
        monkeypatch.setattr(settings, name, value)
    conn = await db_session.connection()
    def tables(c):
        for model in (NotificationTemplate, NotificationLog, NotificationPreference):
            model.__table__.create(c, checkfirst=True)
    await conn.run_sync(tables)
    test_user.phone = "+584120000000"
    template = NotificationTemplate(code="whatsapp_notice", channel=Channel.WHATSAPP,
                                    language="es", body_template="Notice", is_active=True)
    row = NotificationLog(id=uuid4(), user_id=test_user.id, template_code=template.code,
                          channel=Channel.WHATSAPP, status=Status.PENDIENTE,
                          retry_count=0, title="Notice", body="Notice", payload_json="{}")
    db_session.add_all([template, row])
    await db_session.commit()
    service = Service(db_session, redis_client=False)
    service.dispatch_whatsapp = AsyncMock(return_value=WhatsAppResult("accepted", "wamid.test-id"))
    return db_session, test_user, template, row, service


async def consent(db, user, code, enabled=True):
    pref = NotificationPreference(user_id=user.id, event_code=code,
                                  channel=Channel.WHATSAPP, enabled=enabled)
    db.add(pref)
    await db.commit()
    return pref


@pytest.mark.asyncio
async def test_whatsapp_has_no_implicit_consent_or_override_bypass(prepared):
    db, user, template, row, service = prepared
    assert await service.resolve_channels(user, template, template.code, [Channel.WHATSAPP]) == [Channel.IN_APP]
    await service._dispatch_one(row, user, template, "Notice")
    service.dispatch_whatsapp.assert_not_called()
    assert row.status == Status.FALLIDO and row.next_retry_at is None
    assert row.provider_message_id is None


@pytest.mark.asyncio
async def test_opt_in_is_explicit_and_disabled_master_does_not_enable_channel(prepared, monkeypatch):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    assert await service.resolve_channels(user, template, template.code, [Channel.WHATSAPP]) == [Channel.WHATSAPP]
    assert Channel.WHATSAPP in await service.resolve_channels(user, template, template.code)
    monkeypatch.setattr(settings, "WHATSAPP_ENABLED", False)
    assert await service.resolve_channels(user, template, template.code, [Channel.WHATSAPP]) == [Channel.IN_APP]
    await service._dispatch_one(row, user, template, "Notice")
    service.dispatch_whatsapp.assert_not_called()


@pytest.mark.asyncio
async def test_claim_commits_before_meta_and_acceptance_is_not_delivery(prepared):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    async def accepted(*args):
        assert json.loads(row.payload_json)[MARKER]["state"] == "uncertain"
        assert row.next_retry_at is None and not db.in_transaction()
        return WhatsAppResult("accepted", "wamid.test-id")
    service.dispatch_whatsapp.side_effect = accepted
    await service._dispatch_one(row, user, template, "Notice")
    assert row.status == Status.ENVIADO and row.provider_message_id == "wamid.test-id"
    assert row.sent_at is not None and row.delivered_at is None
    assert receipt_metadata(row.payload_json, row.status, row.provider_message_id) == {
        "acceptance_state": "accepted", "provider_reference": "wamid.test-id",
    }
    await service._dispatch_one(row, user, template, "Notice")
    service.dispatch_whatsapp.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome,state", [("uncertain",Status.PENDIENTE),("rejected",Status.FALLIDO),("not_configured",Status.FALLIDO)])
async def test_unconfirmed_results_never_retry_or_invent_receipts(prepared, outcome, state):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    service.dispatch_whatsapp.return_value = WhatsAppResult(outcome)
    await service._dispatch_one(row, user, template, "Notice")
    assert row.status == state and row.next_retry_at is None
    assert row.sent_at is row.delivered_at is row.provider_message_id is None
    assert await service.process_retry_queue() == 0
    await service._dispatch_one(row, user, template, "Notice")
    service.dispatch_whatsapp.assert_awaited_once()


@pytest.mark.asyncio
async def test_failed_claim_commit_cannot_start_external_io(prepared, monkeypatch):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    monkeypatch.setattr(db, "commit", AsyncMock(side_effect=SQLAlchemyError("PRIVATE_SQL")))
    with pytest.raises(SQLAlchemyError):
        await service._dispatch_one(row, user, template, "Notice")
    service.dispatch_whatsapp.assert_not_called()
    await db.rollback()


@pytest.mark.asyncio
async def test_lost_acceptance_commit_retains_durable_uncertainty(prepared, monkeypatch):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    actual = db.commit
    calls = 0
    async def commit():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise SQLAlchemyError("PRIVATE_COMMIT")
        await actual()
    monkeypatch.setattr(db, "commit", commit)
    identity = row.id
    with pytest.raises(SQLAlchemyError):
        await service._dispatch_one(row, user, template, "Notice")
    await db.rollback()
    await db.refresh(user)
    await db.refresh(template)
    saved = await db.get(NotificationLog, identity)
    assert json.loads(saved.payload_json)[MARKER]["state"] == "uncertain"
    assert saved.next_retry_at is None and saved.provider_message_id is None
    await service._dispatch_one(saved, user, template, "Notice")
    service.dispatch_whatsapp.assert_awaited_once()


@pytest.mark.asyncio
async def test_cancellation_keeps_claim_without_automatic_retry(prepared):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    service.dispatch_whatsapp.side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        await service._dispatch_one(row, user, template, "Notice")
    assert json.loads(row.payload_json)[MARKER]["state"] == "uncertain"
    assert row.next_retry_at is None and await service.process_retry_queue() == 0


@pytest.mark.asyncio
async def test_revocation_is_rechecked_for_a_queued_record(prepared):
    db, user, template, row, service = prepared
    await consent(db, user, template.code, False)
    row.next_retry_at = utc_now_naive()
    await db.commit()
    assert await service.process_retry_queue() == 1
    service.dispatch_whatsapp.assert_not_called()
    assert row.next_retry_at is None and row.status == Status.FALLIDO


@pytest.mark.parametrize("payload,status,reference", [
    ('{"_meta_whatsapp_dispatch":{"state":"accepted"}}', Status.PENDIENTE, "wamid.test-id"),
    ('{"_meta_whatsapp_dispatch":{"state":"accepted"}}', Status.ENVIADO, None),
    ("PRIVATE_INVALID_JSON", Status.ENVIADO, "PRIVATE_REF"),
])
def test_receipt_projection_does_not_invent_acceptance(payload, status, reference):
    result = receipt_metadata(payload, status, reference)
    assert result == {"acceptance_state":"unconfirmed", "provider_reference":None}


@pytest.mark.asyncio
async def test_generic_queued_whatsapp_requires_a_real_provider_ack(prepared):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    row.next_retry_at = utc_now_naive()
    await db.commit()
    assert await service.process_retry_queue() == 1
    service.dispatch_whatsapp.assert_awaited_once()
    assert row.provider_message_id == "wamid.test-id" and row.delivered_at is None
    assert json.loads(row.payload_json)[MARKER]["state"] == "accepted"


@pytest.mark.asyncio
async def test_reserved_attempt_marker_cannot_be_injected_by_sender_context(prepared, monkeypatch):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    monkeypatch.setattr(Service, "_rate_limited", classmethod(lambda cls, uid: False))
    logs = await service.send(user.id, template.code, {MARKER: {"state": "accepted"}},
                              channels=[Channel.WHATSAPP])
    assert len(logs) == 1
    assert json.loads(logs[0].payload_json)[MARKER]["attempt_id"]
    service.dispatch_whatsapp.assert_awaited_once()



@pytest.mark.asyncio
async def test_fresh_template_pause_prevents_initial_whatsapp_dispatch(prepared):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    template.is_active = False
    await db.commit()
    await service._dispatch_one(row, user, template, "Notice")
    service.dispatch_whatsapp.assert_not_awaited()
    assert row.status == Status.FALLIDO and row.next_retry_at is None


@pytest.mark.asyncio
async def test_preexisting_sent_record_without_claim_is_not_sent_again(prepared):
    db, user, template, row, service = prepared
    await consent(db, user, template.code)
    row.status = Status.ENVIADO
    row.provider_message_id = "wamid.historical"
    await db.commit()
    await service._dispatch_one(row, user, template, "Notice")
    service.dispatch_whatsapp.assert_not_awaited()
    assert row.status == Status.ENVIADO and row.provider_message_id == "wamid.historical"


def test_deeply_nested_private_payload_does_not_break_the_inbox():
    assert receipt_metadata("["*2000 + "0" + "]"*2000, Status.ENVIADO, None) == {
        "acceptance_state": "unconfirmed", "provider_reference": None,
    }
