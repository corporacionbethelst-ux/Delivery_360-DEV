"""
Delivery360 - Main Application Entry Point
FastAPI application with full configuration
"""

from fastapi import FastAPI, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from contextlib import asynccontextmanager
from app.core.document_files import PublicUploads
from typing import AsyncGenerator
from pathlib import Path
import logging
from app.core.log_redaction import install_log_redaction

from app.core.config import settings
from app.core.database import engine, Base
from app.core.exception_handlers import register_exception_handlers
from app.api.v1 import (
    auth,
    users,
    roles,
    riders,
    orders,
    deliveries,
    shifts,
    productivity,
    financial,
    reconciliation,
    dashboard,
    routes,
    alerts,
    integrations,
    audit,
    settings as settings_router,
    payouts,
    vehicles,
    zones,
    wallet,
    telemetry as telemetry_module,
    tracking as tracking_module,
    notifications as notifications_module,
    fiscal as fiscal_module,
    currency as currency_module,
    customer_collections as customer_collections_module,
    customer_refunds as customer_refunds_module,
    customer_cashbook as customer_cashbook_module,
    financial_requests as financial_requests_module,
)
from app.middleware import RateLimitMiddleware, AuditLogMiddleware
from app.monitoring.health_check import health_router
from app.monitoring.metrics import metrics_router
from app.monitoring.operational_http import OperationalHTTPMiddleware

from geoalchemy2 import load_spatialite_gpkg

logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


