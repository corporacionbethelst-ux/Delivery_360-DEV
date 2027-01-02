"""
Fase 9 — Servicio omnicanal de notificaciones (Delivery360).

DISEÑO:
- No reemplaza al NotificationService legacy (tabla `notifications`, usado por
  alertas operacionales); conviven. Este servicio escribe en notification_logs.
- Providers firebase-admin / twilio son OPCIONALES y se cargan al utilizarlos.
  Sin aceptación externa → reintento, nunca éxito simulado. IN_APP conserva
  su persistencia independiente; no se inventa una entrega sustituta.
- Redis async SOLO vía `from redis import asyncio as aioredis` (regla heredada).
- Plantillas cacheadas en Redis TTL 1h con fallback a DB si Redis está caído.
- Dedupe: hash(template_code+entity_id+ventana_5min) → skippa reenvíos <5 min.
- Rate limit interno: 10 eventos/min/usuario (patrón dict _update_windows de
  tracking_scheduler de Fase 8).
- Reintentos exponenciales: base NOTIFICATION_RETRY_BACKOFF_SEC, máx
  NOTIFICATION_MAX_RETRIES; agotados → FALLIDO.
- Fan-out WS: publica NEW_NOTIFICATION en Redis Pub/Sub
  `notifications:user:{id}` — UN solo suscriptor hace fan-out (regla 6).
"""

from __future__ import annotations

import hashlib
from html import escape
import json
import logging
import re
import time
import uuid
from types import ModuleType
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.serialization import utc_isoformat
from app.core.email_service import send_smtp_email
from app.models.notification import (
    NotificationChannel,
    NotificationLog,
    NotificationPreference,
    NotificationTemplate,
    OmnichannelStatus,
    UserDeviceToken,
)
from app.models.user import User
from app.services.notification_providers import send_push, send_sms
from app.services.notification_devices import DeviceRevision, device_revisions

logger = logging.getLogger(__name__)

# Redis async NATIVO (redis>=5). PROHIBIDO el paquete deprecado `aioredis`.
aioredis: ModuleType | None = None
try:  # pragma: no cover
    from redis import asyncio as _redis_asyncio

    aioredis = _redis_asyncio

    REDIS_LIB_AVAILABLE = True
except Exception:
    aioredis = None
    REDIS_LIB_AVAILABLE = False


_VAR_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")

# Regla por rol (Paso 1): riders→PUSH, managers→PUSH+EMAIL, clientes→IN_APP+EMAIL
ROLE_DEFAULT_CHANNELS: Dict[str, List[NotificationChannel]] = {
    "REPARTIDOR": [NotificationChannel.PUSH],
    "RIDER": [NotificationChannel.PUSH],
    "GERENTE": [NotificationChannel.PUSH, NotificationChannel.EMAIL],
    "MANAGER": [NotificationChannel.PUSH, NotificationChannel.EMAIL],
    "ADMINISTRADOR": [NotificationChannel.PUSH, NotificationChannel.EMAIL],
    "SUPERADMIN": [NotificationChannel.PUSH, NotificationChannel.EMAIL],
    "CLIENTE": [NotificationChannel.IN_APP, NotificationChannel.EMAIL],
    "CUSTOMER": [NotificationChannel.IN_APP, NotificationChannel.EMAIL],
    "OPERADOR": [NotificationChannel.IN_APP],
}


def utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class RenderError(Exception):
    """Error controlable de renderizado (nunca llega al caller: se loguea)."""


def render_template(template_body: str, context: Dict[str, Any]) -> str:
    """Renderiza {{variable}}. Variables faltantes → '' + warning (NUNCA lanza).

    Devuelve siempre string; jamás propaga excepción al llamador (regla Paso 3).
    """

    def _sub(m: re.Match) -> str:
        key = m.group(1)
        if key in context and context[key] is not None:
            return str(context[key])
        logger.warning("Notificación: variable faltante '%s' → sustituida por ''", key)
        return ""

    try:
        return _VAR_RE.sub(_sub, template_body or "")
    except Exception as exc:  # doble red de seguridad
        logger.error("Render inesperado falló (%s); devolviendo plantilla cruda", exc)
        return template_body or ""


