"""Meta WhatsApp Cloud template transport; acceptance is never delivery.

No endpoint override, redirect, provider retry or SDK initialization. The caller
must own a durable no-resend claim and a current explicit recipient preference.
"""

from dataclasses import dataclass
import json
import logging
import re

import httpx

from app.core.config import settings
from app.services.notification_providers import provider_timeout, run_provider

logger = logging.getLogger(__name__)
PHONE = re.compile(r"\+[1-9][0-9]{6,14}\Z")
IDENTITY = re.compile(r"[0-9]{5,32}\Z")
VERSION = re.compile(r"v[1-9][0-9]{0,2}\.[0-9]{1,2}\Z")
TEMPLATE = re.compile(r"[a-z0-9_]{1,50}\Z")
LANGUAGE = re.compile(r"[a-z]{2}(?:_[A-Z]{2})?\Z")
MAX_REPLY = 32768


@dataclass(frozen=True)
class WhatsAppResult:
    state: str
    message_id: str | None = None

    @property
    def accepted(self) -> bool:
        return self.state == "accepted" and self.message_id is not None


def configuration_ready() -> bool:
    token = settings.WHATSAPP_ACCESS_TOKEN
    return bool(
        settings.NOTIFICATIONS_ENABLED
        and settings.WHATSAPP_ENABLED
        and IDENTITY.fullmatch(settings.WHATSAPP_PHONE_NUMBER_ID or "")
        and VERSION.fullmatch(settings.WHATSAPP_GRAPH_VERSION or "")
        and isinstance(token, str)
        and token.isascii()
        and 12 <= len(token) <= 4096
        and not any(c.isspace() or not c.isprintable() for c in token)
    )


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate provider field")
        result[key] = value
    return result


def _reply(response: httpx.Response) -> WhatsAppResult:
    # No exception message, recipient, credential or provider body is retained.
    if response.status_code not in (200, 201):
        return WhatsAppResult(
            "rejected"
            if response.status_code in (400, 401, 403, 404, 422, 429)
            else "uncertain"
        )
    body = bytearray()
    for chunk in response.iter_bytes():
        body.extend(chunk)
        if len(body) > MAX_REPLY:
            return WhatsAppResult("uncertain")
    try:
        data = json.loads(bytes(body), object_pairs_hook=_object)
        messages = data.get("messages") if isinstance(data, dict) else None
        if (
            not isinstance(data, dict)
            or data.get("messaging_product") != "whatsapp"
            or "error" in data
            or not isinstance(messages, list)
            or len(messages) != 1
            or not isinstance(messages[0], dict)
        ):
            return WhatsAppResult("uncertain")
        message = messages[0]
        identity = message.get("id")
        state = message.get("message_status")
        if (
            not isinstance(identity, str)
            or not identity.isascii()
            or not identity.startswith("wamid.")
            or not 7 < len(identity) <= 200
            or any(c.isspace() or not c.isprintable() for c in identity)
            or (
                state is not None
                and state not in ("accepted", "held_for_quality_assessment")
            )
        ):
            return WhatsAppResult("uncertain")
        return WhatsAppResult("accepted", identity)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        return WhatsAppResult("uncertain")


def _send_sync(phone: str, body: str, code: str, language: str) -> WhatsAppResult:
    if not configuration_ready():
        return WhatsAppResult("not_configured")
    timeout = provider_timeout()
    # Direct transport avoids high-level client INFO logs containing sender IDs.
    transport = httpx.HTTPTransport(verify=True, retries=0, trust_env=False)
    response = None
    try:
        request = httpx.Request(
            "POST",
            "https://graph.facebook.com/"
            + (settings.WHATSAPP_GRAPH_VERSION or "")
            + "/"
            + (settings.WHATSAPP_PHONE_NUMBER_ID or "")
            + "/messages",
            headers={
                "Authorization": "Bearer " + (settings.WHATSAPP_ACCESS_TOKEN or "")
            },
            json={
                "messaging_product": "whatsapp",
                "to": phone[1:],
                "type": "template",
                "template": {
                    "name": code,
                    "language": {"code": language},
                    "components": [
                        {"type": "body", "parameters": [{"type": "text", "text": body}]}
                    ],
                },
            },
            extensions={
                "timeout": {
                    name: timeout for name in ("connect", "read", "write", "pool")
                }
            },
        )
        response = transport.handle_request(request)
        return _reply(response)
    except Exception:
        return WhatsAppResult("uncertain")
    finally:
        for resource in (response, transport):
            if resource is not None:
                try:
                    resource.close()
                except Exception:
                    logger.warning("WhatsApp transport cleanup failed")


async def send_whatsapp(
    phone: str | None, body: str, code: str, language: str
) -> WhatsAppResult:
    if not configuration_ready():
        return WhatsAppResult("not_configured")
    if (
        not isinstance(phone, str)
        or not PHONE.fullmatch(phone)
        or not isinstance(body, str)
        or not body.strip()
        or len(body) > 1024
        or not isinstance(code, str)
        or not TEMPLATE.fullmatch(code)
        or not isinstance(language, str)
        or not LANGUAGE.fullmatch(language)
    ):
        return WhatsAppResult("rejected")
    return await run_provider(lambda: _send_sync(phone, body, code, language))
