from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, true, or_, cast, String
from sqlalchemy.orm import joinedload, aliased, load_only, raiseload
from sqlalchemy.sql.elements import ColumnElement
from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import uuid
import random
import string
import logging
import math

from app.core.serialization import optional_enum_value
from app.core.json_types import json_value
from app.core.database import get_db
from app.core.business_calendar import day_bounds, local_day
from app.core.reporting_period import calendar_window, aware_utc
from app.core.config import settings
from app.core.delivery_rules import validate_delivery_otp
from app.services.route_geometry import coordinate
from app.services.order_assignment import (
    assign_order_manually,
    lock_assignment_delivery,
    assignment_candidate,
    apply_order_assignment,
)
from app.core.operation_permissions import (
    ensure_operation_role,
    ensure_rider_resource_access,
)
from app.models.order import Order, OrderStatus, OrderPriority
from app.schemas.order_creation import OrderCreationReceipt
from app.services import order_pricing, order_creation
from app.services.order_pricing import MoneyInput
from app.models.rider import Rider, RiderStatus, utc_now_naive
from app.models.user import User, UserRole
from app.models.delivery import Delivery, DeliveryStatus, LockedBonusType
from app.models.financial import Financial, TransactionType, PaymentStatus
from app.models.platform_setting import PlatformSetting
from app.services.financial_service import FinancialService
from app.services.delivery_ledger import (
    ensure_new_bonus_snapshot,
    calculated_bonus,
    validate_bonus_receipt,
    ensure_bonus_outcome,
)
from app.services.order_cancellation import (
    cancel_order as cancel_order_coordinated,
    LEGACY_REASON,
)
from app.api.v1.auth import get_current_user, require_role
from app.models.notification import NotificationType
from app.services.audit_service import AuditService, get_audit_service
from app.services.redis_audit_service import get_redis_audit_logger
from app.models.audit_log import ActionType, AuditLog

router = APIRouter(prefix="/orders")
logger = logging.getLogger(__name__)


class CancelOrderBody(BaseModel):
    reason: Optional[str] = "Solicitada por el administrador"


class OrderStatusProof(BaseModel):
    otp_code: Optional[str] = Field(default=None, max_length=128)


# ── Schemas ───────────────────────────────────────────────────────────────────
class OrderCreate(BaseModel):
    currency: Literal["USD"] = "USD"
    customer_name: str
    customer_phone: str
    customer_email: Optional[str] = None
    pickup_address: str
    # Coordenadas listas para el futuro (opcionales)
    pickup_lat: Optional[float] = None
    pickup_lng: Optional[float] = None
    pickup_contact: Optional[str] = None
    pickup_phone: Optional[str] = None
    delivery_address: str
    delivery_lat: Optional[float] = None
    delivery_lng: Optional[float] = None
    delivery_contact: str
    delivery_phone: Optional[str] = None
    delivery_reference: Optional[str] = None
    delivery_instructions: Optional[str] = None
    description: Optional[str] = None
    items: Optional[List[dict]] = None
    subtotal: Optional[MoneyInput] = None
    delivery_fee: Optional[MoneyInput] = None
    total: Optional[MoneyInput] = None
    payment_method: Optional[str] = None
    declared_value: MoneyInput = Decimal("0.00")
    priority: OrderPriority = OrderPriority.NORMAL
    sla_minutes: int = 60
    rider_id: Optional[str] = None


class OrderUpdate(BaseModel):
    currency: Literal["USD"] = "USD"
    expected_pricing_revision: Optional[int] = Field(
        default=None, ge=1, le=2147483647, strict=True
    )
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    pickup_address: Optional[str] = None
    pickup_lat: Optional[float] = None
    pickup_lng: Optional[float] = None
    pickup_contact: Optional[str] = None
    pickup_phone: Optional[str] = None
    delivery_address: Optional[str] = None
    delivery_lat: Optional[float] = None
    delivery_lng: Optional[float] = None
    delivery_contact: Optional[str] = None
    delivery_phone: Optional[str] = None
    delivery_reference: Optional[str] = None
    delivery_instructions: Optional[str] = None
    description: Optional[str] = None
    items: Optional[List[dict]] = None
    subtotal: Optional[MoneyInput] = None
    delivery_fee: Optional[MoneyInput] = None
    total: Optional[MoneyInput] = None
    payment_method: Optional[str] = None
    priority: Optional[OrderPriority] = None
    sla_minutes: Optional[int] = None


class AssignRider(BaseModel):
    rider_id: str


def _parse_uuid(value: str, field_name: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field_name} inválido")