def build_dedupe_key(
    template_code: str, entity_id: Optional[Any], window_ts: Optional[float] = None
) -> str:
    """hash(template_code + entity_id + ventana_5min) — 120 chars max."""
    ts = window_ts if window_ts is not None else time.time()
    window = int(ts // 300)  # ventana de 5 minutos
    raw = f"{template_code}|{entity_id or 'global'}|{window}"
    return hashlib.sha256(raw.encode()).hexdigest()[:120]


def compute_next_retry_at(retry_count: int) -> datetime:
    """Backoff exponencial: base * 2^retry_count segundos."""
    base = max(1, int(settings.NOTIFICATION_RETRY_BACKOFF_SEC))
    delay = base * (2 ** max(0, retry_count))
    return utc_now_naive() + timedelta(seconds=delay)


class OmnichannelNotificationService:
    """Servicio omnicanal Fase 9 (plantillas + logs + preferencias + providers)."""

    def __init__(self, db: AsyncSession, redis_client: Optional[Any] = None):
        self.db = db
        self._redis = redis_client  # inyectable para tests; lazy si None
        # Cache local de plantillas como último fallback (dict simple)
        self._local_template_cache: Dict[str, tuple] = {}

    # ------------------------------------------------------------------
    # Redis helpers (todo tolerante a fallos: Redis caído nunca rompe envío)
    # ------------------------------------------------------------------
    async def _get_redis(self):
        # -1 centinela: ya se intentó conectar y falló → no reintentar por request
        if self._redis is not None and self._redis is not False:
            return self._redis
        if self._redis is False or not REDIS_LIB_AVAILABLE or aioredis is None:
            return None
        try:
            client = aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=2,
            )
            await client.ping()
            self._redis = client
            return client
        except Exception as exc:
            logger.warning("Redis no disponible para notificaciones: %s", exc)
            self._redis = False  # degrade suave: no reintenta en cada envío
            return None

    async def _get_template(self, code: str) -> Optional[NotificationTemplate]:
        """Plantilla con cache Redis TTL 1h + fallback DB."""
        r = await self._get_redis()
        cache_key = f"notif:template:{code}"
        if r is not None:
            try:
                cached = await r.get(cache_key)
                if cached:
                    data = json.loads(cached)
                    return NotificationTemplate(**data)
            except Exception as exc:
                logger.warning("Cache plantilla ilegible (%s): %s", code, exc)

        result = await self.db.execute(
            select(NotificationTemplate).where(NotificationTemplate.code == code)
        )
        tpl = result.scalar_one_or_none()
        if tpl is None:
            return None

        if r is not None:
            try:
                payload = {
                    "code": tpl.code,
                    "channel": (
                        tpl.channel.value
                        if hasattr(tpl.channel, "value")
                        else str(tpl.channel)
                    ),
                    "subject": tpl.subject,
                    "body_template": tpl.body_template,
                    "language": tpl.language,
                    "is_active": bool(tpl.is_active),
                }
                await r.set(
                    cache_key,
                    json.dumps(payload),
                    ex=settings.NOTIFICATION_TEMPLATE_CACHE_TTL_SEC,
                )
            except Exception as exc:
                logger.warning("No se pudo cachear plantilla %s: %s", code, exc)
        return tpl

    # ------------------------------------------------------------------
    # Rate limit (patrón dict _update_windows de tracking Fase 8)
    # ------------------------------------------------------------------
    _rate_windows: Dict[str, List[float]] = {}

    @classmethod
    def _rate_limited(cls, user_id: Any) -> bool:
        now = time.time()
        key = str(user_id)
        window = cls._rate_windows.setdefault(key, [])
        window[:] = [t for t in window if now - t < 60]
        if len(window) >= settings.NOTIFICATION_RATE_LIMIT_PER_MIN:
            return True
        window.append(now)
        # Poda global suave para no crecer sin límite
        if len(cls._rate_windows) > 10000:
            stale = [
                k for k, v in cls._rate_windows.items() if not v or now - max(v) > 120
            ]
            for k in stale:
                cls._rate_windows.pop(k, None)
        return False

    # ------------------------------------------------------------------
    # Preferencias por usuario + rol
    # ------------------------------------------------------------------
    async def resolve_channels(
        self,
        user: User,
        template: NotificationTemplate,
        event_code: str,
        channels: Optional[List[NotificationChannel]] = None,
    ) -> List[NotificationChannel]:
        """Canales efectivos: override explícito > preferencias > default por rol.

        Las preferencias deshabilitadas filtran SIEMPRE (incluso overrides),
        salvo que el canal sea IN_APP (inbox garantizado, regla de negocio).
        """
        requested = channels or ROLE_DEFAULT_CHANNELS.get(
            getattr(
                getattr(user, "role", None), "value", str(getattr(user, "role", ""))
            ),
            [NotificationChannel.IN_APP],
        )

        pref_rows = await self.db.execute(
            select(NotificationPreference).where(
                NotificationPreference.user_id == user.id,
                NotificationPreference.event_code == event_code,
            )
        )
        prefs = {p.channel: p.enabled for p in pref_rows.scalars().all()}

        if channels is None and prefs.get(NotificationChannel.WHATSAPP) is True:
            requested = [*requested, NotificationChannel.WHATSAPP]
        resolved: List[NotificationChannel] = []
        for ch in requested:
            if ch == NotificationChannel.WHATSAPP:
                if settings.WHATSAPP_ENABLED and prefs.get(ch) is True:
                    resolved.append(ch)
                continue
            enabled = prefs.get(ch, True)
            if enabled or ch == NotificationChannel.IN_APP:
                resolved.append(ch)
        # Garantizar entrega in-app mínima para campana (siempre se registra)
        return resolved or [NotificationChannel.IN_APP]

    # ------------------------------------------------------------------
    # API principal
    # ------------------------------------------------------------------
    async def send(
        self,
        user_id: Any,
        template_code: str,
        context: Dict[str, Any],
        channels: Optional[List[NotificationChannel]] = None,
        delivery_id: Optional[Any] = None,
        payout_id: Optional[Any] = None,
        title: Optional[str] = None,
    ) -> List[NotificationLog]:
        """Envío omnicanal. NUNCA lanza excepciones al caller: devuelve [].

        Pasos: plantilla → dedupe → rate-limit → render → logs PENDIENTE →
        dispatch secuencial por sesión → pub/sub NEW_NOTIFICATION.
        """
        try:
            from app.services.terminal_notifications import MANAGED_EVENTS

            if template_code in MANAGED_EVENTS:
                logger.warning(
                    "Managed notifications require a coordinated business event"
                )
                return []
            return await self._send_inner(
                user_id,
                template_code,
                context,
                channels,
                delivery_id,
                payout_id,
                title,
            )
        except Exception as exc:
            # Regla Fase 4: un fallo de notificación JAMÁS interrumpe el flujo de negocio
            # A SQL failure requires rollback before this session can be reused.
            # Do not discard caller work for an unrelated Python/provider error.
            if isinstance(exc, SQLAlchemyError):
                try:
                    await self.db.rollback()
                except Exception:
                    logger.error("Notification transaction rollback failed")
            logger.error("Notification dispatch failed")
            return []

    async def _send_inner(
        self,
        user_id: Any,
        template_code: str,
        context: Dict[str, Any],
        channels: Optional[List[NotificationChannel]],
        delivery_id: Any,
        payout_id: Any,
        title: Optional[str],
    ) -> List[NotificationLog]:
        if not settings.NOTIFICATIONS_ENABLED:
            # Flag apagado → todo queda IN_APP stub (test unitario lo exige)
            channels = [NotificationChannel.IN_APP]

        user = (
            await self.db.execute(
                select(User).where(User.id == user_id, User.is_active.is_(True))
            )
        ).scalar_one_or_none()
        if user is None or not user.is_active:
            logger.warning("Notification recipient unavailable")
            return []

        template = await self._get_template(template_code)
        if template is None or not template.is_active:
            logger.warning("Plantilla %s inexistente o inactiva", template_code)
            return []

        entity_id = payout_id or delivery_id or context.get("entity_id")
        dedupe_key = build_dedupe_key(template_code, entity_id)
        existing = (
            await self.db.execute(
                select(NotificationLog.id).where(
                    NotificationLog.dedupe_key == dedupe_key
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            logger.info(
                "Dedupe: %s ya enviado en la ventana actual (skip)", template_code
            )
            return []

        if self._rate_limited(user_id):
            logger.warning("Rate limit notificaciones alcanzado para user %s", user_id)
            return []

        body = render_template(template.body_template, context)
        rendered_subject = (
            render_template(template.subject, context) if template.subject else None
        )
        notif_title = (
            title or rendered_subject or template_code.replace("_", " ").capitalize()
        )

        effective = await self.resolve_channels(user, template, template_code, channels)
        if not settings.NOTIFICATIONS_ENABLED:
            effective = [NotificationChannel.IN_APP]

        logs: List[NotificationLog] = []
        created_keys: set = (
            set()
        )  # dedupe intra-call (mismo canal para varias entidades)
        for ch in effective:
            key = f"{dedupe_key}:{ch.value}"  # dedupe por canal
            if key in created_keys:
                # send() NUNCA debe estallar: si otra entidad del mismo batch ya
                # ocupó la clave, se omite el duplicado en vez de violar el UNIQUE.
                logger.info(
                    "Dedupe intra-lote: %s ya encolado en esta ventana (skip)", key[:16]
                )
                continue
            created_keys.add(key)
            log = NotificationLog(
                id=uuid.uuid4(),
                user_id=user.id,
                template_code=template_code,
                delivery_id=delivery_id,
                payout_id=payout_id,
                channel=ch,
                status=OmnichannelStatus.PENDIENTE,
                retry_count=0,
                payload_json=json.dumps(
                    (
                        {
                            k: v
                            for k, v in context.items()
                            if k != "_meta_whatsapp_dispatch"
                        }
                        if ch == NotificationChannel.WHATSAPP
                        else context
                    ),
                    default=str,
                ),
                dedupe_key=key,
                title=notif_title[:255],
                body=body,
                created_at=utc_now_naive(),
            )
            self.db.add(log)
            logs.append(log)

        if not logs:
            return []

        try:
            await self.db.commit()
        except Exception as exc:
            # Carrera real entre workers/requests contra uq_notiflogs_dedupe_key.
            # CRÍTICO (auditoría): si el UNIQUE explotó, SQLAlchemy revierte la
            # transacción automáticamente; cualquier sentencia siguiente sobre la
            # misma sesión sin rollback previo cae en PendingRollbackError y
            # send() devolvería [] silenciosamente (notificación perdida).
            await self.db.rollback()
            from sqlalchemy.dialects.postgresql import insert as pg_insert

            inserted_any = False
            for log in logs:
                stmt = (
                    pg_insert(NotificationLog)
                    .values(
                        id=log.id,
                        user_id=log.user_id,
                        template_code=log.template_code,
                        delivery_id=log.delivery_id,
                        payout_id=log.payout_id,
                        channel=log.channel,
                        status=OmnichannelStatus.PENDIENTE,
                        payload_json=log.payload_json,
                        dedupe_key=log.dedupe_key,
                        title=log.title,
                        body=log.body,
                        created_at=log.created_at,
                    )
                    .on_conflict_do_nothing(index_elements=["dedupe_key"])
                )
                res = await self.db.execute(stmt)
                if res.rowcount:
                    inserted_any = True
            if not inserted_any:
                logger.info("Dedupe (carrera): %s ya existía (skip)", template_code)
                return []
            await self.db.commit()
            logs = list(
                (
                    await self.db.execute(
                        select(NotificationLog).where(
                            NotificationLog.dedupe_key.in_(created_keys)
                        )
                    )
                )
                .scalars()
                .all()
            )

        for log in logs:
            await self.db.refresh(log)

        # AsyncSession cannot execute/commit concurrently. Provider failures are
        # recorded by _dispatch_one; SQL failures stop the sequence and reach
        # send() for rollback instead of being silently swallowed by gather.
        for log in logs:
            await self._dispatch_one(log, user, template, body)

        # Fan-out WS: publicar NEW_NOTIFICATION (solo una vez por evento)
        in_app = next(
            (l for l in logs if l.channel == NotificationChannel.IN_APP), None
        )
        await self._publish_new_notification(in_app or (logs[0] if logs else None))
        return logs

    # ------------------------------------------------------------------
    # Dispatch por canal
    # ------------------------------------------------------------------
    async def _dispatch_one(
        self,
        log: NotificationLog,
        user: User,
        template: NotificationTemplate,
        body: str,
    ) -> None:
        if log.channel == NotificationChannel.WHATSAPP:
            from app.services.whatsapp_dispatch import dispatch_record

            await dispatch_record(self, log, user, template, body)
            return
        try:
            if log.channel == NotificationChannel.PUSH:
                tokens = (
                    (
                        await self.db.execute(
                            select(UserDeviceToken)
                            .where(
                                UserDeviceToken.user_id == user.id,
                                UserDeviceToken.is_active.is_(True),
                            )
                            .execution_options(populate_existing=True)
                        )
                    )
                    .scalars()
                    .all()
                )
                ok = await self.dispatch_push(
                    [t.device_token for t in tokens],
                    log.title or "",
                    body,
                    revisions=device_revisions(tokens),
                )
            elif log.channel == NotificationChannel.SMS:
                ok = await self.dispatch_sms(getattr(user, "phone", None), body)
            elif log.channel == NotificationChannel.EMAIL:
                ok = await self.dispatch_email(
                    getattr(user, "email", None),
                    log.title or template_code_safe(template),
                    body,
                )
            else:  # IN_APP: persistido es suficiente
                ok = True

            if ok:
                log.status = OmnichannelStatus.ENVIADO
                log.sent_at = utc_now_naive()
                # Legacy models use unparameterized Column attributes.
                sent_log: Any = log
                sent_log.next_retry_at = None
                sent_log.error_message = None
                if log.channel == NotificationChannel.IN_APP:
                    log.delivered_at = log.sent_at
            else:
                self._schedule_retry(log, "Provider reportó fallo")
        except Exception:
            if log.channel == NotificationChannel.EMAIL:
                logger.warning("Notification SMTP dispatch failed")
                self._schedule_retry(log, "SMTP dispatch failed")
            else:
                logger.warning("Notification external dispatch failed")
                self._schedule_retry(log, "External dispatch failed")
        await self.db.commit()

    def _schedule_retry(self, log: NotificationLog, error: str) -> None:
        max_retries = int(settings.NOTIFICATION_MAX_RETRIES)
        log.error_message = (error or "")[:2000]
        if log.retry_count >= max_retries:
            log.status = OmnichannelStatus.FALLIDO
            log.next_retry_at = None
        else:
            log.retry_count += 1
            log.next_retry_at = compute_next_retry_at(log.retry_count)
            # vuelve a cola PENDIENTE para el job periódico
            log.status = OmnichannelStatus.PENDIENTE

    # ------------------------------------------------------------------
    # Providers (todos opcionales vía feature flag / credenciales)
    # ------------------------------------------------------------------
    async def dispatch_push(
        self,
        device_tokens: List[str],
        title: str,
        body: str,
        data: Optional[Dict[str, Any]] = None,
        *,
        revisions: Optional[Dict[str, DeviceRevision]] = None,
    ) -> bool:
        if revisions is None and self.db is not None and device_tokens:
            rows = await self.db.scalars(
                select(UserDeviceToken)
                .where(
                    UserDeviceToken.device_token.in_(device_tokens),
                    UserDeviceToken.is_active.is_(True),
                )
                .execution_options(populate_existing=True)
            )
            revisions = device_revisions(rows.all())
        try:
            result = await send_push(device_tokens, title, body, data or {})
        except Exception:
            logger.warning("Notification PUSH dispatch failed")
            return False
        # SQL stays on the owning event loop; SDK threads never receive sessions.
        await self._apply_push_feedback(
            revisions or {}, result.accepted_tokens, result.invalid_tokens
        )
        return result.accepted

    async def _apply_push_feedback(
        self,
        revisions: Dict[str, DeviceRevision],
        accepted: tuple[str, ...],
        invalid: tuple[str, ...],
    ) -> None:
        requested = (set(accepted) | set(invalid)) & revisions.keys()
        if not requested:
            return
        rows = await self.db.scalars(
            select(UserDeviceToken)
            .where(UserDeviceToken.device_token.in_(requested))
            .order_by(UserDeviceToken.id)
            .with_for_update(of=UserDeviceToken)
            .execution_options(populate_existing=True)
        )
        failed = []
        for row in rows:
            token = str(row.device_token)
            if (
                not bool(row.is_active)
                or device_revisions([row]).get(token) != revisions[token]
            ):
                continue
            if token in invalid:
                failed.append(token)
            elif token in accepted:
                setattr(row, "failure_count", 0)
        if failed:
            # Rows remain locked while the existing counter helper flushes.
            await self._mark_token_failures(failed)
        else:
            await self.db.flush()

    async def dispatch_whatsapp(self, phone, body, code, language):
        from app.services.meta_whatsapp import send_whatsapp, WhatsAppResult

        try:
            return await send_whatsapp(phone, body, code, language)
        except Exception:
            logger.warning("Notification WhatsApp dispatch failed")
            return WhatsAppResult("uncertain")

    async def dispatch_sms(self, phone: Optional[str], message: str) -> bool:
        try:
            return await send_sms(phone, message)
        except Exception:
            logger.warning("Notification SMS dispatch failed")
            return False

    async def dispatch_email(self, to: Optional[str], subject: str, html: str) -> bool:
        # Disabled/unconfigured/missing recipient is not a delivered EMAIL.
        if not to or not settings.NOTIFICATIONS_ENABLED:
            return False
        try:
            # Existing notification templates are plain text. Escape only the
            # HTML MIME alternative, including already rendered profile values.
            return await send_smtp_email(
                to,
                subject,
                '<pre style="white-space: pre-wrap">'
                + escape(html, quote=True)
                + "</pre>",
                html,
                from_address=settings.notification_email_from_computed,
            )
        except Exception:
            logger.warning("Notification SMTP dispatch failed")
            return False

    async def _mark_token_failures(self, tokens: List[str]) -> None:
        """Record failures under row locks; the dispatch owner commits them."""
        if not tokens:
            return
        rows = (
            (
                await self.db.execute(
                    select(UserDeviceToken)
                    .where(UserDeviceToken.device_token.in_(tokens))
                    .order_by(UserDeviceToken.id)
                    .with_for_update(of=UserDeviceToken)
                    .execution_options(populate_existing=True)
                )
            )
            .scalars()
            .all()
        )
        for t in rows:
            t.failure_count = (t.failure_count or 0) + 1
            if t.failure_count >= 3:
                t.is_active = False
                logger.info(
                    "Token PUSH auto-desactivado tras %d fallos registrados",
                    t.failure_count,
                )
        # The dispatch/retry owner commits token changes with the log result.
        await self.db.flush()

    # ------------------------------------------------------------------
    # Pub/Sub fan-out WS
    # ------------------------------------------------------------------
    async def _publish_new_notification(self, log: Optional[NotificationLog]) -> None:
        if log is None:
            return
        r = await self._get_redis()
        if r is None:
            return
        try:
            channel = f"{settings.REDIS_NOTIF_CHANNEL_PREFIX}:{log.user_id}"
            payload = {
                "type": "NEW_NOTIFICATION",
                "id": str(log.id),
                "title": log.title,
                "template_code": log.template_code,
                "created_at": utc_isoformat(log.created_at),
            }
            await r.publish(channel, json.dumps(payload, default=str))
        except Exception as exc:
            logger.warning("Pub/Sub notificación falló (no crítico): %s", exc)

    # ------------------------------------------------------------------
    # Jobs periódicos
    # ------------------------------------------------------------------
    async def process_retry_queue(self, batch_size: int = 50) -> int:
        """Claim/finish each due row before continuing; use a dedicated session.

        PostgreSQL SKIP LOCKED excludes other cooperating workers while the
        transaction lives. SQLite tests exercise only sequential behavior.
        """
        if type(batch_size) is not int or not 1 <= batch_size <= 100:
            raise ValueError("batch_size must be an integer between 1 and 100")
        now = utc_now_naive()
        processed_ids: List[uuid.UUID] = []
        try:
            for _ in range(batch_size):
                result = await self.db.execute(
                    select(NotificationLog)
                    .where(
                        NotificationLog.status == OmnichannelStatus.PENDIENTE,
                        NotificationLog.next_retry_at.is_not(None),
                        NotificationLog.next_retry_at <= now,
                        NotificationLog.id.not_in(processed_ids),
                    )
                    .order_by(NotificationLog.next_retry_at, NotificationLog.id)
                    .limit(1)
                    .with_for_update(skip_locked=True, of=NotificationLog)
                    .execution_options(populate_existing=True)
                )
                log = result.scalar_one_or_none()
                if log is None:
                    # Finish the empty scan transaction without expiring records.
                    await self.db.commit()
                    break
                log_id = uuid.UUID(str(log.id))
                await self._retry_queued_log(log, now)
                await self.db.commit()
                processed_ids.append(log_id)
            return len(processed_ids)
        except BaseException:
            # Cancellation and SQL/provider exceptions must release this row.
            # Previously confirmed rows remain committed.
            try:
                await self.db.rollback()
            except Exception:
                logger.error("Notification retry rollback failed")
            raise

    async def _retry_queued_log(self, log: NotificationLog, now: datetime) -> None:
        """Dispatch one locked row; managed outboxes commit a claim before I/O."""
        user = (
            await self.db.execute(
                select(User)
                .where(User.id == log.user_id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if user is None:
            log.status = OmnichannelStatus.FALLIDO
            log.error_message = "Usuario inexistente en reintento"
            # This legacy nullable Column lacks an optional instance annotation.
            setattr(log, "next_retry_at", None)
            return
        if not user.is_active:
            self._stop_queued_log(log, "Cuenta inactiva en reintento")
            return
        from app.services.terminal_notifications import (
            MANAGED_EVENTS,
            recipient_still_valid,
            dispatch_once,
        )

        terminal = (
            log.template_code in MANAGED_EVENTS
            and log.channel != NotificationChannel.IN_APP
        )
        if terminal:
            from app.models.audit_log import AuditLog
            from app.services.technical_notification_resolution import (
                RESOURCE as RESOLUTION_RESOURCE,
            )

            closed = await self.db.scalar(
                select(AuditLog.id)
                .where(
                    AuditLog.resource_type == RESOLUTION_RESOURCE,
                    AuditLog.resource_id == str(log.id),
                    AuditLog.success.is_(True),
                )
                .limit(1)
            )
            if closed is not None:
                log.status = OmnichannelStatus.FALLIDO
                setattr(log, "next_retry_at", None)
                return
        if terminal and not await recipient_still_valid(self.db, log, user):
            self._stop_queued_log(
                log, "El evento o destinatario requiere revisión; no se envió"
            )
            return
        if log.template_code:
            # Read scalar policy values from SQL, bypassing template/ORM caches.
            # A NULL template_code remains supported for legacy persisted logs.
            active = await self.db.scalar(
                select(NotificationTemplate.is_active).where(
                    NotificationTemplate.code == log.template_code
                )
            )
            if active is not True:
                self._stop_queued_log(log, "Plantilla no disponible en reintento")
                return
            if terminal:
                channel = await self.db.scalar(
                    select(NotificationTemplate.channel).where(
                        NotificationTemplate.code == log.template_code
                    )
                )
                if (
                    channel != log.channel
                    and log.channel != NotificationChannel.WHATSAPP
                ):
                    self._stop_queued_log(
                        log, "El canal de la plantilla cambió; no se envió"
                    )
                    return
            if log.channel != NotificationChannel.IN_APP:
                enabled = await self.db.scalar(
                    select(NotificationPreference.enabled).where(
                        NotificationPreference.user_id == log.user_id,
                        NotificationPreference.event_code == log.template_code,
                        NotificationPreference.channel == log.channel,
                    )
                )
                if enabled is False or (
                    log.channel == NotificationChannel.WHATSAPP and enabled is not True
                ):
                    self._stop_queued_log(log, "Canal deshabilitado por preferencia")
                    return
        if (
            log.channel != NotificationChannel.IN_APP
            and not settings.NOTIFICATIONS_ENABLED
        ):
            # An operational pause is reversible and consumes no provider attempt.
            # Defer the scan so the same row is not reclaimed in a busy loop.
            setattr(log, "error_message", "Reintento pausado por configuración")
            setattr(
                log, "next_retry_at", compute_next_retry_at(cast(int, log.retry_count))
            )
            return
        if terminal:
            await dispatch_once(self, log, user)
            return
        if log.channel == NotificationChannel.WHATSAPP:
            from app.services.whatsapp_dispatch import dispatch_record

            template = await self.db.scalar(
                select(NotificationTemplate)
                .where(
                    NotificationTemplate.code == log.template_code,
                    NotificationTemplate.is_active.is_(True),
                )
                .execution_options(populate_existing=True)
            )
            if template is None:
                self._stop_queued_log(
                    log, "Plantilla WhatsApp no disponible; no se envió"
                )
                return
            await dispatch_record(self, log, user, template, log.body or "")
            return
        ok = False
        if log.channel == NotificationChannel.PUSH:
            tokens = (
                (
                    await self.db.execute(
                        select(UserDeviceToken)
                        .where(
                            UserDeviceToken.user_id == user.id,
                            UserDeviceToken.is_active.is_(True),
                        )
                        .execution_options(populate_existing=True)
                    )
                )
                .scalars()
                .all()
            )
            ok = await self.dispatch_push(
                [t.device_token for t in tokens],
                log.title or "",
                log.body or "",
                revisions=device_revisions(tokens),
            )
        elif log.channel == NotificationChannel.SMS:
            ok = await self.dispatch_sms(user.phone, log.body or "")
        elif log.channel == NotificationChannel.EMAIL:
            ok = await self.dispatch_email(user.email, log.title or "", log.body or "")
        else:
            ok = True

        if not ok:
            self._schedule_retry(
                log,
                (
                    "SMTP unavailable or failed"
                    if log.channel == NotificationChannel.EMAIL
                    else "External provider unavailable or failed"
                ),
            )
            return
        if ok:
            log.status = OmnichannelStatus.ENVIADO
            log.sent_at = now
            log.next_retry_at = None
            log.error_message = None
            if log.channel == NotificationChannel.IN_APP:
                setattr(log, "delivered_at", now)

    @staticmethod
    def _stop_queued_log(log: NotificationLog, reason: str) -> None:
        """Persist a policy rejection without claiming provider delivery."""
        # Legacy Column descriptors lack instance assignment annotations.
        setattr(log, "status", OmnichannelStatus.FALLIDO)
        setattr(log, "error_message", reason)
        setattr(log, "next_retry_at", None)

    async def purge_old_logs(self) -> int:
        """Retención NOTIFICATION_RETENTION_DAYS (default 30)."""
        from sqlalchemy import delete

        from sqlalchemy import and_, or_
        from app.services.terminal_notifications import MANAGED_EVENTS, EXTERNAL

        cutoff = utc_now_naive() - timedelta(
            days=int(settings.NOTIFICATION_RETENTION_DAYS)
        )
        result = await self.db.execute(
            delete(NotificationLog).where(
                NotificationLog.created_at < cutoff,
                NotificationLog.status != OmnichannelStatus.PENDIENTE,
                NotificationLog.next_retry_at.is_(None),
                # Technical holds have no automatic resolution or resend. Keep
                # their evidence even when old; NULL legacy codes remain eligible.
                or_(
                    NotificationLog.template_code.is_(None),
                    ~and_(
                        NotificationLog.template_code.in_(MANAGED_EVENTS),
                        NotificationLog.channel.in_(EXTERNAL),
                        NotificationLog.status == OmnichannelStatus.FALLIDO,
                    ),
                ),
            )
        )
        await self.db.commit()
        n = result.rowcount or 0
        if n:
            logger.info(
                "purge_old_logs: %d logs >%d días eliminados",
                n,
                settings.NOTIFICATION_RETENTION_DAYS,
            )
        return n


def template_code_safe(template: Optional[NotificationTemplate]) -> str:
    return getattr(template, "code", "notificacion") if template else "notificacion"


# Singleton ligero por-request (se instancia con la session de request)
def get_omnichannel_service(db: AsyncSession) -> OmnichannelNotificationService:
    return OmnichannelNotificationService(db)
