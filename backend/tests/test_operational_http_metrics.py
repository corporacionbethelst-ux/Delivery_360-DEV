"""Completed HTTP timing, bounded labels and failure-safe process observations."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from prometheus_client.parser import text_string_to_metric_families

from app.monitoring import metrics as exporter
from app.monitoring.operational_http import (
    BUCKETS,
    ENDPOINTS,
    OUTCOMES,
    OperationalHTTPMetrics,
    OperationalHTTPMiddleware,
    selected_endpoint,
)

RIDER = "00000000-0000-4000-8000-000000000001"
PROFILE = "/api/v1/riders/me"


def scope(path=PROFILE, method="GET"):
    return {
        "type": "http",
        "path": path,
        "method": method,
        "query_string": b"token=PRIVATE_QUERY",
        "headers": [(b"authorization", b"Bearer PRIVATE_JWT")],
    }


async def receive():
    return {"type": "http.request", "body": b"PRIVATE_BODY"}


def values(metrics, name, endpoint="profile", outcome="success"):
    return [
        sample.value
        for family in text_string_to_metric_families(metrics.render().decode())
        for sample in family.samples
        if sample.name == name
        and sample.labels.get("endpoint") == endpoint
        and sample.labels.get("outcome") == outcome
    ]


async def exercise(status=200, duration=1.25):
    metrics = OperationalHTTPMetrics()
    sent = []

    async def app(original_scope, original_receive, send):
        assert original_scope["query_string"] == b"token=PRIVATE_QUERY"
        assert original_receive is receive
        await send(
            {"type": "http.response.start", "status": status, "headers": []},
        )
        await send(
            {"type": "http.response.body", "body": b"PRIVATE", "more_body": True},
        )
        await send({"type": "http.response.body", "body": b"DONE"})

    async def send(message):
        sent.append(message)

    middleware = OperationalHTTPMiddleware(app, metrics)
    times = iter([10.0, 10.0 + duration])
    middleware.clock = lambda: next(times)
    await middleware(scope(), receive, send)
    return metrics, sent


@pytest.mark.parametrize(
    "path,method,endpoint",
    [
        (PROFILE, "GET", "profile"),
        ("/api/v1/orders/my/page", "GET", "owned_orders"),
        (f"/api/v1/riders/{RIDER}/heartbeat", "PATCH", "heartbeat"),
        (f"/api/v1/telemetry/riders/{RIDER}/heartbeat", "POST", "heartbeat"),
    ],
)
def test_exact_endpoint_selection_never_retains_route_parameters(
    path, method, endpoint
):
    assert selected_endpoint(scope(path, method)) == endpoint


@pytest.mark.parametrize(
    "path,method",
    [
        ("/metrics", "GET"),
        ("/health/ready", "GET"),
        ("/api/v1/riders/me/documents", "GET"),
        ("/api/v1/orders/my/page", "POST"),
        (PROFILE, "PUT"),
        (f"/api/v1/riders/{RIDER}/heartbeat", "GET"),
        ("/api/v1/riders/PRIVATE_ID/heartbeat", "PATCH"),
        ("/" + "a" * 1000, "GET"),
    ],
)
def test_unrelated_routes_and_methods_allocate_no_series(path, method):
    assert selected_endpoint(scope(path, method)) is None


@pytest.mark.parametrize(
    "status,outcome",
    [
        (200, "success"),
        (201, "success"),
        (307, "redirect"),
        (401, "client_error"),
        (429, "client_error"),
        (500, "server_error"),
    ],
)
async def test_full_stream_is_observed_once_with_the_actual_outcome(status, outcome):
    metrics, sent = await exercise(status)
    assert [message["type"] for message in sent] == [
        "http.response.start",
        "http.response.body",
        "http.response.body",
    ]
    assert values(
        metrics,
        "delivery360_operational_http_requests_total",
        outcome=outcome,
    ) == [1]
    assert values(
        metrics,
        "delivery360_operational_http_duration_seconds_count",
        outcome=outcome,
    ) == [1]
    assert values(
        metrics,
        "delivery360_operational_http_duration_seconds_sum",
        outcome=outcome,
    ) == [1.25]


async def test_slow_success_is_not_counted_in_the_one_second_bucket():
    metrics, _ = await exercise(duration=1.25)
    sample = next(
        sample
        for family in text_string_to_metric_families(metrics.render().decode())
        for sample in family.samples
        if sample.name == "delivery360_operational_http_duration_seconds_bucket"
        and sample.labels
        == {
            "endpoint": "profile",
            "outcome": "success",
            "le": "1.0",
        }
    )
    assert sample.value == 0
    assert 1.0 in BUCKETS


@pytest.mark.parametrize("failure", [RuntimeError, asyncio.CancelledError])
async def test_original_exceptions_are_preserved_and_never_count_as_success(failure):
    metrics = OperationalHTTPMetrics()
    original = failure("PRIVATE_EXCEPTION")

    async def app(_scope, _receive, _send):
        raise original

    async def send(_message):
        pytest.fail("Unexpected response")

    with pytest.raises(failure) as raised:
        await OperationalHTTPMiddleware(app, metrics)(scope(), receive, send)
    assert raised.value is original
    outcome = "interrupted" if failure is asyncio.CancelledError else "server_error"
    assert values(
        metrics,
        "delivery360_operational_http_requests_total",
        outcome=outcome,
    ) == [1]
    assert values(metrics, "delivery360_operational_http_requests_total") == [0]
    assert "PRIVATE_EXCEPTION" not in metrics.render().decode()


async def test_failed_transport_and_incomplete_bodies_are_not_successes():
    for fail_send in (False, True):
        metrics = OperationalHTTPMetrics()

        async def app(_scope, _receive, send):
            await send(
                {"type": "http.response.start", "status": 200, "headers": []},
            )

        async def send(_message):
            if fail_send:
                raise OSError("PRIVATE_TRANSPORT")

        if fail_send:
            with pytest.raises(OSError):
                await OperationalHTTPMiddleware(app, metrics)(scope(), receive, send)
        else:
            await OperationalHTTPMiddleware(app, metrics)(scope(), receive, send)
        assert values(
            metrics,
            "delivery360_operational_http_requests_total",
            outcome="interrupted",
        ) == [1]
        assert values(metrics, "delivery360_operational_http_requests_total") == [0]


async def test_telemetry_failure_cannot_change_a_successful_business_response(
    monkeypatch,
):
    metrics = OperationalHTTPMetrics()

    def broken(*_args):
        raise RuntimeError("PRIVATE_OBSERVER")

    monkeypatch.setattr(metrics, "observe", broken)
    sent = []

    async def app(_scope, _receive, send):
        await send(
            {"type": "http.response.start", "status": 200, "headers": []},
        )
        await send({"type": "http.response.body", "body": b"BUSINESS"})

    async def send(message):
        sent.append(message)

    await OperationalHTTPMiddleware(app, metrics)(scope(), receive, send)
    assert sent[-1]["body"] == b"BUSINESS"
    assert "PRIVATE_OBSERVER" not in metrics.render().decode()


async def test_export_has_fixed_labels_no_private_values_and_no_shared_registry(
    monkeypatch,
):
    metrics, _ = await exercise()
    for endpoint in ENDPOINTS:
        metrics.observe(endpoint, "success", 0.1)
    text = metrics.render().decode()
    for private in ("PRIVATE", RIDER, "authorization", "token=", PROFILE):
        assert private not in text
    labels = [
        sample.labels
        for family in text_string_to_metric_families(text)
        for sample in family.samples
    ]
    assert all(set(label) <= {"endpoint", "outcome", "le"} for label in labels)
    assert all(label.get("endpoint") in ENDPOINTS for label in labels if label)
    assert all(label.get("outcome") in OUTCOMES for label in labels if label)
    assert values(
        OperationalHTTPMetrics(),
        "delivery360_operational_http_requests_total",
    ) == [0]
    monkeypatch.setattr(exporter, "operational_http_metrics", metrics)
    response = await exporter.metrics()
    assert response.headers["cache-control"] == "no-store"
    assert "delivery360_operational_http_duration_seconds" in response.body.decode()


def test_concurrent_recording_and_export_keep_counter_and_histogram_coherent():
    metrics = OperationalHTTPMetrics()

    def record(_):
        metrics.observe("profile", "success", 0.01)
        families = list(text_string_to_metric_families(metrics.render().decode()))
        samples = {
            sample.name: sample.value
            for family in families
            for sample in family.samples
            if sample.labels == {"endpoint": "profile", "outcome": "success"}
        }
        assert (
            samples["delivery360_operational_http_requests_total"]
            == samples["delivery360_operational_http_duration_seconds_count"]
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(record, range(100)))
    assert values(metrics, "delivery360_operational_http_requests_total") == [100]


@pytest.mark.parametrize("value", [True, -1, float("nan"), float("inf")])
def test_invalid_measurements_are_not_clamped_to_a_healthy_value(value):
    metrics = OperationalHTTPMetrics()
    with pytest.raises(ValueError):
        metrics.observe("profile", "success", value)
    assert values(metrics, "delivery360_operational_http_requests_total") == [0]


def test_factory_installs_observation_without_new_http_routes():
    from app.main import create_app

    app = create_app()
    assert any(item.cls is OperationalHTTPMiddleware for item in app.user_middleware)
    assert sum(route.path == "/metrics" for route in app.routes) == 1


def test_real_export_roundtrips_through_the_independent_loopback_parser(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    from scripts.check_operational_http_metrics import parse_metrics

    metrics = OperationalHTTPMetrics()
    for endpoint in ENDPOINTS:
        metrics.observe(endpoint, "success", 0.2)
    report = parse_metrics(metrics.render(), require_observed=True)
    assert report["observations"]["profile"]["success"]["requests"] == 1
    assert report["observations"]["profile"]["success"]["within_one_server_second"] == 1
    assert report["production_capacity_verified"] is False
    assert report["client_latency_verified"] is False


async def test_post_response_background_failure_does_not_retime_a_sent_response():
    metrics = OperationalHTTPMetrics()
    original = RuntimeError("PRIVATE_BACKGROUND")

    async def app(_scope, _receive, send):
        await send(
            {"type": "http.response.start", "status": 200, "headers": []},
        )
        await send({"type": "http.response.body", "body": b"DONE"})
        raise original

    async def send(_message):
        pass

    middleware = OperationalHTTPMiddleware(app, metrics)
    times = iter([10.0, 10.25])
    middleware.clock = lambda: next(times)
    with pytest.raises(RuntimeError) as raised:
        await middleware(scope(), receive, send)
    assert raised.value is original
    assert values(metrics, "delivery360_operational_http_requests_total") == [1]
    assert values(
        metrics,
        "delivery360_operational_http_duration_seconds_sum",
    ) == [0.25]
