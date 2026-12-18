"""Bounded lifecycle telemetry protocol and one read-only loopback GET."""

from contextlib import redirect_stdout
import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from scripts import check_redis_rate_metrics as check
from scripts.tests.test_password_metrics_probe import server


def body(**changes):
    values = {key: 0 for key in check.FIELDS}
    values.update(changes)
    return (
        'python_info{version="test"} 1\n'
        + "\n".join(
            f"# TYPE {check.PREFIX}{key} gauge\n{check.PREFIX}{key} {value}"
            for key, value in values.items()
        )
        + "\n"
    ).encode()


class RedisRateMetricsProbeTests(unittest.TestCase):
    def test_default_absent_state_is_eleven_zero_gauges(self):
        result = check.parse_metrics(body())
        self.assertEqual(len(result), 11)
        self.assertEqual(set(result.values()), {0})

    def test_active_async_owner_and_pending_states(self):
        for changes in [
            dict(async_present=1, async_capacity=64),
            dict(async_present=1, async_capacity=4, async_pending=4, async_retired=1),
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(len(check.parse_metrics(body(**changes))), 11)

    def test_sync_retirement_close_and_failure_states(self):
        base = dict(sync_present=1, sync_capacity=64, sync_retired=1)
        for delta in [
            dict(sync_pending=1),
            dict(sync_close_started=1),
            dict(sync_close_started=1, sync_close_completed=1),
            dict(sync_close_started=1, sync_close_failed=1),
        ]:
            with self.subTest(delta=delta):
                self.assertEqual(len(check.parse_metrics(body(**base, **delta))), 11)

    def test_nonfinite_negative_fractional_and_oversized_samples_rejected(self):
        for value in [
            "NaN",
            "+Inf",
            "-Inf",
            "-1",
            "0.5",
            str(2**53 + 1),
            "true",
            "1e9999999",
        ]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                check.parse_metrics(body(async_pending=value))

    def test_missing_unknown_duplicate_and_labelled_samples_rejected(self):
        raw = body()
        cases = [
            raw.replace((check.PREFIX + "async_present 0\n").encode(), b""),
            raw + (check.PREFIX + "private 1\n").encode(),
            raw + (check.PREFIX + "async_present 0\n").encode(),
            raw.replace(
                (check.PREFIX + "async_present 0").encode(),
                (check.PREFIX + 'async_present{person="private"} 0').encode(),
            ),
        ]
        for data in cases:
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                check.parse_metrics(data)

    def test_invalid_missing_or_duplicate_gauge_type_rejected(self):
        raw = body()
        line = ("# TYPE " + check.PREFIX + "async_present gauge\n").encode()
        for data in [
            raw.replace(line, b""),
            raw.replace(line, line.replace(b"gauge", b"counter")),
            raw + line,
        ]:
            with self.assertRaises(ValueError):
                check.parse_metrics(data)

    def test_impossible_owner_and_reservation_bounds_rejected(self):
        for changes in [
            dict(async_present=2),
            dict(async_retired=2),
            dict(async_pending=1),
            dict(async_capacity=1),
            dict(async_present=1),
            dict(async_present=1, async_capacity=513),
            dict(sync_present=1, sync_capacity=2, sync_pending=3),
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check.parse_metrics(body(**changes))

    def test_close_cannot_overlap_reservations_or_succeed_and_fail(self):
        base = dict(sync_present=1, sync_capacity=64)
        for changes in [
            dict(sync_close_started=1),
            dict(sync_close_failed=1),
            dict(sync_close_completed=1),
            dict(sync_retired=1, sync_close_started=1, sync_pending=1),
            dict(
                sync_retired=1,
                sync_close_started=1,
                sync_close_failed=1,
                sync_close_completed=1,
            ),
            dict(sync_close_failed=2),
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check.parse_metrics(body(**base, **changes))

    def test_body_size_encoding_and_input_type_are_bounded(self):
        for data in [b"x" * (check.MAX_BODY + 1), b"\xff", "private", b""]:
            with self.subTest(kind=type(data).__name__), self.assertRaises(ValueError):
                check.parse_metrics(data)

    def test_actual_transport_is_one_get_without_auth_or_proxy(self):
        for owned in [False, True]:
            payload = body(
                **(dict(async_present=1, async_capacity=64) if owned else {})
            )
            with server(payload) as (url, requests), patch.dict(
                os.environ,
                {
                    "HTTP_PROXY": "http://invalid.example:9",
                    "http_proxy": "http://invalid.example:9",
                },
            ):
                result = check.probe(url, expect_async_owner=owned)
            self.assertTrue(result["read_only"])
            self.assertEqual(requests, [dict(method="GET", path="/metrics", auth=None)])

    def test_redirect_is_not_followed_or_retried(self):
        with server(body(), status=307, redirect=True) as (url, requests):
            with self.assertRaises(HTTPError):
                check.probe(url)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]["path"], "/metrics")

    def test_status_content_type_cache_and_expected_owner_are_required(self):
        for options in [
            dict(status=503),
            dict(content_type="application/json"),
            dict(cache=None),
            dict(cache="public"),
        ]:
            with server(body(), **options) as (url, _), self.assertRaises((ValueError, HTTPError)):
                check.probe(url)
        with server(body(async_present=1, async_capacity=64)) as (
            url,
            _,
        ), self.assertRaises(ValueError):
            check.probe(url)

    def test_remote_credentials_and_extra_url_parts_rejected_before_io(self):
        with patch.object(check, "build_opener") as opener:
            for url in [
                "https://localhost:8000",
                "http://example.com:8000",
                "http://user:private@localhost:8000",
                "http://localhost:8000/private",
                "http://localhost:8000?private=1",
                "http://localhost:8000#private",
                "http://localhost",
            ]:
                with self.subTest(url=url), self.assertRaises(ValueError):
                    check.probe(url)
            opener.assert_not_called()

    def test_cli_only_emits_fixed_aggregates_and_sanitizes_failures(self):
        with server(body()) as (url, _), redirect_stdout(io.StringIO()) as output:
            check.main(["--base-url", url])
        result = json.loads(output.getvalue())
        self.assertEqual(
            set(result),
            {"version", "redis_lifecycle_metrics_verified", "read_only", "samples"},
        )
        with patch.object(
            check, "probe", side_effect=URLError("private-transport-value")
        ), self.assertRaises(SystemExit) as error:
            check.main(["--base-url", "http://127.0.0.1:8000"])
        self.assertEqual(str(error.exception), "Redis lifecycle metrics check failed")


if __name__ == "__main__":
    unittest.main()
