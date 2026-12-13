"""Prometheus observes bounded local state without labels, mutation or quota use."""

import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from prometheus_client import REGISTRY
from prometheus_client.parser import text_string_to_metric_families

from app.core import rate_limiter as core
from app.core.rate_limiter import RateLimiter
from app.monitoring import metrics as api
from app.middleware.rate_limit_middleware import RateLimitMiddleware


@pytest.fixture
def observed(monkeypatch):
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(core, "time", SimpleNamespace(time=lambda: clock.now))
    limiter = RateLimiter(
        max_local_buckets=4, max_local_events=8, max_identifier_length=128
    )
    monkeypatch.setattr(api, "rate_limiter", limiter)
    return limiter, clock


def samples(body):
    return {
        s.name: (s.value, s.labels)
        for f in text_string_to_metric_families(body.decode())
        for s in f.samples
        if s.name.startswith("delivery360_rate_limiter_local_")
    }


def test_snapshot_is_a_copy_and_does_not_advance_or_charge_history(observed):
    limiter, clock = observed
    assert limiter.is_allowed("private-principal", 2, 60, "token_bucket")[0]
    before = limiter.local_storage_status()
    copy = limiter.local_storage_status()
    copy["retained_budgets"] = 999
    clock.now += 1000
    for _ in range(100):
        assert limiter.local_storage_status() == before
    assert "private-principal" not in json.dumps(before)


def test_metrics_report_the_snapshot_with_fixed_cardinality_and_no_identity(observed):
    limiter, _ = observed
    for strategy in ["fixed_window", "sliding_window", "token_bucket"]:
        assert limiter.is_allowed("private-principal", 2, 60, strategy)[0]
    snapshot = limiter.local_storage_status()
    body = api.local_rate_metrics()
    values = samples(body)
    assert len(values) == 7
    for key, value in snapshot.items():
        assert values["delivery360_rate_limiter_local_" + key] == (float(value), {})
    assert b"private-principal" not in body and b"JWT" not in body
    assert limiter.local_storage_status() == snapshot


def test_repeated_metrics_do_not_register_global_collectors_or_grow_budget(observed):
    limiter, _ = observed
    before_names = set(REGISTRY._names_to_collectors)
    before = limiter.local_storage_status()
    for _ in range(100):
        assert len(samples(api.local_rate_metrics())) == 7
    assert (
        set(REGISTRY._names_to_collectors) == before_names
        and limiter.local_storage_status() == before
    )


def test_snapshot_tracks_memory_retained_until_the_next_admission(observed):
    limiter, clock = observed
    assert limiter.is_allowed("old", 1, 60, "token_bucket")[0]
    clock.now += 60
    assert (
        samples(api.local_rate_metrics())[
            "delivery360_rate_limiter_local_retained_budgets"
        ][0]
        == 1
    )
    assert limiter.is_allowed("new", 1, 60, "token_bucket")[0]
    assert limiter.local_storage_status()["retained_budgets"] == 1


def test_concurrent_metrics_and_admissions_keep_consistent_aggregate_snapshots(
    observed,
):
    limiter, _ = observed

    def act(i):
        if i % 2:
            limiter.is_allowed(str(i), 1, 60, "token_bucket")
        values = samples(api.local_rate_metrics())
        n = values["delivery360_rate_limiter_local_retained_budgets"][0]
        assert n == values["delivery360_rate_limiter_local_retained_timers"][0]
        assert (
            values["delivery360_rate_limiter_local_retained_token_budgets"][0] <= n <= 4
        )

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(act, range(128)))


@pytest.mark.asyncio
async def test_metrics_route_keeps_existing_format_and_remains_read_only(observed):
    limiter, _ = observed
    assert limiter.is_allowed("private-principal", 1, 60, "token_bucket")[0]
    app = FastAPI()
    app.include_router(api.metrics_router, prefix="/metrics")
    app.add_middleware(RateLimitMiddleware)
    before = limiter.local_storage_status()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        for _ in range(3):
            response = await client.get("/metrics")
            assert (
                response.status_code == 200
                and "text/plain" in response.headers["content-type"]
            )
            assert (
                len(samples(response.content)) == 7
                and b"python_info" in response.content
            )
            assert b"private-principal" not in response.content
    assert limiter.local_storage_status() == before
