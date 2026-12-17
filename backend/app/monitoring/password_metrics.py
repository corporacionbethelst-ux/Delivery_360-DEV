"""Fixed, unlabeled process metrics for the existing password CPU work pool."""

from collections.abc import Iterable

from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily
from prometheus_client.metrics_core import Metric
from prometheus_client.registry import Collector

from app.core import password_work as work


class _PasswordSnapshot(Collector):
    def __init__(self, snapshot: dict[str, int]) -> None:
        self.snapshot = snapshot

    def collect(self) -> Iterable[Metric]:
        for field, description in (
            ("capacity", "Configured password CPU reservations in this process"),
            ("reserved", "Password CPU reservations including queued work"),
            ("running", "Password functions currently executing in worker threads"),
            ("queued", "Password reservations waiting for a worker thread"),
        ):
            yield GaugeMetricFamily(
                "delivery360_password_work_" + field,
                description,
                value=self.snapshot[field],
            )
        for field, description in (
            ("admitted", "Password CPU reservations admitted since process start"),
            ("rejected", "Password CPU admissions rejected because capacity was full"),
            ("completed", "Password functions that exited including exceptions"),
            ("failed", "Password functions that exited with an exception"),
            ("withdrawn", "Password reservations released before function invocation"),
        ):
            yield CounterMetricFamily(
                "delivery360_password_work_" + field,
                description,
                value=self.snapshot[field],
            )


def password_work_metrics() -> bytes:
    """No clocks, labels, work admission, IO or global collector registration."""
    snapshot = work.password_work.metrics_snapshot()
    registry = CollectorRegistry()
    registry.register(_PasswordSnapshot(snapshot))
    return generate_latest(registry)