def _haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcula la distancia en km entre dos puntos geográficos."""
    R = 6371.0  # Radio de la Tierra en km
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c


def _serialize_order_rider(rider: Optional[Rider]) -> Optional[dict]:
    """Serializa el repartidor asignado sin disparar lazy-loads async."""
    if not rider:
        return None

    user = rider.__dict__.get("user")
    first_name = user.first_name if user else ""
    last_name = user.last_name if user else ""
    full_name = f"{first_name} {last_name}".strip() or "Repartidor asignado"

    return {
        "id": str(rider.id),
        "first_name": first_name,
        "last_name": last_name,
        "full_name": full_name,
        "email": user.email if user else None,
        "phone": user.phone if user else None,
        "vehicle_type": optional_enum_value(rider.vehicle_type),
        "vehicle_plate": rider.vehicle_plate,
        "status": optional_enum_value(rider.status),
        "is_online": bool(rider.is_online),
        "last_location_at": (
            rider.last_location_at.isoformat() if rider.last_location_at else None
        ),
    }


def _order_to_dict(o: Order, rider: Optional[Rider] = None) -> dict:
    status_value = optional_enum_value(o.status)
    priority_value = optional_enum_value(o.priority)
    sla_breached = bool(
        o.sla_deadline and o.delivered_at and o.delivered_at > o.sla_deadline
    )
    assigned_rider = rider if rider is not None else o.__dict__.get("assigned_rider")

    # Serializar delivery si existe (relación cargada via joinedload)
    delivery_obj = o.__dict__.get("delivery")
    delivery_data = None
    if delivery_obj:
        # =============================================================================
        # FASE 3: Usar valores CONGELADOS del snapshot financiero en lugar de calcular en vivo
        # =============================================================================
        locked_bonus_amount = None
        locked_bonus_type = None
        bonus_snapshot_date = None
        bonus_config_warning = None

        # Leer valores congelados si existen (entregas finalizadas después de la migración)
        if (
            hasattr(delivery_obj, "locked_bonus_amount")
            and delivery_obj.locked_bonus_amount is not None
        ):
            locked_bonus_amount = float(delivery_obj.locked_bonus_amount)
        if (
            hasattr(delivery_obj, "locked_bonus_type")
            and delivery_obj.locked_bonus_type is not None
        ):
            locked_bonus_type = (
                delivery_obj.locked_bonus_type.value
                if hasattr(delivery_obj.locked_bonus_type, "value")
                else str(delivery_obj.locked_bonus_type)
            )
        if (
            hasattr(delivery_obj, "bonus_snapshot_date")
            and delivery_obj.bonus_snapshot_date is not None
        ):
            bonus_snapshot_date = delivery_obj.bonus_snapshot_date.isoformat()
        if hasattr(delivery_obj, "bonus_config_warning_snapshot"):
            bonus_config_warning = delivery_obj.bonus_config_warning_snapshot

        delivery_data = {
            "id": str(delivery_obj.id),
            "order_id": str(delivery_obj.order_id),
            "rider_id": str(delivery_obj.rider_id) if delivery_obj.rider_id else None,
            "status": (
                delivery_obj.status.value
                if hasattr(delivery_obj.status, "value")
                else str(delivery_obj.status)
            ),
            "started_at": (
                delivery_obj.started_at.isoformat() if delivery_obj.started_at else None
            ),
            "arrived_pickup_at": (
                delivery_obj.arrived_pickup_at.isoformat()
                if delivery_obj.arrived_pickup_at
                else None
            ),
            "left_pickup_at": (
                delivery_obj.left_pickup_at.isoformat()
                if delivery_obj.left_pickup_at
                else None
            ),
            "arrived_delivery_at": (
                delivery_obj.arrived_delivery_at.isoformat()
                if delivery_obj.arrived_delivery_at
                else None
            ),
            "completed_at": (
                delivery_obj.completed_at.isoformat()
                if delivery_obj.completed_at
                else None
            ),
            "sla_expected_minutes": delivery_obj.sla_expected_minutes,
            "sla_actual_minutes": delivery_obj.sla_actual_minutes,
            "sla_compliant": delivery_obj.sla_compliant,
            # Campos de fallo para el frontend (desde Delivery)
            "failure_cause": (
                delivery_obj.failure_cause.value
                if delivery_obj.failure_cause
                and hasattr(delivery_obj.failure_cause, "value")
                else (
                    delivery_obj.failure_cause if delivery_obj.failure_cause else None
                )
            ),
            "issue_type": delivery_obj.issue_type,
            "issue_description": delivery_obj.issue_description,
            "has_issues": delivery_obj.has_issues,
            # =============================================================================
            # FASE 3: Snapshot Financiero Inmutable - Valores CONGELADOS
            # =============================================================================
            "locked_bonus_amount": locked_bonus_amount,
            "locked_bonus_type": locked_bonus_type,
            "bonus_snapshot_date": bonus_snapshot_date,
            "bonus_config_warning_snapshot": bonus_config_warning,
        }

    # Manejo seguro de atributos que quizás aún no existen en la BD
    return {
        "id": str(o.id),
        "external_id": o.external_id,
        "currency": o.currency_code,
        "pricing": order_pricing.view(o),
        "collection_revision": getattr(o, "collection_revision", None),
        "collection_locked": getattr(o, "collection_locked", None),
        "status": status_value,
        "cancellation_reason": o.cancellation_reason,
        "cancelled_by": o.cancelled_by,
        "priority": priority_value,
        "customer_name": o.customer_name,
        "customer_phone": o.customer_phone,
        "customer_email": getattr(o, "customer_email", None),
        "pickup_address": o.pickup_address,
        "pickup_name": getattr(o, "pickup_name", None),
        "pickup_phone": getattr(o, "pickup_phone", None),
        # Coordenadas
        "pickup_lat": getattr(
            o, "pickup_latitude", None
        ),  # OJO: Verifica si es pickup_latitude o pickup_lat en tu BD
        "pickup_lng": getattr(o, "pickup_longitude", None),
        "delivery_address": o.delivery_address,
        "delivery_reference": getattr(o, "delivery_reference", None),
        "delivery_instructions": getattr(o, "delivery_instructions", None),
        "delivery_lat": getattr(o, "delivery_latitude", None),
        "delivery_lng": getattr(o, "delivery_longitude", None),
        "items": o.items or [],
        "subtotal": getattr(o, "subtotal", 0.0),
        "delivery_fee": getattr(o, "delivery_fee", 0.0),
        "total": getattr(o, "total", 0.0),
        "sla_deadline": o.sla_deadline.isoformat() if o.sla_deadline else None,
        "sla_breached": sla_breached,
        "rider_id": str(o.assigned_rider_id) if o.assigned_rider_id else None,
        "assigned_rider_id": str(o.assigned_rider_id) if o.assigned_rider_id else None,
        "assigned_rider": _serialize_order_rider(assigned_rider),
        "delivery": delivery_data,  # NUEVO: Incluir datos de delivery en la respuesta
        "source": getattr(o, "source", "MANUAL"),
        "created_at": o.created_at.isoformat() if o.created_at else None,
        "accepted_at": o.accepted_at.isoformat() if o.accepted_at else None,
        "picked_up_at": o.picked_up_at.isoformat() if o.picked_up_at else None,
        "delivered_at": o.delivered_at.isoformat() if o.delivered_at else None,
        "estimated_delivery_time": (
            o.estimated_delivery_time.isoformat() if o.estimated_delivery_time else None
        ),
        "ordered_at": o.ordered_at.isoformat() if o.ordered_at else None,
        # Campos de fallo para el frontend (desde Order)
        "failure_reason": o.failure_reason,
        "failure_notes": o.failure_notes,
    }


async def _get_bonus_config_info(db: AsyncSession) -> dict:
    """
    Obtiene información sobre la configuración de bonos desde PlatformSetting.
    Retorna un diccionario con los valores y un indicador de validez.

    Returns:
        dict: {
            "success_bonus": float | None,
            "failed_attempt_bonus": float | None,
            "is_config_valid": bool,
            "config_warning": str | None
        }
    """
    result = await db.execute(
        select(PlatformSetting.key, PlatformSetting.value).where(
            PlatformSetting.key.in_(
                ["rider_delivery_bonus", "rider_failed_attempt_bonus"]
            )
        )
    )
    settings_rows = result.fetchall()

    settings_map = {row.key: row.value for row in settings_rows}

    success_bonus_raw = settings_map.get("rider_delivery_bonus")
    failed_bonus_raw = settings_map.get("rider_failed_attempt_bonus")

    # Convertir a float si es posible, sino None
    success_bonus = None
    failed_attempt_bonus = None

    if success_bonus_raw is not None:
        try:
            success_bonus = float(success_bonus_raw)
        except (ValueError, TypeError):
            success_bonus = None

    if failed_bonus_raw is not None:
        try:
            failed_attempt_bonus = float(failed_bonus_raw)
        except (ValueError, TypeError):
            failed_attempt_bonus = None

    # Determinar si la configuración es válida
    is_config_valid = (success_bonus is not None) and (failed_attempt_bonus is not None)

    config_warning = None
    if not is_config_valid:
        missing = []
        if success_bonus is None:
            missing.append("success_bonus (rider_delivery_bonus)")
        if failed_attempt_bonus is None:
            missing.append("failed_attempt_bonus (rider_failed_attempt_bonus)")
        config_warning = f"Falta configuración de bonos en PlatformSetting: {', '.join(missing)}. Contacte al administrador."

    return {
        "success_bonus": success_bonus,
        "failed_attempt_bonus": failed_attempt_bonus,
        "is_config_valid": is_config_valid,
        "config_warning": config_warning,
    }


def _generate_order_number() -> str:
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"LR-{suffix}"


def _calculate_order_amounts(
    items: object,
    subtotal: Optional[float],
    delivery_fee: Optional[float],
    total: Optional[float],
    declared_value: float = 0.0,
) -> tuple[float, float, float]:
    if items is None:
        items = []
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise HTTPException(
            status_code=422, detail="Los artículos deben ser una lista de objetos"
        )

    def amount(value: object) -> float:
        if value is None:
            return 0.0
        if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
            raise HTTPException(status_code=422, detail="Importe de artículo inválido")
        try:
            number = float(value)
        except (ValueError, TypeError, OverflowError) as exc:
            raise HTTPException(
                status_code=422, detail="Importe de artículo inválido"
            ) from exc
        if not math.isfinite(number) or number < 0:
            raise HTTPException(
                status_code=422, detail="Los importes deben ser finitos y no negativos"
            )
        return number

    item_amounts = []
    for item in items:
        quantity = amount(item.get("quantity"))
        unit_price = amount(item.get("unit_price"))
        explicit = item.get("subtotal")
        item_amounts.append(
            amount(explicit) if explicit else amount(quantity * unit_price)
        )
    calculated_subtotal = (
        amount(subtotal) if subtotal is not None else amount(sum(item_amounts))
    )
    normalized_delivery_fee = amount(delivery_fee)
    normalized_total = amount(total) if total is not None else amount(declared_value)
    if not normalized_total:
        normalized_total = amount(calculated_subtotal + normalized_delivery_fee)

    return (
        float(calculated_subtotal or 0),
        normalized_delivery_fee,
        float(normalized_total or 0),
    )


async def _get_rider_for_user(db: AsyncSession, user_id) -> Optional[Rider]:
    # All callers use only the identity to scope read queries; no fleet is needed.
    rider_result = await db.execute(
        select(Rider)
        .options(load_only(Rider.id), raiseload("*"))
        .where(Rider.user_id == user_id)
    )
    return rider_result.scalar_one_or_none()


def _order_read_options(entity=Order):
    """Both list readers serialize rider identity/contact, never its fleet graph."""
    assigned = joinedload(entity.assigned_rider)
    return (
        assigned.load_only(
            Rider.id,
            Rider.user_id,
            Rider.vehicle_type,
            Rider.vehicle_plate,
            Rider.status,
            Rider.is_online,
            Rider.last_location_at,
        )
        .joinedload(Rider.user)
        .load_only(User.id, User.first_name, User.last_name, User.email, User.phone),
        assigned.raiseload(Rider.assigned_vehicle),
        joinedload(entity.delivery),
    )


async def _ensure_rider_order_access(
    db: AsyncSession, current_user: User, order: Order, *, write: bool = False
) -> None:
    await ensure_rider_resource_access(
        db, current_user, order.assigned_rider_id, write=write
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────
@router.get("")
async def list_orders(
    status: Optional[str] = Query(None),
    rider_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0, le=2147483647),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_operation_role(current_user)
    q = select(Order).options(*_order_read_options())

    if current_user.role == UserRole.REPARTIDOR:
        rider = await _get_rider_for_user(db, current_user.id)
        if not rider:
            raise HTTPException(
                status_code=404, detail="Perfil de repartidor no encontrado"
            )
        q = q.where(Order.assigned_rider_id == rider.id)

    if status:
        try:
            q = q.where(Order.status == OrderStatus(status))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Estado inválido: {status}")
    if rider_id:
        rider_uuid = _parse_uuid(rider_id, "rider_id")
        if current_user.role == UserRole.REPARTIDOR:
            rider = await _get_rider_for_user(db, current_user.id)
            if not rider or rider.id != rider_uuid:
                raise HTTPException(
                    status_code=403,
                    detail="No tienes permiso para filtrar por ese rider_id",
                )
        q = q.where(Order.assigned_rider_id == rider_uuid)

    q = (
        q.order_by(Order.created_at.desc().nulls_last(), Order.id.desc())
        .limit(limit)
        .offset(offset)
    )
    orders_result = await db.execute(q)
    orders: List[Order] = list(orders_result.scalars().all())
    return [_order_to_dict(o) for o in orders]


ORDER_EXPORT_LIMIT = 1000


async def _read_order_catalog(
    db: AsyncSession,
    *,
    status: Optional[OrderStatus],
    rider_id: Optional[uuid.UUID],
    unassigned: Optional[bool],
    search: Optional[str],
    limit: int,
    offset: int,
    complete: bool = False,
):
    if unassigned is True and rider_id is not None:
        raise HTTPException(
            status_code=400, detail="Filtros de asignación incompatibles"
        )
    conditions: list[ColumnElement[bool]] = []
    if status is not None:
        conditions.append(Order.status == status)
    if rider_id is not None:
        conditions.append(Order.assigned_rider_id == rider_id)
    if unassigned is not None:
        conditions.append(
            Order.assigned_rider_id.is_(None)
            if unassigned
            else Order.assigned_rider_id.isnot(None)
        )
    term = (search or "").strip()
    if term:
        # Parameterized literal substring, never SQL wildcard syntax from input.
        pattern = (
            "%" + term.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        )
        conditions.append(
            or_(
                cast(Order.id, String).ilike(pattern, escape="!"),
                Order.external_id.ilike(pattern, escape="!"),
                Order.customer_name.ilike(pattern, escape="!"),
                Order.delivery_address.ilike(pattern, escape="!"),
                Order.assigned_rider.has(
                    Rider.user.has(
                        func.concat_ws(" ", User.first_name, User.last_name).ilike(
                            pattern, escape="!"
                        )
                    )
                ),
            )
        )
    count = (
        select(func.count().label("total"))
        .select_from(Order)
        .where(*conditions)
        .cte("order_catalog_count")
    )
    page_statement = select(Order).where(*conditions)
    if complete:
        # Overflow returns only the count; do not hydrate a misleading partial export.
        page_statement = page_statement.join(count, true()).where(
            count.c.total <= limit
        )
    page = (
        page_statement.order_by(Order.created_at.desc().nulls_last(), Order.id.desc())
        .offset(offset)
        .limit(limit)
        .cte("order_catalog_rows")
    )
    row = aliased(Order, page)
    statement = (
        select(count.c.total, row)
        .select_from(count)
        .outerjoin(row, true())
        .options(*_order_read_options(row))
        .order_by(row.created_at.desc().nulls_last(), row.id.desc())
    )
    result = await db.execute(statement)
    rows = result.all()
    total = int(rows[0][0])
    if complete and total > limit:
        raise HTTPException(
            status_code=409,
            detail="La consulta supera 1000 órdenes. Acota los filtros antes de exportar.",
        )
    response = {
        "items": [_order_to_dict(order) for _, order in rows if order is not None],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
    if complete:
        response["scope"] = "complete_filtered_query"
    return response


@router.get("/my/overview")
async def my_order_overview(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.REPARTIDOR)),
):
    """Complete owner-scoped counts and oldest active order in one statement snapshot."""
    if request.query_params:
        raise HTTPException(status_code=422, detail="Filtros de consulta no soportados")
    rider = await _get_rider_for_user(db, current_user.id)
    if not rider:
        raise HTTPException(
            status_code=404, detail="Perfil de repartidor no encontrado"
        )
    clock = datetime.now(timezone.utc)
    window = calendar_window(1, clock)
    active = (
        Order.assigned_rider_id == rider.id,
        Order.status.in_(
            (
                OrderStatus.ASIGNADO,
                OrderStatus.EN_RECOLECCION,
                OrderStatus.RECOLECTADO,
                OrderStatus.EN_RUTA,
            )
        ),
    )
    totals = select(
        select(func.count())
        .select_from(Order)
        .where(*active)
        .scalar_subquery()
        .label("active_count"),
        select(func.count())
        .select_from(Order)
        .where(
            Order.assigned_rider_id == rider.id,
            Order.status == OrderStatus.ENTREGADO,
            Order.delivered_at >= window.start,
            Order.delivered_at < window.end,
        )
        .scalar_subquery()
        .label("delivered_today_count"),
    ).cte("rider_order_totals")
    oldest = (
        select(Order)
        .where(*active)
        .order_by(Order.created_at.asc().nulls_last(), Order.id.asc())
        .limit(1)
        .cte("rider_oldest_active_order")
    )
    order = aliased(Order, oldest)
    result = await db.execute(
        select(totals.c.active_count, totals.c.delivered_today_count, order)
        .select_from(totals)
        .outerjoin(order, true())
        .options(*_order_read_options(order))
    )
    active_count, delivered_today_count, next_order = result.one()
    return {
        "schema": 1,
        "scope": "own_operational_orders",
        "owner_rider_id": str(rider.id),
        "active_count": int(active_count),
        "delivered_today_count": int(delivered_today_count),
        "next_order": _order_to_dict(next_order) if next_order is not None else None,
        "timezone": window.zone,
        "period_start": aware_utc(window.start),
        "period_end": aware_utc(window.end),
        "generated_at": clock,
    }


@router.get("/my/page")
async def my_order_catalog_page(
    request: Request,
    status: Optional[OrderStatus] = Query(None),
    search: Optional[str] = Query(None, max_length=200),
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0, le=2147483647),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.REPARTIDOR)),
):
    """Owner is derived from the authenticated profile, for both count and rows."""
    if set(request.query_params) - {"status", "search", "limit", "offset"}:
        raise HTTPException(status_code=422, detail="Filtros de consulta no soportados")
    rider = await _get_rider_for_user(db, current_user.id)
    if not rider:
        raise HTTPException(
            status_code=404, detail="Perfil de repartidor no encontrado"
        )
    page = await _read_order_catalog(
        db,
        status=status,
        rider_id=rider.id,
        unassigned=None,
        search=search,
        limit=limit,
        offset=offset,
    )
    return {**page, "owner_rider_id": str(rider.id)}


@router.get("/page")
async def order_catalog_page(
    request: Request,
    status: Optional[OrderStatus] = Query(None),
    rider_id: Optional[uuid.UUID] = Query(None),
    unassigned: Optional[bool] = Query(None),
    search: Optional[str] = Query(None, max_length=200),
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0, le=2147483647),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR)
    ),
):
    """Bounded order rows and count from one statement; no cross-page snapshot."""
    if set(request.query_params) - {
        "status",
        "rider_id",
        "unassigned",
        "search",
        "limit",
        "offset",
    }:
        raise HTTPException(status_code=422, detail="Filtros de consulta no soportados")
    return await _read_order_catalog(
        db,
        status=status,
        rider_id=rider_id,
        unassigned=unassigned,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get("/export-snapshot")
async def order_catalog_export(
    request: Request,
    status: Optional[OrderStatus] = Query(None),
    rider_id: Optional[uuid.UUID] = Query(None),
    unassigned: Optional[bool] = Query(None),
    search: Optional[str] = Query(None, max_length=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR)
    ),
):
    """Complete filtered order read, at most 1000 rows in one SQL snapshot; no writes."""
    if set(request.query_params) - {"status", "rider_id", "unassigned", "search"}:
        raise HTTPException(
            status_code=422,
            detail="La exportación completa no admite paginación ni filtros desconocidos",
        )
    return await _read_order_catalog(
        db,
        status=status,
        rider_id=rider_id,
        unassigned=unassigned,
        search=search,
        limit=ORDER_EXPORT_LIMIT,
        offset=0,
        complete=True,
    )


@router.post("", status_code=201)
async def create_order(
    body: OrderCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR)
    ),
):
    order = await _insert_order(body, db, current_user)
    await db.commit()
    return await _created_order_response(db, order.id)


@router.post(
    "/creation-requests/{request_key}",
    status_code=201,
    response_model=OrderCreationReceipt,
)
async def create_order_with_receipt(
    request_key: uuid.UUID,
    body: OrderCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR)
    ),
):
    response.headers["Cache-Control"] = "private, no-store"
    price = order_pricing.calculate(
        body.items or [],
        body.subtotal,
        body.delivery_fee,
        body.total,
        body.declared_value if "declared_value" in body.model_fields_set else None,
    )
    digest = order_creation.creation_digest(body.model_dump(mode="json"), price)
    actor_id, version = current_user.id, current_user.token_version
    try:
        result = await order_creation.create_receipted_order(
            db,
            actor_id,
            version,
            request_key,
            digest,
            lambda: _insert_order(body, db, current_user),
        )
        validated = OrderCreationReceipt.model_validate(result)
        await db.commit()
        return validated
    except BaseException as exc:
        await db.rollback()
        if isinstance(exc, HTTPException):
            exc.headers = {**(exc.headers or {}), "Cache-Control": "private, no-store"}
        raise


@router.get("/creation-requests/{request_key}", response_model=OrderCreationReceipt)
async def get_order_creation_receipt(
    request_key: uuid.UUID,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR)
    ),
):
    response.headers["Cache-Control"] = "private, no-store"
    return await order_creation.read_receipt(
        db, current_user.id, current_user.token_version, request_key
    )


async def _insert_order(
    body: OrderCreate, db: AsyncSession, current_user: User
) -> Order:
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    order_items = body.items or []
    price = order_pricing.calculate(
        order_items,
        body.subtotal,
        body.delivery_fee,
        body.total,
        body.declared_value if "declared_value" in body.model_fields_set else None,
    )
    subtotal, delivery_fee, total = (
        float(price.subtotal),
        float(price.delivery_fee),
        float(price.total),
    )

    # SOLUCIÓN PROFESIONAL: Construir kwargs dinámicamente
    order_kwargs = {
        "external_id": _generate_order_number(),
        "customer_name": body.customer_name,
        "customer_phone": body.customer_phone,
        "customer_email": body.customer_email,
        "pickup_address": body.pickup_address,
        "pickup_name": body.pickup_contact,
        "pickup_phone": body.pickup_phone,
        "delivery_address": body.delivery_address,
        "delivery_reference": body.delivery_reference or body.delivery_contact,
        "delivery_instructions": body.delivery_instructions or body.description,
        "items": order_items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": total,
        "payment_method": body.payment_method,
        "priority": body.priority.value,
        "estimated_delivery_time": now_naive + timedelta(minutes=body.sla_minutes),
        "sla_deadline": now_naive + timedelta(minutes=body.sla_minutes),
    }

    # Asignación segura de coordenadas (evita error si la columna no existe aún en la BD)
    if body.pickup_lat is not None and hasattr(Order, "pickup_latitude"):
        order_kwargs["pickup_latitude"] = body.pickup_lat
    if body.pickup_lng is not None and hasattr(Order, "pickup_longitude"):
        order_kwargs["pickup_longitude"] = body.pickup_lng
    if body.delivery_lat is not None and hasattr(Order, "delivery_latitude"):
        order_kwargs["delivery_latitude"] = body.delivery_lat
    if body.delivery_lng is not None and hasattr(Order, "delivery_longitude"):
        order_kwargs["delivery_longitude"] = body.delivery_lng

    order = Order(**order_kwargs)
    order.currency_code = "USD"
    order_pricing.apply(order, price)

    actor_id, expected_version = current_user.id, current_user.token_version
    db.add(order)
    await db.flush()  # Obtener ID generado antes de crear delivery

    # CRITICAL: Si se asigna rider al crear la orden, crear registro en deliveries
    if body.rider_id:
        await assign_order_manually(
            db,
            order,
            _parse_uuid(body.rider_id, "rider_id"),
            actor_id,
            expected_version,
            source="create_order",
        )

    return order


async def _created_order_response(db: AsyncSession, order_id: uuid.UUID) -> dict:
    refreshed = await db.execute(
        select(Order)
        .options(
            joinedload(Order.assigned_rider).joinedload(Rider.user),
            joinedload(Order.delivery),
        )
        .where(Order.id == order_id)
    )
    return _order_to_dict(refreshed.scalar_one())


@router.get("/stats/summary")
async def orders_summary(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ensure_operation_role(current_user)
    today = local_day(datetime.now(timezone.utc), settings.CELERY_TIMEZONE)
    start, end = day_bounds(today, settings.CELERY_TIMEZONE)
    stmt = (
        select(Order.status, func.count(Order.id))
        .where(Order.created_at >= start, Order.created_at < end)
        .group_by(Order.status)
    )
    if current_user.role == UserRole.REPARTIDOR:
        rider = await _get_rider_for_user(db, current_user.id)
        if rider is None:
            raise HTTPException(
                status_code=403, detail="Perfil de repartidor requerido"
            )
        stmt = stmt.where(Order.assigned_rider_id == rider.id)
    result = await db.execute(stmt)
    rows = result.all()
    summary = {r[0].value: r[1] for r in rows}
    total = sum(summary.values())
    return {"today": summary, "total_today": total}


@router.get("/{order_id}")
async def get_order(
    order_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Order)
        .options(
            joinedload(Order.assigned_rider).joinedload(Rider.user),
            joinedload(Order.delivery),
        )
        .where(Order.id == _parse_uuid(order_id, "order_id"))
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    await _ensure_rider_order_access(db, current_user, order)

    # Obtener información de configuración de bonos
    bonus_config = await _get_bonus_config_info(db)

    # Convertir orden a diccionario y agregar información de bonos
    order_dict = _order_to_dict(order)
    order_dict["rider_delivery_bonus"] = bonus_config["success_bonus"]
    order_dict["rider_failed_attempt_bonus"] = bonus_config["failed_attempt_bonus"]
    order_dict["is_bonus_config_valid"] = bonus_config["is_config_valid"]
    order_dict["bonus_config_warning"] = bonus_config["config_warning"]

    return order_dict


@router.patch("/{order_id}")
async def update_order(
    order_id: str,
    body: OrderUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR)
    ),
):
    actor_id, actor_version = current_user.id, current_user.token_version
    result = await db.execute(
        select(Order)
        .where(Order.id == _parse_uuid(order_id, "order_id"))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    current_status = order.status
    if current_status not in (OrderStatus.PENDIENTE, OrderStatus.ASIGNADO):
        raise HTTPException(
            status_code=400,
            detail=f"Solo se pueden editar pedidos PENDIENTE o ASIGNADO. Estado actual: {optional_enum_value(current_status)}",
        )

    update_data = body.model_dump(exclude_unset=True)
    if order.currency_code != "USD" and set(update_data) & {
        "items",
        "subtotal",
        "delivery_fee",
        "total",
        "declared_value",
    }:
        raise HTTPException(
            409,
            "La moneda histórica de la orden requiere revisión antes de cambiar importes",
        )

    direct_field_map = {
        "pickup_address": "pickup_address",
        "pickup_contact": "pickup_name",
        "pickup_phone": "pickup_phone",
        "delivery_address": "delivery_address",
        "delivery_reference": "delivery_reference",
        "delivery_instructions": "delivery_instructions",
        "payment_method": "payment_method",
    }
    for payload_field, model_field in direct_field_map.items():
        if payload_field in update_data:
            setattr(order, model_field, update_data[payload_field])

    if "description" in update_data and "delivery_instructions" not in update_data:
        order.delivery_instructions = update_data["description"]
    if "delivery_contact" in update_data and "delivery_reference" not in update_data:
        order.delivery_reference = update_data["delivery_contact"]

    if "priority" in update_data and body.priority is not None:
        order.priority = OrderPriority(body.priority.value)

    if order_pricing.MONEY_FIELDS.intersection(update_data):
        live = await db.scalar(
            select(User)
            .where(User.id == actor_id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        if live is None or not live.is_active or live.token_version != actor_version:
            raise HTTPException(401, "La sesión cambió antes de guardar el precio")
        if live.role not in (UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR):
            raise HTTPException(
                403, "El permiso para cambiar precios ya no está vigente"
            )
    order_pricing.update_price(order, update_data)

    coordinate_field_map = {
        "pickup_lat": "pickup_latitude",
        "pickup_lng": "pickup_longitude",
        "delivery_lat": "delivery_latitude",
        "delivery_lng": "delivery_longitude",
    }
    for payload_field, model_field in coordinate_field_map.items():
        if payload_field in update_data:
            setattr(order, model_field, update_data[payload_field])

    if body.sla_minutes is not None:
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        order.estimated_delivery_time = now_naive + timedelta(minutes=body.sla_minutes)
        order.sla_deadline = now_naive + timedelta(minutes=body.sla_minutes)

    await db.commit()
    refreshed = await db.execute(
        select(Order)
        .options(
            joinedload(Order.assigned_rider).joinedload(Rider.user),
            joinedload(Order.delivery),
        )
        .where(Order.id == order.id)
    )
    return _order_to_dict(refreshed.scalar_one())


@router.patch("/{order_id}/assign")
async def assign_rider(
    order_id: str,
    body: AssignRider,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR)
    ),
):
    actor_id, expected_version = current_user.id, current_user.token_version
    result = await db.execute(
        select(Order)
        .where(Order.id == _parse_uuid(order_id, "order_id"))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    if order.status not in (OrderStatus.PENDIENTE, OrderStatus.ASIGNADO):
        raise HTTPException(
            status_code=400,
            detail=f"No se puede asignar un pedido en estado {optional_enum_value(order.status)}",
        )

    candidate = await assign_order_manually(
        db,
        order,
        _parse_uuid(body.rider_id, "rider_id"),
        actor_id,
        expected_version,
        source="order_manual",
    )
    rider = candidate.rider
    await db.commit()

    # Inbox receipt and permitted external work were persisted with assignment.

    # REDIS AUDIT (Tiempo Real): Publicar evento para dashboards
    try:
        redis_logger = get_redis_audit_logger()
        if candidate.changed and redis_logger.connected:
            await redis_logger.log_order_assigned(
                order_id=str(order.id),
                rider_id=str(rider.id),
                assigned_by=str(current_user.id),
            )
    except Exception as e:
        logger.warning(f"No se pudo escribir audit en Redis: {e}")

    refreshed = await db.execute(
        select(Order)
        .options(
            joinedload(Order.assigned_rider).joinedload(Rider.user),
            joinedload(Order.delivery),
        )
        .where(Order.id == order.id)
    )
    return _order_to_dict(refreshed.scalar_one())


@router.post("/{order_id}/delivery-otp/email")
async def send_delivery_otp_email(
    order_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.SUPERADMIN, UserRole.GERENTE)),
):
    from app.services.delivery_otp import email_delivery_otp

    return await email_delivery_otp(db, order_id, current_user)


@router.patch("/{order_id}/status")
async def update_status(
    order_id: str,
    new_status: str,
    otp_code: Optional[str] = None,
    proof: Optional[OrderStatusProof] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    VALID_TRANSITIONS = {
        OrderStatus.PENDIENTE: [OrderStatus.ASIGNADO, OrderStatus.CANCELADO],
        OrderStatus.ASIGNADO: [OrderStatus.RECOLECTADO, OrderStatus.CANCELADO],
        OrderStatus.RECOLECTADO: [OrderStatus.EN_RUTA, OrderStatus.CANCELADO],
        OrderStatus.EN_RUTA: [
            OrderStatus.ENTREGADO,
            OrderStatus.FALLIDO,
            OrderStatus.CANCELADO,
        ],
    }

    ensure_operation_role(current_user, write=True)
    if proof is not None and proof.otp_code is not None:
        if otp_code is not None and otp_code != proof.otp_code:
            raise HTTPException(status_code=400, detail="Códigos OTP contradictorios")
        otp_code = proof.otp_code
    try:
        target = OrderStatus(new_status)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Estado inválido: {new_status}")
    if target == OrderStatus.CANCELADO:
        if current_user.role not in (UserRole.SUPERADMIN, UserRole.GERENTE):
            raise HTTPException(
                status_code=403, detail="La cancelación requiere gerencia"
            )
        cancelled_order = await cancel_order_coordinated(
            db,
            _parse_uuid(order_id, "order_id"),
            current_user.id,
            LEGACY_REASON,
            expected_token_version=current_user.token_version,
            commit=True,
        )
        return _order_to_dict(cancelled_order)

    result = await db.execute(
        select(Order)
        .where(Order.id == _parse_uuid(order_id, "order_id"))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    await _ensure_rider_order_access(db, current_user, order, write=True)

    if target == OrderStatus.ASIGNADO:
        raise HTTPException(
            status_code=409, detail="Use la operación de asignación con sus controles"
        )

    current_status = order.status
    allowed = (
        VALID_TRANSITIONS.get(current_status, []) if current_status is not None else []
    )
    if target not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Transición inválida: {optional_enum_value(order.status)} → {new_status}",
        )

    if target == OrderStatus.FALLIDO:
        raise HTTPException(
            status_code=409,
            detail="Registre el fallo desde la entrega e indique un motivo; no se cambió la orden",
        )

    if target == OrderStatus.ENTREGADO:
        delivery_result = await db.execute(
            select(Delivery)
            .where(Delivery.order_id == order.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        delivery = delivery_result.scalar_one_or_none()
        if delivery is not None:
            if delivery.status in (
                DeliveryStatus.COMPLETADA,
                DeliveryStatus.FALLIDA,
                DeliveryStatus.CANCELADA,
            ):
                raise HTTPException(
                    status_code=409,
                    detail="El estado de orden y entrega requiere revisión",
                )
            validate_delivery_otp(delivery, otp_code)

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    order.status = target
    if target == OrderStatus.RECOLECTADO:
        order.picked_up_at = now_naive  # type: ignore[assignment]
    elif target == OrderStatus.ENTREGADO:
        order.delivered_at = now_naive  # type: ignore[assignment]

        # CRITICAL FIX: Ensure delivery and financial records are created when order is marked as delivered
        await _ensure_delivery_and_financial_records(db, order, now_naive)

    await db.commit()
    return _order_to_dict(order)


async def _ensure_delivery_and_financial_records(
    db: AsyncSession, order: Order, now: datetime
) -> None:
    """
    Asegura que cuando una orden se marca como ENTREGADO, existan los registros
    correspondientes en las tablas deliveries y financials.

    Esto soluciona el problema donde órdenes completadas desde el panel de operador
    o rider no aparecían en la auditoría del manager.
    """
    if not order.assigned_rider_id:
        logger.warning(f"Orden {order.id} marcada como entregada sin rider asignado")
        return

    await db.execute(select(Order.id).where(Order.id == order.id).with_for_update())
    await ensure_bonus_outcome(db, order.id, success=True)
    rider_id = order.assigned_rider_id

    # 1. Verificar/Crear registro en deliveries
    delivery_result = await db.execute(
        select(Delivery).where(Delivery.order_id == order.id).with_for_update()
    )
    delivery = delivery_result.scalar_one_or_none()

    if delivery is not None:
        await ensure_new_bonus_snapshot(db, delivery, success=True)
    elif (
        await db.scalar(
            select(Financial.id).where(
                Financial.idempotency_key == f"pago_entrega_{order.id}"
            )
        )
        is not None
    ):
        raise HTTPException(
            409, "Existe un bono previo sin snapshot; requiere revisión"
        )
    from app.services.bonus_base_settings import load_bonus_bases

    bonus_value = (await load_bonus_bases(db, ["rider_delivery_bonus"])).get(
        "rider_delivery_bonus"
    )
    from app.services.zone_bonus_factors import configured_rider_bonus
    from app.services.delivery_ledger import bonus_component

    raw_base = bonus_component(bonus_value if bonus_value is not None else "2.50")
    declared = await configured_rider_bonus(db, rider_id, raw_base)
    base_payment, factor_snapshot = (
        declared if declared is not None else (calculated_bonus(raw_base), None)
    )

    if not delivery:
        # Calcular SLA si es posible
        sla_actual_minutes = None
        sla_compliant = None
        total_time = None

        if order.accepted_at and order.delivered_at:
            total_time = int((order.delivered_at - order.accepted_at).total_seconds())
            sla_actual_minutes = int(total_time / 60)

            if order.sla_deadline:
                sla_compliant = order.delivered_at <= order.sla_deadline

        # Crear registro de entrega
        delivery = Delivery(
            order_id=order.id,
            rider_id=rider_id,
            status=DeliveryStatus.COMPLETADA,
            started_at=order.accepted_at,
            completed_at=order.delivered_at,
            total_time=total_time,
            sla_expected_minutes=getattr(order, "sla_minutes", 60),
            sla_actual_minutes=sla_actual_minutes,
            sla_compliant=sla_compliant,
        )
        delivery.id = uuid.uuid4()
        db.add(delivery)
        logger.info(f"Registro de entrega creado automáticamente para orden {order.id}")
    else:
        # Actualizar entrega existente si está en estado adecuado
        if delivery.status not in [
            DeliveryStatus.COMPLETADA,
            DeliveryStatus.FALLIDA,
            DeliveryStatus.CANCELADA,
        ]:
            delivery.status = DeliveryStatus.COMPLETADA
            delivery.completed_at = now

            # Recalcular SLA
            if delivery.started_at:
                elapsed_minutes = int((now - delivery.started_at).total_seconds() / 60)
                delivery.sla_actual_minutes = elapsed_minutes
                if delivery.sla_expected_minutes:
                    delivery.sla_compliant = (
                        elapsed_minutes <= delivery.sla_expected_minutes
                    )

            logger.info(f"Registro de entrega actualizado para orden {order.id}")

    delivery.locked_bonus_factors = factor_snapshot
    delivery.locked_bonus_amount = base_payment
    delivery.locked_bonus_currency = "USD"
    delivery.locked_bonus_type = LockedBonusType.SUCCESS
    delivery.bonus_snapshot_date = now
    delivery.bonus_config_warning_snapshot = (
        "rider_delivery_bonus no configurado; se conserva fallback 2.50"
        if bonus_value is None
        else None
    )
    await db.flush()
    idempotency_key = f"pago_entrega_{order.id}"
    if base_payment > 0:
        # Crear registro financiero
        await FinancialService(db).create_ledger_entry(
            rider_id=rider_id,
            amount=base_payment,
            transaction_type=TransactionType.PAGO_ENTREGA,
            description=f"Pago por entrega de orden {getattr(order, 'external_id', order.id)}",
            reference_id=str(order.id),
            source_type="order",
            source_id=str(order.id),
            idempotency_key=idempotency_key,
            status=PaymentStatus.PROCESADO,
            commit=False,
        )
        await db.flush()
        logger.info(
            f"Registro financiero creado automáticamente para orden {order.id} - Rider {rider_id} - Bono: {base_payment}"
        )

    from app.services.delivery_notifications import enqueue_completion_notice

    await enqueue_completion_notice(db, order, delivery, source="order_status")


@router.patch("/{order_id}/cancel")
async def cancel_order(
    order_id: str,
    body: CancelOrderBody,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.SUPERADMIN, UserRole.GERENTE)),
):
    """
    Elimina lógicamente la orden cambiándola a estado CANCELADO.
    No borra el registro de la base de datos.
    """
    order = await cancel_order_coordinated(
        db,
        _parse_uuid(order_id, "order_id"),
        current_user.id,
        body.reason,
        expected_token_version=current_user.token_version,
        commit=True,
    )
    return _order_to_dict(order)


@router.post("/{order_id}/assign-auto", status_code=200)
async def assign_order_auto(
    order_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.GERENTE, UserRole.SUPERADMIN, UserRole.OPERADOR)
    ),
):
    """
    [GERENTE/OPERADOR] Asigna automáticamente el pedido al repartidor ACTIVO y ONLINE más cercano.
    Usa el algoritmo de distancia esférica (Haversine/PostGIS).
    CORRECCIÓN: Se usan los nombres correctos de columnas (pickup_lat/pickup_lng).
    """
    # Capture the authenticated epoch before waiting on Order/Delivery/Rider.
    actor_id, expected_version = current_user.id, current_user.token_version
    # 1. Obtener el pedido
    result = await db.execute(
        select(Order)
        .where(Order.id == _parse_uuid(order_id, "order_id"))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    if order.status != OrderStatus.PENDIENTE:
        raise HTTPException(
            status_code=400,
            detail=f"El pedido ya está en estado {order.status}. Solo se pueden asignar pendientes.",
        )

    # Verificar coordenadas con los nombres correctos (pickup_lat/pickup_lng)
    if order.pickup_latitude is None or order.pickup_longitude is None:
        raise HTTPException(
            status_code=400,
            detail="El pedido no tiene coordenadas de recogida definidas.",
        )
    try:
        coordinate(order.pickup_latitude, order.pickup_longitude)
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Las coordenadas de recogida son inválidas"
        )

    # 2. Buscar riders cercanos (Lógica optimizada con PostGIS)
    # Punto de referencia: Ubicación del restaurante (pickup)
    # Nota: ST_MakePoint espera (longitud, latitud) -> (x, y)
    ref_point = func.ST_SetSRID(
        func.ST_MakePoint(order.pickup_longitude, order.pickup_latitude), 4326
    )

    delivery = await lock_assignment_delivery(db, order)
    # Bound the search to five live-account candidates; lock/recheck each below.
    stmt = (
        select(Rider.id)
        .join(User, User.id == Rider.user_id)
        .where(
            Rider.status == RiderStatus.ACTIVO,
            Rider.is_online == True,
            Rider.last_location.isnot(None),
            Rider.last_lat.is_not(None),
            Rider.last_lng.is_not(None),
            Rider.last_lat.between(-90, 90),
            Rider.last_lng.between(-180, 180),
            User.is_active.is_(True),
            User.role == UserRole.REPARTIDOR,
        )
        .order_by(func.ST_DistanceSphere(Rider.last_location, ref_point), Rider.id)
        .limit(5)
    )

    rider_result = await db.execute(stmt)
    nearby_riders = rider_result.scalars().all()

    if not nearby_riders:
        raise HTTPException(
            status_code=404,
            detail="No hay repartidores disponibles cerca del restaurante.",
        )

    candidate = None
    for rider_id in nearby_riders:
        candidate = await assignment_candidate(
            db,
            rider_id,
            actor_id,
            expected_version,
            require_online=True,
            skip_locked=True,
        )
        if candidate is not None:
            break
    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="No hay repartidores habilitados disponibles; vuelva a intentar",
        )
    best_rider = candidate.rider

    # Calcular distancia real en KM usando Haversine (Python) para la respuesta
    # Asumimos que last_lat/last_lng existen porque last_location no es None
    if best_rider.last_lat is None or best_rider.last_lng is None:
        raise HTTPException(
            status_code=409, detail="La ubicación del repartidor requiere revisión"
        )
    distance_km = _haversine_distance(
        order.pickup_latitude,
        order.pickup_longitude,
        best_rider.last_lat,
        best_rider.last_lng,
    )

    await apply_order_assignment(db, order, delivery, candidate, source="order_auto")

    # 5. Crear notificación para el rider
    try:
        from app.models.notification import Notification, NotificationType

        notification = Notification(
            id=uuid.uuid4(),
            rider_id=best_rider.id,
            user_id=best_rider.user_id,
            notification_type=NotificationType.ASIGNACION_PEDIDO,
            title="📦 Nuevo Pedido Asignado",
            message=f"Tienes un nuevo pedido cerca de tu ubicación. Distancia aprox: {distance_km:.2f} km.",
            data={"order_id": str(order.id), "distance_km": round(distance_km, 2)},
            is_read=False,
            is_sent=False,
            channels="in_app",
        )
        db.add(notification)
    except ImportError:
        logger.warning(
            "Modelo de Notificaciones no encontrado, saltando creación de notificación."
        )

    await db.commit()
    await db.refresh(order)

    return {
        "message": "Pedido asignado exitosamente",
        "order_id": str(order.id),
        "assigned_rider": {
            "id": str(best_rider.id),
            "name": f"{candidate.owner.first_name or ''} {candidate.owner.last_name or ''}".strip(),
            "distance_km": round(distance_km, 2),
        },
        "other_candidates": len(nearby_riders) - 1,
    }
