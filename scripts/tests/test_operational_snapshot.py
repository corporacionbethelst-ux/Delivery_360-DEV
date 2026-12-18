"""Read-only operational diagnosis: real loopback transport and honest signals."""

from contextlib import contextmanager, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from threading import Thread
import unittest
from unittest.mock import patch

from scripts import operational_snapshot as check
from scripts.tests.test_password_metrics_probe import body as password_body
from scripts.check_redis_rate_metrics import FIELDS, PREFIX


def metrics(**changes):
    samples = {name: 0 for name in FIELDS}
    samples.update(changes)
    return (
        password_body()
        + (
            "\n".join(
                f"# TYPE {PREFIX}{name} gauge\n{PREFIX}{name} {samples[name]}"
                for name in FIELDS
            )
            + "\n"
        ).encode()
    )


def ready(database=True, redis=True):
    return dict(
        status="ready" if database and redis else "not_ready",
        checks=dict(database=database, redis=redis),
    )


def classify(payload=None, data=None, code=200):
    return check.classify(
        {"status": "alive"},
        code,
        ready() if data is None else data,
        metrics() if payload is None else payload,
    )


@contextmanager
def server(overrides=None):
    records = []
    routes = {
        "/health/live": (200, b'{"status":"alive"}', "application/json", None),
        "/health/ready": (
            200,
            json.dumps(ready()).encode(),
            "application/json",
            "no-store",
        ),
        "/metrics": (200, metrics(), "text/plain; version=0.0.4", "no-store"),
    }
    routes.update(overrides or {})

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            records.append(
                dict(
                    path=self.path,
                    method=self.command,
                    headers=dict(self.headers),
                    body=self.rfile.read(int(self.headers.get("Content-Length", 0))),
                )
            )
            code, body, media, cache = routes[self.path]
            self.send_response(code)
            self.send_header("Content-Type", media)
            if cache is not None:
                self.send_header("Cache-Control", cache)
            if 300 <= code < 400:
                self.send_header("Location", "/metrics")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    service = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=service.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{service.server_port}", records
    finally:
        service.shutdown()
        service.server_close()
        thread.join(timeout=2)


