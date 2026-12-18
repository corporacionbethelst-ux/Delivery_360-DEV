"""Unlabeled process gauges for owned Redis budget lifecycle, never Redis IO."""

from prometheus_client import CollectorRegistry, Gauge, generate_latest

from app.core.rate_limiter import RateLimiter


def redis_rate_metrics(limiter: RateLimiter) -> bytes:
    snapshot = limiter.redis_storage_status()
    registry = CollectorRegistry()
    descriptions = {
        "present": "Captured Redis owner present in this process",
        "pending": "Existing Redis budget reservations in this process",
        "capacity": "Reservation capacity of the captured Redis owner",
        "retired": "Captured Redis owner retired from admission",
        "close_started": "Captured synchronous owner claimed client close",
        "close_completed": "Captured synchronous client close returned successfully",
        "close_failed": "Captured synchronous client close raised an exception",
    }
    for backend in ("async", "sync"):
        fields = ["present", "pending", "capacity", "retired"]
        if backend == "sync":
            fields += ["close_started", "close_completed", "close_failed"]
        for field in fields:
            gauge = Gauge(
                "delivery360_rate_limiter_redis_" + backend + "_" + field,
                descriptions[field],
                registry=registry,
            )
            gauge.set(snapshot[backend + "_" + field])
    return generate_latest(registry)
