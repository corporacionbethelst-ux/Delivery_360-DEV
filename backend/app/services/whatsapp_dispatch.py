"""Durable one-attempt WhatsApp records with current explicit recipient opt-in."""

import json
from uuid import uuid4

from sqlalchemy import select
from app.models.notification import (
    NotificationChannel as Channel,
    NotificationLog,
    NotificationPreference,
    NotificationTemplate,
    OmnichannelStatus as Status,
    utc_now_naive,
)
from app.models.user import User
from app.services.meta_whatsapp import configuration_ready

MARKER = "_meta_whatsapp_dispatch"


async def explicit_consent(db, user_id, event_code):
    return (
        await db.scalar(
            select(NotificationPreference.enabled).where(
                NotificationPreference.user_id == user_id,
                NotificationPreference.event_code == event_code,
                NotificationPreference.channel == Channel.WHATSAPP,
            )
        )
        is True
    )


async def dispatch_record(service, original, expected_user, template, body):
    db = service.db
    log = await db.scalar(
        select(NotificationLog)
        .where(NotificationLog.id == original.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if log is None or log.channel != Channel.WHATSAPP:
        raise RuntimeError("WhatsApp record unavailable")
    try:
        if not isinstance(log.payload_json, str) or len(log.payload_json) > 15000:
            raise ValueError("WhatsApp payload outside limit")
        payload = json.loads(log.payload_json or "{}")
    except (ValueError, TypeError, RecursionError):
        payload = None
    if not isinstance(payload, dict):
        log.status = Status.FALLIDO
        log.next_retry_at = None
        log.error_message = "Registro WhatsApp requiere revisión; no se envió"
        await db.commit()
        return
    if MARKER in payload:
        # A committed claim survives timeout, cancellation and process/SQL loss.
        # Neither a worker nor a repeated caller can start the external send again.
        log.next_retry_at = None
        await db.commit()
        return
    if (
        log.status != Status.PENDIENTE
        or log.sent_at is not None
        or log.provider_message_id
    ):
        log.next_retry_at = None
        await db.commit()
        return
    current_template = await db.scalar(
        select(NotificationTemplate)
        .where(
            NotificationTemplate.code == log.template_code,
            NotificationTemplate.is_active.is_(True),
        )
        .execution_options(populate_existing=True)
    )
    user = await db.scalar(
        select(User)
        .where(User.id == log.user_id)
        .execution_options(populate_existing=True)
    )
    if (
        current_template is None
        or user is None
        or not user.is_active
        or user.id != expected_user.id
        or not configuration_ready()
        or not await explicit_consent(db, user.id, log.template_code)
    ):
        log.status = Status.FALLIDO
        log.next_retry_at = None
        log.error_message = (
            "Configuración o permiso WhatsApp no confirmado; no se envió"
        )
        await db.commit()
        return
    attempt = str(uuid4())
    payload[MARKER] = {"state": "uncertain", "attempt_id": attempt}
    log.payload_json = json.dumps(payload, ensure_ascii=False)
    log.status = Status.PENDIENTE
    log.next_retry_at = None
    log.retry_count += 1
    log.error_message = (
        "Aceptación WhatsApp sin confirmar; no se reenviará automáticamente"
    )
    identity = log.id
    phone, code, language = (
        user.phone,
        current_template.code,
        current_template.language,
    )
    # Do not call Meta unless this claim is durable.
    await db.commit()
    result = await service.dispatch_whatsapp(phone, body, code, language)
    current = await db.scalar(
        select(NotificationLog)
        .where(NotificationLog.id == identity)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if current is None:
        raise RuntimeError("Claimed WhatsApp record unavailable")
    latest = json.loads(current.payload_json)
    if latest.get(MARKER, {}).get("attempt_id") != attempt:
        raise RuntimeError("WhatsApp attempt changed")
    if result.accepted:
        latest[MARKER]["state"] = "accepted"
        current.provider_message_id = result.message_id
        current.status = Status.ENVIADO
        current.sent_at = utc_now_naive()
        current.error_message = None
    elif result.state in ("rejected", "not_configured"):
        latest[MARKER]["state"] = "rejected"
        current.status = Status.FALLIDO
        current.error_message = (
            "WhatsApp no confirmó aceptación; revisar configuración y destinatario"
        )
    # An uncertain result retains PENDIENTE without next_retry_at, never ENTREGADO.
    current.payload_json = json.dumps(latest, ensure_ascii=False)
    current.next_retry_at = None
    current.delivered_at = None
    await db.commit()


def receipt_metadata(payload_text, status, provider_reference):
    try:
        payload = json.loads(payload_text or "{}")
        marker = payload.get(MARKER, payload.get("dispatch", {}))
        state = marker.get("state")
    except (ValueError, TypeError, AttributeError, RecursionError):
        state = None
    reference = (
        provider_reference
        if (
            isinstance(provider_reference, str)
            and provider_reference.startswith("wamid.")
            and 7 < len(provider_reference) <= 200
            and provider_reference.isascii()
            and not any(c.isspace() or not c.isprintable() for c in provider_reference)
        )
        else None
    )
    accepted = (
        state == "accepted" and status == Status.ENVIADO and reference is not None
    )
    return {
        "acceptance_state": (
            "accepted"
            if accepted
            else state if state in ("uncertain", "rejected") else "unconfirmed"
        ),
        "provider_reference": reference if accepted else None,
    }
