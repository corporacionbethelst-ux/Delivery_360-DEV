"""Exercise the image's installed transports offline with synthetic credentials.

Use --network none, read-only filesystem, PYTHONPATH=/app and workdir /tmp.
No real provider configuration, recipient delivery or homologation is verified.
"""

import argparse
import asyncio
from contextlib import ExitStack
from importlib.util import find_spec
import json
import platform
import sys
from types import SimpleNamespace
from unittest.mock import patch

META_CHECKS = (
    "meta.template_ack", "meta.malformed_ack", "meta.rate_limit",
    "meta.server_error", "meta.timeout", "meta.cleanup_ack",
    "meta.master_pause", "meta.channel_pause",
)
SMS_CHECKS = (
    "sms.known_statuses", "sms.missing_sid", "sms.invalid_phone",
    "sms.rate_limit", "sms.timeout", "sms.cleanup_ack", "sms.master_pause",
)
BASE_CHECKS = ("base.optional_sdks_absent", *META_CHECKS)
PROVIDER_CHECKS = (
    "push.multicast", "push.master_pause", *SMS_CHECKS, *META_CHECKS,
)
NETWORK_GUARDS = (
    "socket.create_connection", "socket.socket.connect",
    "socket.socket.connect_ex", "socket.getaddrinfo",
)
ERROR = "Offline provider image contract failed; private details omitted."


def check_base():
    for name in ("firebase_admin", "twilio"):
        if find_spec(name) is not None:
            raise RuntimeError("Unexpected optional provider in base runtime")


async def check_meta():
    import httpx
    from app.services import meta_whatsapp as meta

    config = SimpleNamespace(
        NOTIFICATIONS_ENABLED=True, WHATSAPP_ENABLED=True,
        WHATSAPP_PHONE_NUMBER_ID="123456789012345",
        WHATSAPP_GRAPH_VERSION="v23.0",
        WHATSAPP_ACCESS_TOKEN="offline-synthetic-meta-token",
        NOTIFICATION_PROVIDER_TIMEOUT_SECONDS=7.0,
        NOTIFICATION_PROVIDER_CONCURRENCY=1,
    )
    from app.services import notification_providers as providers
    mode = "accepted"
    requests = []
    factories = []

    def request(req):
        requests.append(True)
        assert req.method == "POST"
        assert str(req.url) == "https://graph.facebook.com/v23.0/123456789012345/messages"
        assert req.headers["Authorization"] == "Bearer offline-synthetic-meta-token"
        assert req.extensions["timeout"] == dict(connect=7.0, read=7.0, write=7.0, pool=7.0)
        data = json.loads(req.content)
        assert data == {
            "messaging_product": "whatsapp", "to": "15557654321", "type": "template",
            "template": {
                "name": "offline_notice", "language": {"code": "es"},
                "components": [{"type": "body", "parameters": [
                    {"type": "text", "text": "Offline WhatsApp body"}
                ]}],
            },
        }
        if mode == "timeout":
            raise httpx.ReadTimeout("PRIVATE_OFFLINE_META_EXCEPTION")
        if mode == "rate_limit":
            return httpx.Response(429, json={"error": {"message": "PRIVATE_OFFLINE_BODY"}})
        if mode == "server_error":
            return httpx.Response(503, content=b"PRIVATE_OFFLINE_BODY")
        if mode == "malformed":
            return httpx.Response(200, json={"messaging_product": "whatsapp", "messages": []})
        return httpx.Response(200, json={
            "messaging_product": "whatsapp",
            "messages": [{"id": "wamid.offline-template-id"}],
        })

    def transport(**kwargs):
        assert kwargs == {"verify": True, "retries": 0, "trust_env": False}
        factories.append(True)
        value = httpx.MockTransport(request)
        if mode == "cleanup":
            def close():
                raise RuntimeError("PRIVATE_OFFLINE_META_CLOSE")
            value.close = close
        return value

    async def send():
        return await meta.send_whatsapp(
            "+15557654321", "Offline WhatsApp body", "offline_notice", "es"
        )

    with patch.object(meta, "settings", config), patch.object(
        providers, "settings", config
    ), patch.object(httpx, "HTTPTransport", transport):
        result = await send()
        assert result.accepted and result.message_id == "wamid.offline-template-id"
        for mode, state in (
            ("malformed", "uncertain"), ("rate_limit", "rejected"),
            ("server_error", "uncertain"), ("timeout", "uncertain"),
        ):
            result = await send()
            assert result.state == state and result.message_id is None
        mode = "cleanup"
        assert (await send()).accepted
        assert len(requests) == len(factories) == 6
        config.NOTIFICATIONS_ENABLED = False
        assert (await send()).state == "not_configured"
        config.NOTIFICATIONS_ENABLED = True
        config.WHATSAPP_ENABLED = False
        assert (await send()).state == "not_configured"
        assert len(requests) == len(factories) == 6
    return list(META_CHECKS)