class OperationalSnapshotTests(unittest.TestCase):
    def test_ready_and_absent_owners_are_not_connectivity_claims(self):
        report = classify()
        self.assertEqual(report["state"], "ready")
        self.assertFalse(report["atomic"])
        self.assertEqual(report["scope"], "single_api_process")
        self.assertEqual(report["signals"], [])
        self.assertEqual(report["redis"]["async_present"], 0)

    def test_present_owner_does_not_hide_redis_outage(self):
        report = classify(
            metrics(async_present=1, async_capacity=64), ready(redis=False), 503
        )
        self.assertEqual(report["state"], "not_ready")
        self.assertEqual(report["signals"], ["redis_unavailable"])

    def test_database_outage_is_distinct(self):
        self.assertEqual(
            classify(data=ready(database=False), code=503)["signals"],
            ["database_unavailable"],
        )

    def test_both_dependencies_down_are_distinct(self):
        self.assertEqual(
            classify(data=ready(False, False), code=503)["signals"],
            ["database_unavailable", "redis_unavailable"],
        )

    def test_password_capacity_is_an_observation_not_readiness(self):
        payload = metrics().replace(
            password_body(),
            password_body(
                capacity=4, reserved=4, running=2, queued=2, admitted_total=7
            ),
        )
        report = classify(payload)
        self.assertEqual(report["state"], "ready")
        self.assertEqual(report["signals"], ["password_capacity_in_use"])

    def test_async_capacity_does_not_prove_an_outage(self):
        report = classify(metrics(async_present=1, async_capacity=64, async_pending=64))
        self.assertEqual(report["state"], "ready")
        self.assertEqual(report["signals"], ["redis_async_capacity_in_use"])

    def test_sync_capacity_does_not_prove_an_outage(self):
        self.assertEqual(
            classify(metrics(sync_present=1, sync_capacity=64, sync_pending=64))[
                "signals"
            ],
            ["redis_sync_capacity_in_use"],
        )

    def test_async_retired_zero_does_not_invent_close_failure(self):
        report = classify(metrics(async_present=1, async_capacity=64, async_retired=1))
        self.assertEqual(report["state"], "attention")
        self.assertEqual(report["signals"], ["redis_async_retired"])

    def test_async_draining_is_attention(self):
        self.assertEqual(
            classify(
                metrics(
                    async_present=1, async_capacity=64, async_retired=1, async_pending=1
                )
            )["state"],
            "attention",
        )

    def test_sync_draining_and_closing_are_distinct_from_failure(self):
        for pending, started in [(1, 0), (0, 1)]:
            with self.subTest(pending=pending):
                report = classify(
                    metrics(
                        sync_present=1,
                        sync_capacity=64,
                        sync_retired=1,
                        sync_pending=pending,
                        sync_close_started=started,
                    )
                )
                self.assertEqual(report["signals"], ["redis_sync_retired"])

    def test_sync_failed_close_is_explicit(self):
        report = classify(
            metrics(
                sync_present=1,
                sync_capacity=64,
                sync_retired=1,
                sync_close_started=1,
                sync_close_failed=1,
            )
        )
        self.assertEqual(
            report["signals"], ["redis_sync_retired", "redis_sync_close_failed"]
        )
        self.assertEqual(report["state"], "attention")

    def test_completed_close_is_not_a_business_success(self):
        report = classify(
            metrics(
                sync_present=1,
                sync_capacity=64,
                sync_retired=1,
                sync_close_started=1,
                sync_close_completed=1,
            )
        )
        self.assertEqual(report["signals"], ["redis_sync_retired"])
        self.assertNotIn("delivered", json.dumps(report))

    def test_invalid_liveness_rejected(self):
        for value in [
            {},
            {"status": "dead"},
            {"status": "alive", "private": "SECRET"},
            None,
        ]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                check.classify(value, 200, ready(), metrics())

    def test_readiness_must_be_coherent_and_boolean(self):
        for code, data in [
            (503, ready()),
            (200, ready(False)),
            (200, {"status": "not_ready", "checks": ready()["checks"]}),
            (200, {"status": "ready", "checks": {"database": 1, "redis": True}}),
            (200, {"status": "ready", "checks": {"database": True}}),
            (200, {**ready(), "private": "SECRET"}),
            (200, []),
            (200, {"status": "ready", "checks": None}),
        ]:
            with self.subTest(code=code, data=data), self.assertRaises(ValueError):
                classify(data=data, code=code)

    def test_duplicate_json_and_non_utf8_rejected(self):
        for raw in [
            b'{"status":"ready","status":"ready"}',
            b'{"checks":{"redis":true,"redis":false}}',
            b"\xff",
            b"invalid",
        ]:
            with self.subTest(raw=raw), self.assertRaises((ValueError, UnicodeError)):
                check.strict_json(raw)

    def test_both_metric_protocols_are_required(self):
        for raw in [
            password_body(),
            metrics().replace(b" gauge", b" counter", 1),
            metrics(sync_present=0, sync_capacity=1),
            metrics().replace(
                b"delivery360_password_work_capacity 4",
                b"delivery360_password_work_capacity 0",
            ),
        ]:
            with self.subTest(raw=raw[:50]), self.assertRaises(ValueError):
                classify(raw)

    def test_reports_are_defensive_and_allowlisted(self):
        report = classify(metrics() + b'private_info{secret="SECRET"} 1\n')
        report["redis"]["async_present"] = 1
        self.assertEqual(classify()["redis"]["async_present"], 0)
        self.assertNotIn("SECRET", json.dumps(report))
        self.assertEqual(
            set(report),
            {
                "version",
                "operational_snapshot_verified",
                "read_only",
                "scope",
                "atomic",
                "liveness",
                "readiness",
                "state",
                "signals",
                "password",
                "redis",
            },
        )

    def test_real_three_gets_ignore_proxy_without_credentials_or_body(self):
        with server() as (base, records), patch.dict(
            os.environ,
            {
                "http_proxy": "http://127.0.0.1:1",
                "HTTP_PROXY": "http://127.0.0.1:1",
                "no_proxy": "",
                "NO_PROXY": "",
            },
        ):
            self.assertEqual(check.probe(base)["state"], "ready")
        self.assertEqual(
            [r["path"] for r in records], ["/health/live", "/health/ready", "/metrics"]
        )
        self.assertTrue(all(r["method"] == "GET" and not r["body"] for r in records))
        self.assertTrue(
            all(
                not {k.lower() for k in r["headers"]}
                & {"authorization", "cookie", "proxy-authorization"}
                for r in records
            )
        )

    def test_real_503_is_observed_without_retry(self):
        with server(
            {
                "/health/ready": (
                    503,
                    json.dumps(ready(redis=False)).encode(),
                    "application/json",
                    "no-store",
                )
            }
        ) as (base, records):
            self.assertEqual(check.probe(base)["signals"], ["redis_unavailable"])
            self.assertEqual(len(records), 3)

    def test_redirect_is_not_followed(self):
        with server({"/health/live": (302, b"SECRET", "application/json", None)}) as (
            base,
            records,
        ):
            with self.assertRaises(ValueError):
                check.probe(base)
            self.assertEqual(len(records), 1)

    def test_other_errors_are_not_retried(self):
        with server(
            {"/health/ready": (500, b"SECRET", "application/json", "no-store")}
        ) as (base, records):
            with self.assertRaises(ValueError):
                check.probe(base)
            self.assertEqual(len(records), 2)

    def test_cache_media_size_and_schema_are_required(self):
        for path, value in [
            ("/metrics", (200, metrics(), "application/json", "no-store")),
            ("/metrics", (200, metrics(), "text/plain", None)),
            ("/metrics", (200, b"x" * (check.MAX_BODY + 1), "text/plain", "no-store")),
            (
                "/health/ready",
                (200, json.dumps(ready()).encode(), "application/json", None),
            ),
            (
                "/health/live",
                (200, b'{"status":"alive","status":"alive"}', "application/json", None),
            ),
        ]:
            with self.subTest(path=path, value=value[:1]), server({path: value}) as (
                base,
                records,
            ), self.assertRaises(ValueError):
                check.probe(base)

    def test_remote_or_credentialed_urls_never_open(self):
        with patch.object(check, "build_opener") as opener:
            for base in [
                "https://127.0.0.1:80",
                "http://example.com:80",
                "http://127.0.0.1",
                "http://user:SECRET@127.0.0.1:80",
                "http://127.0.0.1:80/a",
                "http://127.0.0.1:80?secret=SECRET",
            ]:
                with self.subTest(base=base), self.assertRaises(ValueError):
                    check.probe(base)
            opener.assert_not_called()

    def test_cli_happy_path_json_and_outage_exit_two(self):
        out = io.StringIO()
        with server() as (base, records), redirect_stdout(out):
            check.main(["--base-url", base])
        self.assertEqual(json.loads(out.getvalue())["state"], "ready")
        with server(
            {
                "/health/ready": (
                    503,
                    json.dumps(ready(redis=False)).encode(),
                    "application/json",
                    "no-store",
                )
            }
        ) as (base, records), redirect_stdout(io.StringIO()), self.assertRaises(
            SystemExit
        ) as error:
            check.main(["--base-url", base])
        self.assertEqual(error.exception.code, 2)

    def test_cli_expected_outage_does_not_call_it_ready(self):
        out = io.StringIO()
        with server(
            {
                "/health/ready": (
                    503,
                    json.dumps(ready(redis=False)).encode(),
                    "application/json",
                    "no-store",
                )
            }
        ) as (base, records), redirect_stdout(out):
            check.main(["--base-url", base, "--expect-redis-down"])
        self.assertEqual(json.loads(out.getvalue())["state"], "not_ready")

    def test_cli_expected_outage_does_not_mask_other_issues(self):
        for report in [
            classify(),
            classify(data=ready(False, False), code=503),
            classify(
                metrics(sync_present=1, sync_capacity=64, sync_retired=1),
                ready(redis=False),
                503,
            ),
        ]:
            with self.subTest(report=report), patch.object(
                check, "probe", return_value=report
            ), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as error:
                check.main(["--base-url", "http://127.0.0.1:80", "--expect-redis-down"])
            self.assertEqual(error.exception.code, 2)

    def test_cli_retired_owner_is_attention_not_restart_instruction(self):
        with patch.object(
            check,
            "probe",
            return_value=classify(
                metrics(async_present=1, async_capacity=64, async_retired=1)
            ),
        ), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as error:
            check.main(["--base-url", "http://127.0.0.1:80"])
        self.assertEqual(error.exception.code, 2)

    def test_transport_timeout_is_not_retried_or_formatted(self):
        with patch.object(check, "build_opener") as factory:
            factory.return_value.open.side_effect = TimeoutError("SECRET")
            with self.assertRaises(TimeoutError):
                check.probe("http://127.0.0.1:80")
            self.assertEqual(factory.return_value.open.call_count, 1)
            self.assertEqual(factory.return_value.open.call_args.kwargs, {"timeout": 4})

    def test_missing_or_malformed_metrics_type_is_not_assumed_plaintext(self):
        for media in ["", "invalid"]:
            with self.subTest(media=media), server(
                {"/metrics": (200, metrics(), media, "no-store")}
            ) as (base, records), self.assertRaises(ValueError):
                check.probe(base)

    def test_real_failed_cli_does_not_reflect_private_response(self):
        with server({"/health/ready": (500, b"SECRET", "text/plain", "no-store")}) as (
            base,
            records,
        ), redirect_stdout(io.StringIO()) as output, self.assertRaises(
            SystemExit
        ) as error:
            check.main(["--base-url", base])
        self.assertEqual(str(error.exception), "Operational snapshot failed")
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(len(records), 2)

    def test_cli_failure_is_private(self):
        out = io.StringIO()
        with patch.object(
            check, "probe", side_effect=RuntimeError("SECRET http://user:pass@host")
        ), redirect_stdout(out), self.assertRaises(SystemExit) as error:
            check.main(["--base-url", "http://127.0.0.1:80"])
        self.assertEqual(str(error.exception), "Operational snapshot failed")
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
