"""Malformed provider replies must not create acceptance or erase prior acceptance."""

from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest

from tests.test_notification_providers import configured, fake_fcm  # noqa: F401
from app.services import notification_providers as providers
from app.services.omnichannel_service import OmnichannelNotificationService as Service
from app.models.notification import NotificationChannel, NotificationLog, OmnichannelStatus


@pytest.mark.parametrize(
    "status,accepted",
    [
        ("accepted", True),
        ("scheduled", True),
        ("queued", True),
        ("sending", True),
        ("sent", True),
        ("delivered", True),
        ("read", True),
        ("failed", False),
        ("undelivered", False),
        ("canceled", False),
        ("receiving", False),
        ("received", False),
        ("future-unknown-status", False),
        ("", False),
        (None, False),
        (True, False),
        ([], False),
        ({}, False),
    ],
)
async def test_sms_requires_known_outbound_acceptance(configured, monkeypatch, status, accepted):
    close = Mock()
    modules = {
        "twilio.rest": NS(Client=Mock(return_value=NS(messages=NS(
            create=Mock(return_value=NS(sid="SM-test", status=status))
        )))),
        "twilio.http.http_client": NS(TwilioHttpClient=Mock(return_value=NS(session=NS(close=close)))),
    }
    monkeypatch.setattr(providers, "import_module", modules.__getitem__)
    assert await providers.send_sms("+15557654321", "Body") is accepted
    close.assert_called_once()


@pytest.mark.parametrize("sid", [None, False, [], {}, "", " "])
async def test_known_status_without_message_identity_is_not_accepted(configured, monkeypatch, sid):
    modules = {
        "twilio.rest": NS(Client=Mock(return_value=NS(messages=NS(
            create=Mock(return_value=NS(sid=sid, status="queued"))
        )))),
        "twilio.http.http_client": NS(TwilioHttpClient=Mock(return_value=NS(session=None))),
    }
    monkeypatch.setattr(providers, "import_module", modules.__getitem__)
    assert not await providers.send_sms("+15557654321", "Body")


@pytest.mark.parametrize("kind", ["none", "missing", "wrong_type", "wrong_length", "property", "constructor"])
async def test_malformed_later_batch_preserves_earlier_and_later_acceptance(configured, monkeypatch, kind):
    class Broken:
        @property
        def responses(self):
            raise RuntimeError("private-provider-value")

    def send(message, **kwargs):
        if "device-50" in message.tokens:
            return {
                "none": None,
                "missing": NS(),
                "wrong_type": NS(responses={}),
                "wrong_length": NS(responses=[]),
                "property": Broken(),
            }.get(kind)
        return NS(responses=[NS(success=True)] * len(message.tokens))

    _, _, messaging = fake_fcm(monkeypatch, send)
    if kind == "constructor":
        def build(**kwargs):
            if "device-50" in kwargs["tokens"]:
                raise ValueError("private-provider-value")
            return NS(**kwargs)
        messaging.MulticastMessage = build
    result = await providers.send_push([f"device-{i}" for i in range(101)], "T", "B", {})
    assert result.accepted and not result.invalid_tokens
    assert result.accepted_tokens == tuple([f"device-{i}" for i in range(50)] + ["device-100"])


@pytest.mark.parametrize("success", [1, 0, "false", "true", None, []])
async def test_push_success_is_exact_boolean_not_truthiness(configured, monkeypatch, success):
    _, _, messaging = fake_fcm(monkeypatch, None)
    messaging.send_each_for_multicast.return_value = NS(responses=[
        NS(success=True),
        NS(success=success, exception=messaging.UnregisteredError()),
        NS(success=False, exception=messaging.UnregisteredError()),
    ])
    result = await providers.send_push(["good", "uncertain", "unregistered"], "T", "B", {})
    assert result.accepted_tokens == ("good",)
    assert result.invalid_tokens == ("unregistered",)


async def test_conflicting_success_and_exception_are_unconfirmed(configured, monkeypatch):
    _, _, messaging = fake_fcm(monkeypatch, None)
    messaging.send_each_for_multicast.return_value = NS(responses=[
        NS(success=True, exception=messaging.UnregisteredError()),
        NS(success=False, exception=None),
    ])
    result = await providers.send_push(["conflict", "unknown"], "T", "B", {})
    assert not result.accepted and not result.invalid_tokens and not result.accepted_tokens


async def test_broken_item_property_does_not_erase_other_acceptance(configured, monkeypatch):
    class Broken:
        @property
        def success(self):
            raise RuntimeError("private-provider-value")
    _, _, messaging = fake_fcm(monkeypatch, None)
    messaging.send_each_for_multicast.return_value = NS(responses=[NS(success=True), Broken()])
    result = await providers.send_push(["good", "unknown"], "T", "B", {})
    assert result.accepted and result.accepted_tokens == ("good",) and not result.invalid_tokens


async def test_batch_responses_are_read_once(configured, monkeypatch):
    class Response:
        reads = 0
        @property
        def responses(self):
            self.reads += 1
            if self.reads != 1:
                raise RuntimeError("Repeated provider result access")
            return [NS(success=True)]
    response = Response()
    _, _, messaging = fake_fcm(monkeypatch, None)
    messaging.send_each_for_multicast.return_value = response
    assert (await providers.send_push(["good"], "T", "B", {})).accepted
    assert response.reads == 1


async def test_unknown_sms_status_stays_pending_without_sent_timestamp(configured, monkeypatch):
    modules = {
        "twilio.rest": NS(Client=Mock(return_value=NS(messages=NS(
            create=Mock(return_value=NS(sid="SM-test", status=None))
        )))),
        "twilio.http.http_client": NS(TwilioHttpClient=Mock(return_value=NS(session=None))),
    }
    monkeypatch.setattr(providers, "import_module", modules.__getitem__)
    db = NS(commit=AsyncMock(), execute=AsyncMock())
    log = NotificationLog(channel=NotificationChannel.SMS, retry_count=0)
    await Service(db, redis_client=False)._dispatch_one(
        log, NS(id="user", phone="+15557654321"), NS(code="notice"), "Body"
    )
    assert log.status == OmnichannelStatus.PENDIENTE and log.retry_count == 1
    assert log.sent_at is None
