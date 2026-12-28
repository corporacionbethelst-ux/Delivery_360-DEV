"""
Delivery360 - API Endpoints para Entregas (VERSIÓN PRODUCCIÓN CON FASES 1, 2 y 3)
Optimizado para rendimiento, sin logs de debug y con serialización robusta.
Incluye:
- Fase 1: Bonos configurables.
- Fase 2: Pagos por intentos fallidos.
- Fase 3: Multiplicadores por zona geográfica.
"""

from datetime import datetime, timezone
import uuid
import logging
from typing import Optional, Dict, Any, List
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.api.v1.auth import get_current_user, require_role
from app.core.serialization import optional_enum_value
from app.core.database import get_db
from app.schemas.rider_deliveries import RiderCompletedPage
from app.services.rider_delivery_history import completed_page
from app.services.order_assignment import assign_order_manually
from app.core.operation_permissions import (
    ensure_operation_role,
    ensure_rider_resource_access,
)
from app.core.delivery_rules import validate_delivery_otp, ensure_delivery_not_terminal
from app.models.delivery import (
    Delivery,
    DeliveryStatus,
    DeliveryFailureCause,
    LockedBonusType,
)
from app.models.order import Order, OrderStatus
from app.models.rider import Rider, RiderStatus
from app.models.user import User, UserRole
from app.models.financial import Financial, TransactionType, PaymentStatus
from app.services.financial_service import FinancialService, money
from app.services.delivery_ledger import (
    bonus_component,
    calculated_bonus,
    validate_bonus_receipt,
    lock_delivery_transition,
    ensure_bonus_outcome,
    ensure_new_bonus_snapshot,
)
from app.models.zone import Zone  # Importado para Fase 3
from app.services.notification_service import NotificationService
from app.services.redis_audit_service import get_redis_audit_logger
from app.services.audit_service import get_audit_service
from app.services.delivery_service import DeliveryService
from app.models.audit_log import ActionType
from app.utils.delivery_analysis import DeliveryIssueAnalyzer

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/deliveries")

# Instancia del servicio de entregas
delivery_service = DeliveryService()


# --- Schemas de Entrada ---
class DeliveryAssign(BaseModel):
    rider_id: str


class DeliveryStart(BaseModel):
    lat: Optional[float] = None
    lng: Optional[float] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class DeliveryComplete(BaseModel):
    otp_code: Optional[str] = None
    notes: Optional[str] = None
    customer_name_received: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None


class DeliveryFail(BaseModel):
    failure_cause: str  # Ahora usa el ENUM estandarizado
    issue_description: Optional[str] = None  # Opcional para contexto adicional


class DeliveryStatusUpdate(BaseModel):
    """Schema para actualizar el estado de una entrega."""

    status: str
    issue_type: Optional[str] = None
    issue_description: Optional[str] = None
    otp_code: Optional[str] = None
    notes: Optional[str] = None
    customer_name_received: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None


# --- Helpers Internos ---


def _parse_uuid(value: str, field_name: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field_name} inválido")