install_log_redaction()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Gestor del ciclo de vida de la aplicación (startup/shutdown)."""
    logger.info("Starting Delivery360 API...")

    # FIX FASE 10: se ELIMINO Base.metadata.create_all() del arranque.
    # Motivo: create_all creaba los tipos ENUM de Postgres (countrytaxregime,
    # invoicetype, ...) FUERA del control de Alembic; al ejecutar despues la
    # migracion 20260930_fase10, el CREATE TYPE tolerante colisionaba con el
    # tipo ya existente y abortaba la transaccion (DuplicateObjectError).
    # La fuente de verdad del esquema es EXCLUSIVAMENTE alembic upgrade head.

    # Fase 8: scheduler interno (VRP batch cada 5 min + purga de ubicaciones diaria)
    fase8_scheduler_started = False
    try:
        from app.services.tracking_scheduler import tracking_scheduler

        if settings.TRACKING_SCHEDULER_ENABLED:
            await tracking_scheduler.start()
            fase8_scheduler_started = True
    except Exception as exc:  # noqa: BLE001 - no bloquear el arranque de la API
        logger.warning("Fase 8 scheduler no pudo iniciarse: %s", exc)

    logger.info("Delivery360 API started successfully")
    from app.core.rate_limiter import rate_limiter

    async with rate_limiter.redis_session(
        settings.RATE_LIMIT_REDIS_ENABLED, settings.REDIS_URL
    ):
        yield

    if fase8_scheduler_started:
        try:
            await tracking_scheduler.shutdown()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Error al apagar el scheduler de Fase 8: %s", exc)

    logger.info("Shutting down Delivery360 API...")
    await engine.dispose()
    logger.info("Database connections closed")


def create_app() -> FastAPI:
    """Factory para crear y configurar la aplicación FastAPI."""

    app = FastAPI(
        title="Delivery360 API",
        description="Sistema completo de gestión de entregas",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    from app.middleware.document_upload_limit import DocumentUploadLimitMiddleware
    from app.middleware.request_body_limit import RequestBodyLimitMiddleware

    app.add_middleware(RequestBodyLimitMiddleware)
    app.add_middleware(DocumentUploadLimitMiddleware)

    # --- SEGURIDAD Y MIDDLEWARES ---
    from app.middleware.cors_middleware import (
        setup_cors_middleware,
        get_security_headers,
    )
    from fastapi.middleware.trustedhost import TrustedHostMiddleware

    # CORS and security headers must also wrap early rate-limit responses.
    app.add_middleware(RateLimitMiddleware)
    setup_cors_middleware(app)

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        for header, value in get_security_headers().items():
            response.headers[header] = value
        return response

    if settings.ENVIRONMENT == "production":
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=[
                "api.delivery360.com",
                "*.delivery360.com",
                "localhost",
                "127.0.0.1",
            ],
        )

    app.add_middleware(AuditLogMiddleware)

    # Configurar middleware de caché para optimización
    from app.middleware.cache_middleware import setup_cache_middleware

    setup_cache_middleware(app)
    app.add_middleware(OperationalHTTPMiddleware)

    register_exception_handlers(app)

    # --- REGISTRO DE ROUTERS ---
    app.include_router(auth.router, prefix="/api/v1", tags=["Auth"])
    # Routers without an internal prefix must be mounted under their resource path.
    # Otherwise their generic /{item_id} routes catch requests like /api/v1/vehicles.
    app.include_router(users.router, prefix="/api/v1/users", tags=["Users"])
    app.include_router(roles.router, prefix="/api/v1", tags=["Roles"])
    app.include_router(riders.router, prefix="/api/v1", tags=["Riders"])
    app.include_router(orders.router, prefix="/api/v1", tags=["Orders"])
    app.include_router(deliveries.router, prefix="/api/v1", tags=["Deliveries"])
    app.include_router(vehicles.router, prefix="/api/v1", tags=["Vehicles"])
    app.include_router(zones.router, prefix="/api/v1", tags=["Zones"])
    app.include_router(shifts.router, prefix="/api/v1/shifts", tags=["Shifts"])
    app.include_router(
        productivity.router, prefix="/api/v1/productivity", tags=["Productivity"]
    )
    app.include_router(financial.router, prefix="/api/v1", tags=["Financial"])
    app.include_router(reconciliation.router, prefix="/api/v1")
    app.include_router(dashboard.router, prefix="/api/v1/dashboard", tags=["Dashboard"])
    app.include_router(routes.router, prefix="/api/v1/routes", tags=["Routes"])
    app.include_router(alerts.router, prefix="/api/v1", tags=["Alerts"])
    app.include_router(
        integrations.router, prefix="/api/v1/integrations", tags=["Integrations"]
    )
    app.include_router(audit.router, prefix="/api/v1/audit", tags=["Audit"])
    app.include_router(settings_router.router, prefix="/api/v1", tags=["Settings"])
    app.include_router(health_router, prefix="/health", tags=["Health"])
    app.include_router(metrics_router, prefix="/metrics", tags=["Metrics"])
    app.include_router(payouts.router, prefix="/api/v1", tags=["Payouts"])
    app.include_router(wallet.router, prefix="/api/v1", tags=["Wallet"])

    # --- FASE 8: MAPAS & TRACKING ---
    app.include_router(
        telemetry_module.router, prefix="/api/v1", tags=["Telemetría (Fase 8)"]
    )
    app.include_router(
        tracking_module.router, prefix="/api/v1", tags=["Tracking (Fase 8)"]
    )

    # WebSocket de tracking: /api/v1/tracking/ws/{channel}?token=<jwt>
    @app.websocket("/api/v1/tracking/ws/{channel}")
    async def tracking_ws(websocket: WebSocket, channel: str):
        await tracking_module.tracking_websocket(websocket, channel)

    # --- FASE 9: NOTIFICACIONES OMNICANAL ---
    app.include_router(
        notifications_module.router, prefix="/api/v1", tags=["Notificaciones (Fase 9)"]
    )

    # WebSocket de notificaciones: /api/v1/notifications/ws?token=<jwt>
    @app.websocket("/api/v1/notifications/ws")
    async def notifications_ws(websocket: WebSocket):
        await notifications_module.notifications_websocket(websocket)

    # --- FASE 10: FACTURACIÓN ELECTRÓNICA & MOTOR FISCAL ---
    app.include_router(
        fiscal_module.router, prefix="/api/v1", tags=["Fiscal (Fase 10)"]
    )

    # --- ARCHIVOS ESTÁTICOS (DOCUMENTOS E IMÁGENES) ---
    uploads_path = Path("uploads")
    uploads_path.mkdir(exist_ok=True)
    app.mount(
        "/uploads", PublicUploads(directory=str(uploads_path.resolve())), name="uploads"
    )
    logger.info(f"Archivos estáticos servidos desde: {uploads_path.absolute()}")

    # --- ENDPOINTS RAÍZ ---
    @app.get("/", tags=["Root"])
    async def root():
        return {
            "success": True,
            "message": "Bienvenido a Delivery360 API",
            "version": "1.0.0",
            "documentation": "/docs",
            "health": "/health/check",
            "metrics": "/metrics",
            "uploads": "/uploads",
        }

    @app.get("/ping", tags=["Root"])
    async def ping():
        return {"success": True, "message": "pong"}

    app.include_router(currency_module.router, prefix="/api/v1", tags=["Currency"])
    app.include_router(customer_collections_module.router, prefix="/api/v1")
    app.include_router(customer_refunds_module.router, prefix="/api/v1")
    app.include_router(customer_cashbook_module.router, prefix="/api/v1")
    app.include_router(financial_requests_module.router, prefix="/api/v1")
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.ENVIRONMENT == "development",
        log_level=settings.LOG_LEVEL.lower(),
    )
