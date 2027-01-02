"""Meta template transport contracts; no external connections or recipients."""

import json
from unittest.mock import Mock

import httpx
import pytest

from app.core.config import settings
from app.services import meta_whatsapp as meta


@pytest.fixture
def configured(monkeypatch):
    for key, value in {
        "NOTIFICATIONS_ENABLED": True,
        "WHATSAPP_ENABLED": True,
        "WHATSAPP_ACCESS_TOKEN": "PRIVATE_META_ACCESS_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID": "123456789012345",
        "WHATSAPP_GRAPH_VERSION": "v23.0",
        "NOTIFICATION_PROVIDER_TIMEOUT_SECONDS": 3,
    }.items():
        monkeypatch.setattr(settings, key, value)
    return value


def install(monkeypatch, response=None, failure=None):
    calls = []
    def handler(request):
        calls.append(request)
        if failure:
            raise failure
        return response if response is not None else httpx.Response(
            200, json={"messaging_product": "whatsapp", "messages": [{"id": "wamid.test-id"}]}
        )
    transport = httpx.MockTransport(handler)
    factory = Mock(return_value=transport)
    monkeypatch.setattr(meta.httpx, "HTTPTransport", factory)
    return calls, factory


@pytest.mark.asyncio
async def test_template_payload_tls_host_timeouts_and_acceptance(configured, monkeypatch):
    calls, factory = install(monkeypatch)
    result = await meta.send_whatsapp("+584120000000", "Aviso autorizado", "orden_cancelada", "es")
    assert result.accepted and result.message_id == "wamid.test-id"
    factory.assert_called_once_with(verify=True, retries=0, trust_env=False)
    request = calls[0]
    assert str(request.url) == "https://graph.facebook.com/v23.0/123456789012345/messages"
    assert request.method == "POST" and len(calls) == 1
    assert request.headers["Authorization"] == "Bearer PRIVATE_META_ACCESS_TOKEN"
    assert request.extensions["timeout"] == dict(connect=3.0, read=3.0, write=3.0, pool=3.0)
    assert json.loads(request.content) == {
        "messaging_product": "whatsapp", "to": "584120000000", "type": "template",
        "template": {"name": "orden_cancelada", "language": {"code": "es"},
                     "components": [{"type": "body", "parameters": [{"type": "text", "text": "Aviso autorizado"}]}]},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [
    ("WHATSAPP_ENABLED", False), ("NOTIFICATIONS_ENABLED", False),
    ("WHATSAPP_ACCESS_TOKEN", None), ("WHATSAPP_ACCESS_TOKEN", "secret\nvalue"),
    ("WHATSAPP_PHONE_NUMBER_ID", "../foreign"), ("WHATSAPP_GRAPH_VERSION", "https://foreign"),
])
async def test_incomplete_configuration_never_starts_transport(configured, monkeypatch, field, value):
    monkeypatch.setattr(settings, field, value)
    calls, _ = install(monkeypatch)
    assert (await meta.send_whatsapp("+584120000000", "Body", "event", "es")).state == "not_configured"
    assert not calls


@pytest.mark.asyncio
@pytest.mark.parametrize("phone,body,code,language", [
    ("04120000000", "Body", "event", "es"), ("+584120000000", "", "event", "es"),
    ("+584120000000", "x" * 1025, "event", "es"),
    ("+584120000000", "Body", "../event", "es"),
    ("+584120000000", "Body", "event", "es<script>"),
])
async def test_invalid_destination_or_template_does_not_call_meta(configured, monkeypatch, phone, body, code, language):
    calls, _ = install(monkeypatch)
    assert not (await meta.send_whatsapp(phone, body, code, language)).accepted
    assert not calls


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [
    {}, {"messages": [{"id": "wamid.test-id"}]},
    {"messaging_product": "whatsapp", "messages": []},
    {"messaging_product": "whatsapp", "messages": [{"id": True}]},
    {"messaging_product": "whatsapp", "messages": [{"id": "wamid.private\nvalue"}]},
    {"messaging_product": "whatsapp", "messages": [{"id": "wamid.test-id", "message_status": "delivered"}]},
    {"messaging_product": "whatsapp", "messages": [{"id": "wamid.test-id"}], "error": {}},
])
async def test_malformed_or_contradictory_acknowledgement_is_uncertain(configured, monkeypatch, body):
    install(monkeypatch, httpx.Response(200, json=body))
    result = await meta.send_whatsapp("+584120000000", "Body", "event", "es")
    assert result.state == "uncertain" and result.message_id is None


@pytest.mark.asyncio
@pytest.mark.parametrize("status,state", [(400,"rejected"),(401,"rejected"),(429,"rejected"),(503,"uncertain"),(302,"uncertain")])
async def test_errors_and_redirects_are_not_retried_or_followed(configured, monkeypatch, status, state, caplog):
    calls, _ = install(monkeypatch, httpx.Response(status, content=b"PRIVATE_PROVIDER_BODY", headers={"Location":"https://foreign.test"}))
    result = await meta.send_whatsapp("+584120000000", "Body", "event", "es")
    assert result.state == state and len(calls) == 1
    for private in ("PRIVATE_PROVIDER_BODY", "PRIVATE_META_ACCESS_TOKEN", "584120000000"):
        assert private not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("content", [
    b'{"messaging_product":"whatsapp","messages":[{"id":"wamid.good"}],"messages":[]}',
    b"x" * (meta.MAX_REPLY + 1), b"not-json",
])
async def test_reply_is_bounded_and_duplicate_fields_are_not_accepted(configured, monkeypatch, content):
    install(monkeypatch, httpx.Response(200, content=content))
    assert (await meta.send_whatsapp("+584120000000", "Body", "event", "es")).state == "uncertain"


@pytest.mark.asyncio
async def test_timeout_is_uncertain_without_exposing_details(configured, monkeypatch, caplog):
    calls, _ = install(monkeypatch, failure=httpx.ReadTimeout("PRIVATE_META_ACCESS_TOKEN"))
    result = await meta.send_whatsapp("+584120000000", "Body", "event", "es")
    assert result.state == "uncertain" and len(calls) == 1
    assert "PRIVATE_META_ACCESS_TOKEN" not in caplog.text


@pytest.mark.asyncio
async def test_cleanup_cannot_erase_an_acknowledgement(configured, monkeypatch):
    calls, factory = install(monkeypatch)
    transport = factory.return_value
    monkeypatch.setattr(transport, "close", Mock(side_effect=RuntimeError("PRIVATE_CLOSE")))
    assert (await meta.send_whatsapp("+584120000000", "Body", "event", "es")).accepted
    assert len(calls) == 1