async def check_providers():
    from app.services import notification_providers as providers
    import firebase_admin as firebase
    from firebase_admin import credentials, _http_client
    from google.auth.credentials import AnonymousCredentials
    from requests.exceptions import ReadTimeout
    from twilio.base.exceptions import TwilioRestException
    from twilio.http.http_client import TwilioHttpClient
    from twilio.http.response import Response

    class OfflineCredential(credentials.Base):
        def get_credential(self):
            return AnonymousCredentials()

    config = SimpleNamespace(
        NOTIFICATIONS_ENABLED=True,
        FCM_CREDENTIALS_JSON_PATH="offline-not-a-credential-file.json",
        FCM_PROJECT_ID="offline-project",
        NOTIFICATION_PROVIDER_TIMEOUT_SECONDS=7.0,
        NOTIFICATION_PROVIDER_CONCURRENCY=1,
        TWILIO_ACCOUNT_SID="AC" + "0" * 32,
        TWILIO_AUTH_TOKEN="offline-synthetic-token",
        TWILIO_FROM_NUMBER="+15551234567",
    )
    push_calls = []
    sms_calls = []
    sms_reply = {"sid": "SM" + "0" * 32, "status": "queued"}
    mode = "normal"

    def push_body(client, method, **kwargs):
        assert client.timeout == 7.0 and method == "post"
        assert kwargs["url"].endswith("/v1/projects/offline-project/messages:send")
        push_calls.append(kwargs["json"]["message"]["token"])
        return {"name": "projects/offline-project/messages/offline"}

    def sms_request(client, method, url, **kwargs):
        assert client.timeout == 7.0 and method == "POST"
        assert url == "https://api.twilio.com/2010-04-01/Accounts/" + config.TWILIO_ACCOUNT_SID + "/Messages.json"
        assert client.session.get_adapter(url).max_retries.total == 0
        assert kwargs["data"]["From"] == config.TWILIO_FROM_NUMBER
        assert kwargs["data"]["To"] == "+15557654321"
        assert kwargs["data"]["Body"] == "Offline body"
        sms_calls.append(True)
        if mode == "rate_limit":
            return Response(429, json.dumps({"code": 20429, "message": "PRIVATE_OFFLINE_BODY"}))
        if mode == "timeout":
            raise ReadTimeout("PRIVATE_OFFLINE_SMS_EXCEPTION")
        return Response(201, json.dumps(sms_reply))

    with patch.object(providers, "settings", config), patch.object(
        credentials, "Certificate", return_value=OfflineCredential()
    ) as certificate, patch.object(
        _http_client.JsonHttpClient, "body", push_body
    ), patch.object(
        TwilioHttpClient, "request", sms_request
    ):
        app = providers._fcm_app(firebase, credentials, 7.0)
        try:
            result = await providers.send_push(
                ["offline-one", "offline-two"], "Offline", "Body", {"id": "offline"}
            )
            assert result.accepted and not result.invalid_tokens
            assert set(result.accepted_tokens) == {"offline-one", "offline-two"}
            assert sorted(push_calls) == ["offline-one", "offline-two"]
            assert await providers.send_sms("+15557654321", "Offline body")
            for status, expected in (
                ("accepted", True), ("delivered", True), (None, False),
                ("unknown", False), ("failed", False), ([], False),
            ):
                sms_reply["status"] = status
                assert await providers.send_sms("+15557654321", "Offline body") is expected
            assert len(sms_calls) == 7
            sms_reply.update(sid=None, status="queued")
            assert not await providers.send_sms("+15557654321", "Offline body")
            assert len(sms_calls) == 8
            assert not await providers.send_sms("04120000000", "Offline body")
            assert len(sms_calls) == 8
            sms_reply["sid"] = "SM" + "0" * 32
            for mode, expected_error in (
                ("rate_limit", TwilioRestException), ("timeout", ReadTimeout),
            ):
                try:
                    await providers.send_sms("+15557654321", "Offline body")
                except expected_error:
                    pass
                else:
                    raise AssertionError("Expected a non-accepted SDK outcome")
            mode = "normal"
            with patch("requests.Session.close", side_effect=RuntimeError("PRIVATE_OFFLINE_SMS_CLOSE")):
                assert await providers.send_sms("+15557654321", "Offline body")
            assert len(sms_calls) == 11
            certificate.assert_called_once_with(config.FCM_CREDENTIALS_JSON_PATH)
            config.NOTIFICATIONS_ENABLED = False
            assert not await providers.send_sms("+15557654321", "Offline body")
            assert not (await providers.send_push(["offline-one"], "T", "B", {})).accepted
            assert len(push_calls) == 2 and len(sms_calls) == 11
        finally:
            firebase.delete_app(app)
    return ["push.multicast", "push.master_pause", *SMS_CHECKS, *(await check_meta())]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", choices=("base", "providers"), required=True)
    args = parser.parse_args(argv)
    try:
        with ExitStack() as stack:
            guards = [
                stack.enter_context(patch(name, side_effect=RuntimeError("Network forbidden")))
                for name in NETWORK_GUARDS
            ]
            if args.expected == "base":
                check_base()
                checks = ["base.optional_sdks_absent", *asyncio.run(check_meta())]
                expected = BASE_CHECKS
            else:
                checks = asyncio.run(check_providers())
                expected = PROVIDER_CHECKS
            assert tuple(checks) == expected
            for guard in guards:
                guard.assert_not_called()
        result = {
            "schema": 1, "runtime": args.expected,
            "offline_contract": "passed", "external_delivery_verified": False,
            "network_calls": 0, "checks": checks,
            "python": f"{sys.version_info.major}.{sys.version_info.minor}",
            "platform": f"{sys.platform}-{platform.machine()}",
        }
    except Exception:
        print(ERROR, file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