async def _get_rider_for_user(db: AsyncSession, user_id) -> Optional[Rider]:
    """Obtiene el perfil rider de un usuario de forma eficiente."""
    stmt = select(Rider).where(Rider.user_id == user_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


def _serialize_delivery(
    delivery: Delivery,
    rider: Optional[Rider],
    user: Optional[User],
    order: Optional[Order],
) -> Dict[str, Any]:
    """
    Serialización centralizada y segura.
    Maneja casos donde las relaciones pueden ser None sin lanzar excepciones.
    INCLUYE LOS CAMPOS DE BLOQUEO DE BONO PARA VERIFICACIÓN.
    INCLUYE FASE 5: bonus_breakdown para desglose visual en frontend.
    """
    # Datos del Rider
    rider_data = None
    if rider:
        rider_data = {
            "id": str(rider.id),
            "first_name": user.first_name if user else "Sin Nombre",
            "last_name": (user.last_name or "") if user else "",
            "vehicle_type": rider.vehicle_type.value if rider.vehicle_type else None,
            "status": rider.status.value if rider.status else None,
            "is_online": getattr(rider, "is_online", False),
            "tier": (
                rider.tier.value
                if rider.tier and hasattr(rider.tier, "value")
                else (str(rider.tier) if rider.tier else None)
            ),
        }

    # Datos de la Orden/Cliente
    customer_name = "Desconocido"
    external_id = None
    if order:
        customer_name = order.customer_name or "Desconocido"
        external_id = order.external_id

    # FASE 5: Calcular desglose del bono si hay locked_bonus_amount
    bonus_breakdown = None
    if delivery.locked_bonus_amount is not None:
        total_bonus = float(delivery.locked_bonus_amount)

        # Usar los campos guardados en la DB para el desglose exacto (FASE 5)
        bonus_breakdown = {
            "base": (
                float(delivery.locked_bonus_base)
                if delivery.locked_bonus_base is not None
                else None
            ),
            "zone_multiplier": (
                float(delivery.locked_bonus_zone_multiplier)
                if delivery.locked_bonus_zone_multiplier is not None
                else None
            ),
            "tier_multiplier": (
                float(delivery.locked_bonus_tier_multiplier)
                if delivery.locked_bonus_tier_multiplier is not None
                else None
            ),
            "tier_level": delivery.locked_bonus_tier_level
            or (rider_data["tier"] if rider_data else None),
            "total": total_bonus,
        }

    return {
        "id": str(delivery.id),
        "order_id": str(delivery.order_id),
        "external_id": external_id,
        "customer_name": customer_name,
        "rider_id": str(delivery.rider_id) if delivery.rider_id else None,
        "rider": rider_data,
        "status": (optional_enum_value(delivery.status)),
        "started_at": delivery.started_at.isoformat() if delivery.started_at else None,
        "completed_at": (
            delivery.completed_at.isoformat() if delivery.completed_at else None
        ),
        "current_latitude": delivery.current_latitude,
        "current_longitude": delivery.current_longitude,
        "last_location_update": (
            delivery.last_location_update.isoformat()
            if delivery.last_location_update
            else None
        ),
        "pickup_address": order.pickup_address if order else None,
        "delivery_address": order.delivery_address if order else None,
        "estimated_delivery_time": (
            order.estimated_delivery_time.isoformat()
            if order and order.estimated_delivery_time
            else None
        ),
        "total_amount": order.total if order else None,
        "payment_method": order.payment_method if order else None,
        "total_time": delivery.total_time,
        "distance_total": delivery.distance_total,
        "sla_compliant": delivery.sla_compliant,
        "sla_actual_minutes": delivery.sla_actual_minutes,
        # Campos de fallo para el frontend
        "failure_cause": (
            delivery.failure_cause.value
            if delivery.failure_cause and hasattr(delivery.failure_cause, "value")
            else (delivery.failure_cause if delivery.failure_cause else None)
        ),
        "issue_type": delivery.issue_type,
        "issue_description": delivery.issue_description,
        "has_issues": delivery.has_issues,
        # CAMPOS DE BLOQUEO DE BONO - CRÍTICOS PARA AUDITORÍA
        "locked_bonus_amount": (
            float(delivery.locked_bonus_amount)
            if delivery.locked_bonus_amount is not None
            else None
        ),
        "locked_bonus_type": (
            delivery.locked_bonus_type.value
            if delivery.locked_bonus_type
            and hasattr(delivery.locked_bonus_type, "value")
            else (
                str(delivery.locked_bonus_type) if delivery.locked_bonus_type else None
            )
        ),
        "bonus_snapshot_date": (
            delivery.bonus_snapshot_date.isoformat()
            if delivery.bonus_snapshot_date
            else None
        ),
        "bonus_config_warning_snapshot": delivery.bonus_config_warning_snapshot,
        # FASE 5: Campos de desglose para visualización frontend
        "locked_bonus_base": (
            float(delivery.locked_bonus_base)
            if delivery.locked_bonus_base is not None
            else None
        ),
        "locked_bonus_zone_multiplier": (
            float(delivery.locked_bonus_zone_multiplier)
            if delivery.locked_bonus_zone_multiplier is not None
            else None
        ),
        "locked_bonus_tier_multiplier": (
            float(delivery.locked_bonus_tier_multiplier)
            if delivery.locked_bonus_tier_multiplier is not None
            else None
        ),
        "locked_bonus_tier_level": delivery.locked_bonus_tier_level,
        # FASE 5: Desglose detallado del bono para visualización frontend
        "bonus_breakdown": bonus_breakdown,
        "created_at": delivery.created_at.isoformat() if delivery.created_at else None,
        "updated_at": delivery.updated_at.isoformat() if delivery.updated_at else None,
    }


def _order_status_to_delivery_status(order_status) -> str:
    status_value = (
        order_status.value if hasattr(order_status, "value") else str(order_status)
    )
    if status_value == OrderStatus.ENTREGADO.value:
        return DeliveryStatus.COMPLETADA.value
    if status_value == OrderStatus.FALLIDO.value:
        return DeliveryStatus.FALLIDA.value
    if status_value in (OrderStatus.RECOLECTADO.value, OrderStatus.EN_RUTA.value):
        return DeliveryStatus.EN_ROUTE.value
    if status_value == OrderStatus.ASIGNADO.value:
        return DeliveryStatus.INICIADA.value
    return DeliveryStatus.PENDIENTE.value


def _serialize_order_as_delivery(
    order: Order, rider: Optional[Rider], user: Optional[User]
) -> Dict[str, Any]:
    """Fallback para órdenes asignadas que aún no tienen fila en deliveries."""
    rider_data = None
    if rider:
        rider_data = {
            "id": str(rider.id),
            "first_name": user.first_name if user else "Sin Nombre",
            "last_name": (user.last_name or "") if user else "",
            "vehicle_type": rider.vehicle_type.value if rider.vehicle_type else None,
            "status": rider.status.value if rider.status else None,
            "is_online": getattr(rider, "is_online", False),
        }

    status = _order_status_to_delivery_status(order.status)
    return {
        "id": f"order-{order.id}",
        "order_id": str(order.id),
        "external_id": order.external_id,
        "customer_name": order.customer_name or "Desconocido",
        "rider_id": str(order.assigned_rider_id) if order.assigned_rider_id else None,
        "rider": rider_data,
        "status": status,
        "started_at": order.accepted_at.isoformat() if order.accepted_at else None,
        "completed_at": order.delivered_at.isoformat() if order.delivered_at else None,
        "current_latitude": getattr(rider, "last_lat", None) if rider else None,
        "current_longitude": getattr(rider, "last_lng", None) if rider else None,
        "last_location_update": (
            rider.last_location_at.isoformat()
            if rider and rider.last_location_at
            else None
        ),
        "pickup_address": order.pickup_address,
        "delivery_address": order.delivery_address,
        "estimated_delivery_time": (
            order.estimated_delivery_time.isoformat()
            if order.estimated_delivery_time
            else None
        ),
        "total_amount": order.total,
        "payment_method": order.payment_method,
        "total_time": None,
        "distance_total": None,
        "sla_compliant": None,
        "sla_actual_minutes": None,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
    }


# --- Endpoints Principales ---


@router.get("")
async def list_deliveries(
    status: Optional[str] = Query(None),
    rider_id: Optional[str] = Query(None),
    order_id: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    include_total: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Lista entregas con JOINs explícitos para obtener datos de Riders, Users y Orders.
    Soporta paginación y filtros por estado, rider u orden.
    Devuelve: { "items": [...], "total": <count_real> }
    """
    # 1. Definición de Alias para evitar ambigüedades en JOINs
    ensure_operation_role(current_user)
    d_alias = aliased(Delivery)
    r_alias = aliased(Rider)
    u_alias = aliased(User)
    o_alias = aliased(Order)

    # 2. Construcción de consulta base SIN paginación (para contar)
    base_stmt = (
        select(d_alias, r_alias, u_alias, o_alias)
        .outerjoin(r_alias, d_alias.rider_id == r_alias.id)
        .outerjoin(u_alias, r_alias.user_id == u_alias.id)
        .outerjoin(o_alias, d_alias.order_id == o_alias.id)
    )

    # 3. Filtros de Seguridad y Negocio
    if current_user.role == UserRole.REPARTIDOR:
        rider_profile = await _get_rider_for_user(db, current_user.id)
        if not rider_profile:
            raise HTTPException(
                status_code=404, detail="Perfil de repartidor no encontrado"
            )
        base_stmt = base_stmt.where(d_alias.rider_id == rider_profile.id)

    if status:
        try:
            base_stmt = base_stmt.where(d_alias.status == DeliveryStatus(status))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Estado inválido: {status}")

    if rider_id:
        base_stmt = base_stmt.where(
            d_alias.rider_id == _parse_uuid(rider_id, "rider_id")
        )

    if order_id:
        base_stmt = base_stmt.where(
            d_alias.order_id == _parse_uuid(order_id, "order_id")
        )

    # 4. Conteo TOTAL antes de aplicar cualquier lógica de fallback o paginación
    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total_result = await db.execute(count_stmt)
    total_count = total_result.scalar() or 0

    # 5. Aplicar ordenamiento y paginación a la consulta principal
    stmt = base_stmt.order_by(d_alias.created_at.desc())
    stmt = stmt.offset(offset).limit(limit)

    # 6. Ejecución consulta principal
    result = await db.execute(stmt)
    rows = result.all()

    # 7. Serialización
    items = []
    for row in rows:
        delivery, rider, user, order = row
        items.append(_serialize_delivery(delivery, rider, user, order))

    # 8. Fallback: órdenes asignadas que todavía no tienen registro en deliveries.
    missing_delivery_alias = aliased(Delivery)
    fallback_rider = aliased(Rider)
    fallback_user = aliased(User)
    fallback_stmt = (
        select(o_alias, fallback_rider, fallback_user)
        .outerjoin(
            missing_delivery_alias, missing_delivery_alias.order_id == o_alias.id
        )
        .outerjoin(fallback_rider, o_alias.assigned_rider_id == fallback_rider.id)
        .outerjoin(fallback_user, fallback_rider.user_id == fallback_user.id)
        .where(
            o_alias.assigned_rider_id.isnot(None),
            missing_delivery_alias.id.is_(None),
        )
        .order_by(o_alias.created_at.desc())
    )

    if current_user.role == UserRole.REPARTIDOR:
        rider_profile = await _get_rider_for_user(db, current_user.id)
        if rider_profile:
            fallback_stmt = fallback_stmt.where(
                o_alias.assigned_rider_id == rider_profile.id
            )

    if rider_id:
        fallback_stmt = fallback_stmt.where(
            o_alias.assigned_rider_id == _parse_uuid(rider_id, "rider_id")
        )
    if order_id:
        fallback_stmt = fallback_stmt.where(
            o_alias.id == _parse_uuid(order_id, "order_id")
        )

    if offset == 0:
        fallback_result = await db.execute(fallback_stmt.limit(50))
        for order, rider, user in fallback_result.all():
            fallback_item = _serialize_order_as_delivery(order, rider, user)
            if status and fallback_item["status"] != status:
                continue
            items.append(fallback_item)

    final_total = total_count + len(items) - len(rows) if offset == 0 else total_count

    return {"items": items, "total": final_total, "limit": limit, "offset": offset}


@router.get("/my/completed", response_model=RiderCompletedPage)
async def my_completed_deliveries(
    request: Request,
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0, le=2147483647),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.REPARTIDOR)),
):
    """Real completed history by authenticated owner, with complete counts and explicit missing dates."""
    pairs = list(request.query_params.multi_items())
    if set(request.query_params) - {"limit", "offset"} or len(pairs) != len(
        request.query_params
    ):
        raise HTTPException(status_code=422, detail="Filtros de consulta no soportados")
    rider_id = await db.scalar(select(Rider.id).where(Rider.user_id == current_user.id))
    if rider_id is None:
        raise HTTPException(
            status_code=404, detail="Perfil de repartidor no encontrado"
        )
    return await completed_page(db, rider_id, limit, offset)


@router.get("/page")
async def delivery_catalog_page(
    status: Optional[DeliveryStatus] = Query(None),
    rider_id: Optional[uuid.UUID] = Query(None),
    unassigned: Optional[bool] = Query(None),
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.GERENTE, UserRole.SUPERADMIN, UserRole.OPERADOR)
    ),
):
    """Real delivery rows only; no synthetic order fallbacks or unbounded extras."""
    if unassigned is True and rider_id is not None:
        raise HTTPException(
            status_code=400, detail="Filtros de asignación incompatibles"
        )
    delivery, rider, user, order = (
        aliased(Delivery),
        aliased(Rider),
        aliased(User),
        aliased(Order),
    )
    statement = (
        select(delivery, rider, user, order)
        .outerjoin(rider, delivery.rider_id == rider.id)
        .outerjoin(user, rider.user_id == user.id)
        .outerjoin(order, delivery.order_id == order.id)
    )
    if status is not None:
        statement = statement.where(delivery.status == status)
    if rider_id is not None:
        statement = statement.where(delivery.rider_id == rider_id)
    if unassigned is not None:
        statement = statement.where(
            delivery.rider_id.is_(None) if unassigned else delivery.rider_id.isnot(None)
        )
    total = await db.scalar(select(func.count()).select_from(statement.subquery()))
    result = await db.execute(
        statement.order_by(delivery.created_at.desc(), delivery.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return {
        "items": [_serialize_delivery(*row) for row in result.all()],
        "total": total or 0,
        "limit": limit,
        "offset": offset,
    }


@router.get("/bonuses/exact")
async def get_exact_delivery_bonuses(
    request: Request,
    order_ids: str = Query(..., min_length=36, max_length=369),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.services.delivery_bonus_exact import report

    if (
        set(request.query_params) != {"order_ids"}
        or len(request.query_params.multi_items()) != 1
    ):
        raise HTTPException(422, "La consulta solo admite order_ids")
    return await report(db, current_user, order_ids)


@router.get("/{delivery_id}")
async def get_delivery(
    delivery_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Obtiene el detalle completo de una entrega específica."""
    ensure_operation_role(current_user)
    d_alias = aliased(Delivery)
    r_alias = aliased(Rider)
    u_alias = aliased(User)
    o_alias = aliased(Order)

    stmt = (
        select(d_alias, r_alias, u_alias, o_alias)
        .outerjoin(r_alias, d_alias.rider_id == r_alias.id)
        .outerjoin(u_alias, r_alias.user_id == u_alias.id)
        .outerjoin(o_alias, d_alias.order_id == o_alias.id)
        .where(d_alias.id == _parse_uuid(delivery_id, "delivery_id"))
    )

    result = await db.execute(stmt)
    row = result.first()

    if not row:
        raise HTTPException(status_code=404, detail="Entrega no encontrada")

    delivery, rider, user, order = row

    await ensure_rider_resource_access(db, current_user, delivery.rider_id)

    return _serialize_delivery(delivery, rider, user, order)


import asyncio
from datetime import datetime, timezone

from app.services.notification_hooks import notify_event


@router.post("/{delivery_id}/assign")
async def assign_delivery(
    delivery_id: str,
    body: DeliveryAssign,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.SUPERADMIN, UserRole.GERENTE, UserRole.OPERADOR)
    ),
):
    """Asigna un repartidor a una entrega pendiente."""
    actor_id, expected_version = current_user.id, current_user.token_version
    requested_rider = _parse_uuid(body.rider_id, "rider_id")
    delivery = await lock_delivery_transition(
        db, _parse_uuid(delivery_id, "delivery_id"), actor_id=current_user.id
    )
    if delivery.status != DeliveryStatus.PENDIENTE and not (
        delivery.status == DeliveryStatus.INICIADA
        and delivery.rider_id == requested_rider
    ):
        raise HTTPException(
            status_code=400,
            detail=f"No se puede asignar en estado {optional_enum_value(delivery.status)}",
        )

    order = await db.scalar(
        select(Order)
        .where(Order.id == delivery.order_id)
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise HTTPException(
            status_code=409, detail="La orden de la entrega requiere revisión"
        )
    candidate = await assign_order_manually(
        db,
        order,
        requested_rider,
        actor_id,
        expected_version,
        source="delivery_manual",
    )
    rider = candidate.rider

    await db.commit()

    await db.refresh(delivery, attribute_names=["rider", "order"])
    if delivery.rider:
        await db.refresh(delivery.rider, attribute_names=["user"])

    r_alias = aliased(Rider)
    u_alias = aliased(User)
    o_alias = aliased(Order)

    # Assignment receipt and external queue are already part of its commit.

    final_stmt = (
        select(Delivery, r_alias, u_alias, o_alias)
        .outerjoin(r_alias, Delivery.rider_id == r_alias.id)
        .outerjoin(u_alias, r_alias.user_id == u_alias.id)
        .outerjoin(o_alias, Delivery.order_id == o_alias.id)
        .where(Delivery.id == delivery.id)
    )
    res = await db.execute(final_stmt)
    record = res.first()
    if record is None:
        raise HTTPException(status_code=404, detail="Entrega no encontrada")
    d_row, r_row, u_row, o_row = record

    return _serialize_delivery(d_row, r_row, u_row, o_row)


@router.post("/{delivery_id}/start")
async def start_delivery(
    delivery_id: str,
    body: DeliveryStart,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Inicia el proceso de entrega (camino a pickup)."""
    ensure_operation_role(current_user, write=True)
    delivery = await lock_delivery_transition(
        db, _parse_uuid(delivery_id, "delivery_id"), actor_id=current_user.id
    )

    await ensure_rider_resource_access(db, current_user, delivery.rider_id, write=True)

    if delivery.status not in [DeliveryStatus.INICIADA, DeliveryStatus.EN_PICKUP]:
        raise HTTPException(
            status_code=400,
            detail=f"Estado inválido para iniciar: {optional_enum_value(delivery.status)}",
        )

    # A mismatched historical delivery must never reopen a finished order.
    order = await db.get(Order, delivery.order_id)
    if order is None or order.status not in (
        OrderStatus.ASIGNADO,
        OrderStatus.RECOLECTADO,
        OrderStatus.EN_RUTA,
    ):
        raise HTTPException(
            status_code=409, detail="El estado de orden y entrega requiere revisión"
        )

    if body.lat is not None:
        delivery.current_latitude = body.lat
    if body.lng is not None:
        delivery.current_longitude = body.lng

    # Persist UTC without tzinfo, matching the PostgreSQL timestamp columns.
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    delivery.status = DeliveryStatus.EN_ROUTE
    delivery.started_at = delivery.started_at or now
    delivery.left_pickup_at = delivery.left_pickup_at or now
    # lock_delivery_transition already holds the parent Order lock.
    order.status = OrderStatus.EN_RUTA

    await db.commit()

    await db.refresh(delivery, attribute_names=["rider", "order"])
    if delivery.rider:
        await db.refresh(delivery.rider, attribute_names=["user"])

    r_alias = aliased(Rider)
    u_alias = aliased(User)
    o_alias = aliased(Order)
    final_stmt = (
        select(Delivery, r_alias, u_alias, o_alias)
        .outerjoin(r_alias, Delivery.rider_id == r_alias.id)
        .outerjoin(u_alias, r_alias.user_id == u_alias.id)
        .outerjoin(o_alias, Delivery.order_id == o_alias.id)
        .where(Delivery.id == delivery.id)
    )
    res = await db.execute(final_stmt)
    record = res.first()
    if record is None:
        raise HTTPException(status_code=404, detail="Entrega no encontrada")
    d_row, r_row, u_row, o_row = record

    return _serialize_delivery(d_row, r_row, u_row, o_row)


@router.post("/{delivery_id}/complete")
async def complete_delivery(
    delivery_id: str,
    body: DeliveryComplete,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Marca la entrega como completada exitosamente y genera el registro financiero.

    IMPORTANTE: Delega toda la lógica de cálculo de bonos y snapshot financiero
    al método delivery_service.complete_delivery() para asegurar consistencia.
    """
    ensure_operation_role(current_user, write=True)
    parsed_id = _parse_uuid(delivery_id, "delivery_id")
    delivery = await delivery_service.get_delivery(db, parsed_id)
    await ensure_rider_resource_access(db, current_user, delivery.rider_id, write=True)

    # Convertir datos del body al schema esperado por el servicio
    from app.schemas.delivery import ProofOfDeliveryCreate

    proof_data = ProofOfDeliveryCreate(
        delivery_id=parsed_id,
        photo_url=None,  # No se usa foto en este endpoint legacy
        signature_base64=None,
        otp_code=body.otp_code,
        customer_name=body.customer_name_received,
        delivery_latitude=body.lat,
        delivery_longitude=body.lng,
        notes=body.notes,
    )

    # Delegar toda la lógica al servicio que contiene el cálculo completo de bonos
    delivery = await delivery_service.complete_delivery(
        db=db,
        delivery_id=parsed_id,
        proof_data=proof_data,
        completed_by=current_user.id,
    )

    # Recargar relaciones para la respuesta
    await db.refresh(delivery, attribute_names=["rider", "order"])
    if delivery.rider:
        await db.refresh(delivery.rider, attribute_names=["user"])

    r_alias = aliased(Rider)
    u_alias = aliased(User)
    o_alias = aliased(Order)
    final_stmt = (
        select(Delivery, r_alias, u_alias, o_alias)
        .outerjoin(r_alias, Delivery.rider_id == r_alias.id)
        .outerjoin(u_alias, r_alias.user_id == u_alias.id)
        .outerjoin(o_alias, Delivery.order_id == o_alias.id)
        .where(Delivery.id == delivery.id)
    )
    result = await db.execute(final_stmt)
    record = result.first()
    if record is None:
        raise HTTPException(status_code=404, detail="Entrega no encontrada")
    d_row, r_row, u_row, o_row = record

    return _serialize_delivery(d_row, r_row, u_row, o_row)


@router.post("/{delivery_id}/fail")
async def fail_delivery(
    delivery_id: str,
    body: DeliveryFail,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Marca la entrega como fallida con razón estandarizada y crea pago de intento fallido si corresponde."""
    ensure_operation_role(current_user, write=True)
    result = await db.execute(
        select(Delivery).where(Delivery.id == _parse_uuid(delivery_id, "delivery_id"))
    )
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Entrega no encontrada")

    await ensure_rider_resource_access(db, current_user, delivery.rider_id, write=True)

    allowed_statuses = [
        DeliveryStatus.PENDIENTE,
        DeliveryStatus.INICIADA,
        DeliveryStatus.EN_PICKUP,
        DeliveryStatus.EN_ROUTE,
        DeliveryStatus.EN_DESTINO,
    ]
    if delivery.status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Estado inválido para fallar: {optional_enum_value(delivery.status)}",
        )

    # Validar que la causa sea un ENUM válido
    try:
        failure_cause = DeliveryFailureCause(body.failure_cause)
    except ValueError:
        valid_causes = [cause.value for cause in DeliveryFailureCause]
        raise HTTPException(
            status_code=400,
            detail=f"Causa de falla inválida. Debe ser una de: {', '.join(valid_causes)}",
        )

    # Delegar toda la lógica de fallo (incluyendo bonos) al servicio
    # El servicio ahora valida la causa, verifica si es bonificable y usa el setting dinámico de la BD
    delivery = await delivery_service.fail_delivery(
        db=db,
        delivery_id=delivery.id,
        failure_cause_enum_value=failure_cause.value,
        failed_by=current_user.id,
        issue_description=body.issue_description,
    )

    await db.refresh(delivery, attribute_names=["rider", "order"])
    if delivery.rider:
        await db.refresh(delivery.rider, attribute_names=["user"])

    r_alias = aliased(Rider)
    u_alias = aliased(User)
    o_alias = aliased(Order)
    final_stmt = (
        select(Delivery, r_alias, u_alias, o_alias)
        .outerjoin(r_alias, Delivery.rider_id == r_alias.id)
        .outerjoin(u_alias, r_alias.user_id == u_alias.id)
        .outerjoin(o_alias, Delivery.order_id == o_alias.id)
        .where(Delivery.id == delivery.id)
    )
    res = await db.execute(final_stmt)
    record = res.first()
    if record is None:
        raise HTTPException(status_code=404, detail="Entrega no encontrada")
    d_row, r_row, u_row, o_row = record

    # Serializar respuesta
    response_data = _serialize_delivery(d_row, r_row, u_row, o_row)
    # Nota: El servicio ya registró el bono internamente si aplicaba.
    # Podríamos agregar un campo informativo si el servicio lo retornara, pero por ahora
    # nos basamos en los logs del servicio.
    response_data["failure_cause"] = failure_cause.value
    response_data["is_bonificable"] = failure_cause.is_bonificable

    return response_data


@router.patch("/{delivery_id}/location")
async def update_location(
    delivery_id: str,
    body: DeliveryStart,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Actualiza la ubicación GPS de una entrega en curso."""
    ensure_operation_role(current_user, write=True)
    delivery = await lock_delivery_transition(
        db, _parse_uuid(delivery_id, "delivery_id"), actor_id=current_user.id
    )

    await ensure_rider_resource_access(db, current_user, delivery.rider_id, write=True)

    if delivery.status not in [
        DeliveryStatus.INICIADA,
        DeliveryStatus.EN_PICKUP,
        DeliveryStatus.EN_ROUTE,
        DeliveryStatus.EN_DESTINO,
    ]:
        raise HTTPException(status_code=400, detail="La entrega no está en curso")

    lat = body.lat if body.lat is not None else body.latitude
    lng = body.lng if body.lng is not None else body.longitude

    if lat is not None and lng is not None:
        delivery.current_latitude = lat
        delivery.current_longitude = lng
        delivery.last_location_update = datetime.now(timezone.utc)

        if delivery.rider_id:
            rider_stmt = select(Rider).where(Rider.id == delivery.rider_id)
            rider_res = await db.execute(rider_stmt)
            rider = rider_res.scalar_one_or_none()
            if rider:
                rider.last_lat = lat
                rider.last_lng = lng
                rider.last_location_at = datetime.now(timezone.utc)

        await db.commit()

        return {
            "status": "success",
            "message": "Ubicación actualizada",
            "lat": lat,
            "lng": lng,
        }

    raise HTTPException(status_code=400, detail="Latitud y longitud son requeridas")


@router.get("/navigation/previous")
async def get_previous_view(current_user: User = Depends(get_current_user)):
    """Endpoint auxiliar para el botón 'Volver' del frontend."""
    routes = {
        UserRole.SUPERADMIN: "/manager/dashboard",
        UserRole.GERENTE: "/manager/dashboard",
        UserRole.OPERADOR: "/manager/dispatch",
        UserRole.REPARTIDOR: "/rider/dashboard",
        UserRole.CLIENTE: "/client/orders",
    }

    if current_user.role is None:
        raise HTTPException(status_code=403, detail="Rol operativo no disponible")
    target_route = routes.get(current_user.role, "/manager/dashboard")

    return {"redirect_to": target_route, "label": "Volver al Panel Principal"}


@router.patch("/{delivery_id}/status")
async def update_delivery_status(
    delivery_id: str,
    body: DeliveryStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Endpoint unificado para que el repartidor actualice el estado de su entrega.
    Permite transiciones: ASIGNADO→RECOLECTADO→EN_RUTA→ENTREGADO/FALLIDO
    Incluye lógica de FASE 3 para cálculo de bonos con multiplicador de zona y Tier.
    """
    # 1. Obtener la entrega
    ensure_operation_role(current_user, write=True)
    delivery = await lock_delivery_transition(
        db, _parse_uuid(delivery_id, "delivery_id"), actor_id=current_user.id
    )

    # 2. Validar permisos
    await ensure_rider_resource_access(db, current_user, delivery.rider_id, write=True)

    # 3. Mapeo de estados
    status_mapping = {
        "EN_PICKUP": DeliveryStatus.EN_PICKUP,
        "EN_ROUTE": DeliveryStatus.EN_ROUTE,
        "EN_DESTINO": DeliveryStatus.EN_DESTINO,
        "COMPLETADA": DeliveryStatus.COMPLETADA,
        "FALLIDA": DeliveryStatus.FALLIDA,
    }

    new_status = status_mapping.get(body.status.upper())
    if not new_status:
        raise HTTPException(status_code=400, detail=f"Estado inválido: {body.status}")

    # 4. Validar transiciones permitidas
    allowed_transitions = {
        DeliveryStatus.INICIADA: [
            DeliveryStatus.EN_PICKUP,
            DeliveryStatus.EN_ROUTE,
            DeliveryStatus.FALLIDA,
        ],
        DeliveryStatus.EN_PICKUP: [DeliveryStatus.EN_ROUTE, DeliveryStatus.FALLIDA],
        DeliveryStatus.EN_ROUTE: [
            DeliveryStatus.EN_DESTINO,
            DeliveryStatus.COMPLETADA,
            DeliveryStatus.FALLIDA,
        ],
        DeliveryStatus.EN_DESTINO: [DeliveryStatus.COMPLETADA, DeliveryStatus.FALLIDA],
    }

    current_status = delivery.status
    ensure_delivery_not_terminal(delivery)
    if current_status not in allowed_transitions:
        raise HTTPException(status_code=400, detail="La entrega no está en curso")
    if new_status not in allowed_transitions[current_status]:
        raise HTTPException(
            status_code=400,
            detail=f"No se puede cambiar de {current_status.value} a {new_status.value}. Transiciones validas: {[s.value for s in allowed_transitions[current_status]]}",
        )

    # CORRECCIÓN CRÍTICA: Usar fecha naive para compatibilidad con PostgreSQL TIMESTAMP WITHOUT TIME ZONE
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    # --- Lógica por Estado ---

    if new_status == DeliveryStatus.EN_PICKUP:
        delivery.status = DeliveryStatus.EN_PICKUP
        delivery.arrived_pickup_at = now

        order_result = await db.execute(
            select(Order).where(Order.id == delivery.order_id)
        )
        order = order_result.scalar_one_or_none()
        if order:
            order.status = OrderStatus.RECOLECTADO
            order.picked_up_at = now

    elif new_status == DeliveryStatus.EN_ROUTE:
        delivery.status = DeliveryStatus.EN_ROUTE
        delivery.left_pickup_at = now
        if body.lat is not None and body.lng is not None:
            delivery.current_latitude = body.lat
            delivery.current_longitude = body.lng

        order_result = await db.execute(
            select(Order).where(Order.id == delivery.order_id)
        )
        order = order_result.scalar_one_or_none()
        if order:
            order.status = OrderStatus.EN_RUTA

    elif new_status == DeliveryStatus.EN_DESTINO:
        delivery.status = DeliveryStatus.EN_DESTINO
        delivery.arrived_delivery_at = now

        order_result = await db.execute(
            select(Order).where(Order.id == delivery.order_id)
        )
        order = order_result.scalar_one_or_none()
        if order:
            order.status = OrderStatus.EN_RUTA

    elif new_status == DeliveryStatus.COMPLETADA:
        # Validación OTP
        validate_delivery_otp(delivery, body.otp_code)
        await ensure_new_bonus_snapshot(db, delivery, success=True)

        delivery.status = DeliveryStatus.COMPLETADA
        delivery.completed_at = now
        delivery.proof_notes = body.notes
        delivery.customer_name_received = body.customer_name_received
        if body.lat is not None and body.lng is not None:
            delivery.current_latitude = body.lat
            delivery.current_longitude = body.lng

        # Cálculo SLA
        if delivery.started_at:
            start_time = delivery.started_at
            if start_time.tzinfo is not None:
                start_time = start_time.replace(tzinfo=None)

            elapsed_minutes = max(0, int((now - start_time).total_seconds() / 60))
            delivery.sla_actual_minutes = elapsed_minutes
            if delivery.sla_expected_minutes is not None:
                delivery.sla_compliant = (
                    elapsed_minutes <= delivery.sla_expected_minutes
                )

        order_result = await db.execute(
            select(Order).where(Order.id == delivery.order_id)
        )
        order = order_result.scalar_one_or_none()
        if order:
            order.status = OrderStatus.ENTREGADO
            order.delivered_at = now

        # ✅ CÁLCULO DE BONO COMPLETO (BASE × ZONA × TIER)
        idempotency_key = f"pago_entrega_{delivery.order_id}"
        financial_result = await db.execute(
            select(Financial).where(Financial.idempotency_key == idempotency_key)
        )
        existing_financial = financial_result.scalar_one_or_none()

        if existing_financial is not None:
            validate_bonus_receipt(
                existing_financial,
                delivery.rider_id,
                delivery.order_id,
                TransactionType.PAGO_ENTREGA,
            )

        if not existing_financial and delivery.rider_id:
            # 1. Obtener bono base de configuración
            from app.services.bonus_base_settings import load_bonus_bases

            bonus_value = (await load_bonus_bases(db, ["rider_delivery_bonus"])).get(
                "rider_delivery_bonus"
            )

            base_payment = bonus_component(
                bonus_value if bonus_value is not None else 0
            )
            delivery.bonus_config_warning_snapshot = (
                "rider_delivery_bonus no configurado; bono congelado en cero"
                if bonus_value is None
                else None
            )

            # 2. ⚠️ CORRECCIÓN CRÍTICA: Obtener Rider directamente por su ID (no por user_id)
            # Antes usábamos _get_rider_for_user(db, delivery.rider_id) lo cual fallaba porque
            # esa función busca por user_id, no por rider_id.
            rider_query = await db.execute(
                select(Rider)
                .where(Rider.id == delivery.rider_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            rider_obj = rider_query.scalar_one_or_none()

            # 4. Calcular Multiplicador de Tier (NIVEL)
            from app.models.rider import RiderTier

            TIER_MULTIPLIERS = {
                RiderTier.BRONCE: Decimal("1.00"),
                RiderTier.PLATA: Decimal("1.05"),
                RiderTier.ORO: Decimal("1.10"),
                RiderTier.PLATINO: Decimal("1.15"),
            }

            # Ahora rider_obj tendrá el tier correcto porque la consulta es correcta
            rider_tier = (
                rider_obj.tier if rider_obj and rider_obj.tier else RiderTier.BRONCE
            )
            tier_multiplier = TIER_MULTIPLIERS.get(rider_tier, Decimal("1.00"))

            from app.services.zone_bonus_factors import (
                resolve_factor,
                calculated_with_factor,
            )

            zone_multiplier, factor_snapshot = await resolve_factor(
                db, rider_obj.zone_id if rider_obj else None, tier_multiplier
            )
            final_payment = calculated_with_factor(
                base_payment,
                zone_multiplier,
                tier_multiplier,
                precise=factor_snapshot["basis"] == "declared_exact",
            )
            delivery.locked_bonus_factors = factor_snapshot

            # 6. PERSISTIR EN LOCKED_BONUS_AMOUNT Y CAMPOS DE DESGLOSE (FASE 5)
            delivery.locked_bonus_currency = "USD"
            delivery.locked_bonus_amount = money(final_payment)
            delivery.locked_bonus_type = LockedBonusType.SUCCESS
            delivery.bonus_snapshot_date = now
            # Campos para desglose visual en frontend
            delivery.locked_bonus_base = money(base_payment)
            delivery.locked_bonus_zone_multiplier = money(zone_multiplier)
            delivery.locked_bonus_tier_multiplier = money(tier_multiplier)
            delivery.locked_bonus_tier_level = (
                rider_tier.value
                if rider_tier and hasattr(rider_tier, "value")
                else str(rider_tier) if rider_tier else "BRONCE"
            )

            # 7. Crear registro financiero
            if final_payment > 0:
                await FinancialService(db).create_ledger_entry(
                    rider_id=delivery.rider_id,
                    amount=final_payment,
                    transaction_type=TransactionType.PAGO_ENTREGA,
                    description=f"Pago por entrega (Orden {order.external_id if order else delivery.order_id}) - Zona: {zone_multiplier}x, Tier: {tier_multiplier}x",
                    reference_id=str(order.id) if order else str(delivery.order_id),
                    source_type="delivery",
                    source_id=str(delivery.id),
                    idempotency_key=idempotency_key,
                    status=PaymentStatus.PROCESADO,
                    commit=False,
                )

            # LOG DE DEPURACIÓN CRÍTICO
            logger.info(
                f"[BONUS_CALC] Base: ${base_payment}, Zona: {zone_multiplier}x, Tier ({rider_tier}): {tier_multiplier}x, Final: ${final_payment}"
            )
            print(
                f"[BONUS_CALC] Base: ${base_payment}, Zona: {zone_multiplier}x, Tier ({rider_tier}): {tier_multiplier}x, Final: ${final_payment}",
                flush=True,
            )

        from app.services.delivery_notifications import enqueue_completion_notice

        await enqueue_completion_notice(db, order, delivery, source="delivery_status")

    elif new_status == DeliveryStatus.FALLIDA:
        from app.services.delivery_ledger import ensure_failure_parent_active

        await ensure_failure_parent_active(db, delivery)
        await ensure_new_bonus_snapshot(db, delivery, success=False)
        # Validar causa de fallo
        failure_cause = None
        is_bonificable = False

        if body.issue_type:
            try:
                failure_cause = DeliveryFailureCause(body.issue_type)
                is_bonificable = failure_cause.is_bonificable
            except ValueError:
                analysis = DeliveryIssueAnalyzer.analyze(body.issue_description)
                is_bonificable = analysis["is_external_fault"]

        if not body.issue_type and not body.issue_description:
            raise HTTPException(
                status_code=400, detail="El motivo del fallo o descripción es requerido"
            )

        delivery.status = DeliveryStatus.FALLIDA
        delivery.has_issues = True
        if failure_cause:
            delivery.failure_cause = failure_cause
        delivery.issue_type = body.issue_type if body.issue_type else "OTRO"
        delivery.issue_description = body.issue_description or ""
        delivery.issue_analysis_result = f"Causa: {failure_cause.value if failure_cause else 'Análisis texto'}. Bonificable: {is_bonificable}"

        order_result = await db.execute(
            select(Order).where(Order.id == delivery.order_id)
        )
        order = order_result.scalar_one_or_none()
        if order:
            order.status = OrderStatus.FALLIDO
            order.failure_reason = body.issue_type if body.issue_type else "OTRO"
            order.failure_notes = body.issue_description or ""

        # FASE 2: Registro financiero por intento fallido si corresponde
        bonus_applied = False
        bonus_amount = Decimal("0.00")

        if delivery.rider_id and is_bonificable:
            idempotency_key = f"pago_fallido_{delivery.order_id}"
            financial_result = await db.execute(
                select(Financial).where(Financial.idempotency_key == idempotency_key)
            )
            existing_financial = financial_result.scalar_one_or_none()

            if existing_financial is not None:
                validate_bonus_receipt(
                    existing_financial,
                    delivery.rider_id,
                    delivery.order_id,
                    TransactionType.PAGO_INTENTO_FALLIDO,
                )
                bonus_applied = True
                bonus_amount = existing_financial.amount

            if not existing_financial:
                from app.services.bonus_base_settings import load_bonus_bases

                bonus_value = (
                    await load_bonus_bases(db, ["rider_failed_attempt_bonus"])
                ).get("rider_failed_attempt_bonus")

                from app.services.zone_bonus_factors import configured_rider_bonus

                raw_base = bonus_component(
                    bonus_value if bonus_value is not None else 0
                )
                declared = await configured_rider_bonus(db, delivery.rider_id, raw_base)
                failed_payment, factor_snapshot = (
                    declared
                    if declared is not None
                    else (calculated_bonus(raw_base), None)
                )
                delivery.locked_bonus_factors = factor_snapshot
                delivery.locked_bonus_currency = "USD"
                delivery.locked_bonus_amount = failed_payment
                delivery.locked_bonus_type = LockedBonusType.FAILED_ATTEMPT
                delivery.bonus_snapshot_date = now
                delivery.bonus_config_warning_snapshot = (
                    "rider_failed_attempt_bonus no configurado; bono congelado en cero"
                    if bonus_value is None
                    else None
                )
                if failed_payment > 0:
                    await FinancialService(db).create_ledger_entry(
                        rider_id=delivery.rider_id,
                        amount=failed_payment,
                        transaction_type=TransactionType.PAGO_INTENTO_FALLIDO,
                        description=f"Pago por intento fallido (orden {order.external_id if order else delivery.order_id}) - Motivo: {failure_cause.value if failure_cause else body.issue_type}",
                        reference_id=str(delivery.order_id),
                        source_type="delivery_failed",
                        source_id=str(delivery.id),
                        idempotency_key=idempotency_key,
                        status=PaymentStatus.PROCESADO,
                        commit=False,
                    )
                    bonus_applied = True
                    bonus_amount = failed_payment
                if failed_payment > 0:
                    logger.info(
                        f"Registro financiero creado para entrega fallida {delivery.id} - Bono: {failed_payment}"
                    )

    if new_status == DeliveryStatus.FALLIDA:
        from app.services.delivery_notifications import enqueue_failure_notice

        await enqueue_failure_notice(db, order, delivery, source="delivery_status")

    # Commit final
    await db.flush()
    await db.commit()

    # ── FASE 10: Facturación electrónica + split de ingresos (post-commit,
    # fire-and-forget). Un fallo fiscal NUNCA revierte la entrega ya commiteada.
    if new_status == DeliveryStatus.COMPLETADA and delivery.order_id:
        try:
            from app.services.invoicing_engine import issue_invoice_for_order_safe
            from app.services.split_payment_service import settle_order_safe

            asyncio.create_task(issue_invoice_for_order_safe(delivery.order_id))
            asyncio.create_task(settle_order_safe(delivery.order_id))
        except Exception:
            logger.exception("Hook Fase 10 (factura/split) no pudo programarse")

    # Recargar datos para la respuesta
    await db.refresh(delivery, attribute_names=["rider", "order"])
    if delivery.rider:
        await db.refresh(delivery.rider, attribute_names=["user"])

    r_alias = aliased(Rider)
    u_alias = aliased(User)
    o_alias = aliased(Order)
    final_stmt = (
        select(Delivery, r_alias, u_alias, o_alias)
        .outerjoin(r_alias, Delivery.rider_id == r_alias.id)
        .outerjoin(u_alias, r_alias.user_id == u_alias.id)
        .outerjoin(o_alias, Delivery.order_id == o_alias.id)
        .where(Delivery.id == delivery.id)
    )
    res = await db.execute(final_stmt)
    record = res.first()
    if record is None:
        raise HTTPException(status_code=404, detail="Entrega no encontrada")
    d_row, r_row, u_row, o_row = record

    # Serializar respuesta
    response_data = _serialize_delivery(d_row, r_row, u_row, o_row)
    if new_status == DeliveryStatus.FALLIDA:
        response_data["bonus_applied"] = bonus_applied
        response_data["bonus_amount"] = float(bonus_amount) if bonus_applied else 0.0
        # Nota: 'analysis' solo existe si entró en el bloque except de arriba, manejamos con cuidado
        if "analysis" in locals():
            response_data["issue_analysis"] = analysis

    return response_data
