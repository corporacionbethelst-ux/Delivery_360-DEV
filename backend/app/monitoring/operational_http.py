"""Bounded process telemetry for the three agreed rider endpoints.

No identities, URL parameters, credentials, bodies or external IO are retained.
Server-side durations are not the client's whole-run capacity evidence.
"""

import asyncio
import math
import re
import threading
import time

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.operational_http_contract import BUCKETS, ENDPOINTS, OUTCOMES

_UUID = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
_RIDER = re.compile(r"/api/v1/riders/" + _UUID + r"/heartbeat")
_TELEMETRY = re.compile(r"/api/v1/telemetry/riders/" + _UUID + r"/heartbeat")


def selected_endpoint(scope: Scope) -> str | None:
    if scope.get("type") != "http":
        return None
    path = scope.get("path", "")
    if not isinstance(path, str) or len(path) > 160:
        return None
    method = scope.get("method")
    if method == "GET":
        if path == "/api/v1/riders/me":
            return "profile"
        if path == "/api/v1/orders/my/page":
            return "owned_orders"
    if method == "PATCH" and _RIDER.fullmatch(path):
        return "heartbeat"
    if method == "POST" and _TELEMETRY.fullmatch(path):
        return "heartbeat"
    return None


class OperationalHTTPMetrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.lock = threading.Lock()
        self.requests = Counter(
            "delivery360_operational_http_requests",
            "Selected HTTP requests by fixed endpoint and completion outcome",
            ("endpoint", "outcome"),
            registry=self.registry,
        )
        self.duration = Histogram(
            "delivery360_operational_http_duration_seconds",
            "ASGI duration through final body or failure; not client latency",
            ("endpoint", "outcome"),
            buckets=BUCKETS,
            registry=self.registry,
        )
        self.failures = Counter(
            "delivery360_operational_http_observation_failures",
            "Telemetry observations unavailable without changing business responses",
            registry=self.registry,
        )
        for endpoint in ENDPOINTS:
            for outcome in OUTCOMES:
                self.requests.labels(endpoint, outcome)
                self.duration.labels(endpoint, outcome)

    def observe(self, endpoint: str, outcome: str, seconds: float) -> None:
        if (
            endpoint not in ENDPOINTS
            or outcome not in OUTCOMES
            or type(seconds) not in (int, float)
            or not math.isfinite(seconds)
            or seconds < 0
        ):
            raise ValueError("Invalid operational observation")
        with self.lock:
            self.requests.labels(endpoint, outcome).inc()
            self.duration.labels(endpoint, outcome).observe(seconds)

    def render(self) -> bytes:
        with self.lock:
            return generate_latest(self.registry)


operational_http_metrics = OperationalHTTPMetrics()


class OperationalHTTPMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        observer: OperationalHTTPMetrics = operational_http_metrics,
    ) -> None:
        self.app = app
        self.observer = observer
        self.clock = time.perf_counter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        endpoint = selected_endpoint(scope)
        if endpoint is None:
            await self.app(scope, receive, send)
            return
        started = self.clock()
        status = 0
        completed_at: float | None = None
        send_failed = False
        outcome = "interrupted"

        async def observed_send(message: Message) -> None:
            nonlocal status, completed_at, send_failed
            if message["type"] == "http.response.start":
                status = message["status"]
            try:
                await send(message)
            except BaseException:
                send_failed = True
                raise
            if message["type"] == "http.response.body" and not message.get(
                "more_body", False
            ):
                completed_at = self.clock()

        try:
            await self.app(scope, receive, observed_send)
        except asyncio.CancelledError:
            outcome = "interrupted"
            raise
        except BaseException:
            outcome = "interrupted" if send_failed else "server_error"
            raise
        finally:
            try:
                if completed_at is not None:
                    if 200 <= status < 300:
                        outcome = "success"
                    elif 300 <= status < 400:
                        outcome = "redirect"
                    elif 400 <= status < 500:
                        outcome = "client_error"
                    elif 500 <= status < 600:
                        outcome = "server_error"
                ended = completed_at if completed_at is not None else self.clock()
                self.observer.observe(endpoint, outcome, ended - started)
            except Exception:
                # Monitoring must not change the response or mask its exception.
                try:
                    self.observer.failures.inc()
                except Exception:
                    pass
