"""Prometheus metrics endpoint"""

from fastapi import APIRouter, Response
from prometheus_client import (
    CollectorRegistry,
    Gauge,
    generate_latest,
    CONTENT_TYPE_LATEST,
)

from app.core.rate_limiter import rate_limiter
from app.monitoring.password_metrics import password_work_metrics
from app.monitoring.operational_http import operational_http_metrics
from app.monitoring.redis_rate_metrics import redis_rate_metrics

metrics_router = APIRouter()


def local_rate_metrics() -> bytes:
    """Per-process aggregates only; no identity, address, JWT or policy labels."""
    registry = CollectorRegistry()
    snapshot = rate_limiter.local_storage_status()
    descriptions = {
        "retained_budgets": "Rate budgets retained in this process until local admission cleanup",
        "retained_events": "Sliding-window events retained in this process",
        "retained_timers": "Expiration timers retained in this process",
        "retained_token_budgets": "Token budgets retained in this process",
        "bucket_capacity": "Configured local budget capacity per process",
        "event_capacity": "Configured local sliding event capacity per process",
        "identifier_length_capacity": "Configured maximum local identity length",
    }
    for field, description in descriptions.items():
        gauge = Gauge(
            "delivery360_rate_limiter_local_" + field, description, registry=registry
        )
        gauge.set(snapshot[field])
    return generate_latest(registry)


@metrics_router.get("", tags=["Metrics"])
async def metrics():
    """Expose Prometheus metrics"""
    return Response(
        content=(
            generate_latest()
            + local_rate_metrics()
            + password_work_metrics()
            + redis_rate_metrics(rate_limiter)
            + operational_http_metrics.render()
        ),
        media_type=CONTENT_TYPE_LATEST,
        headers={"Cache-Control": "no-store"},
    )
