"""Independent telemetry protocol and actual loopback HTTP with no writes/replays."""

from contextlib import contextmanager, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import URLError

from scripts import check_password_metrics as check


def body(**changes):
    values = dict(
        capacity=4,
        reserved=1,
        running=1,
        queued=0,
        admitted_total=4,
        rejected_total=2,
        completed_total=2,
        failed_total=1,
        withdrawn_total=1,
    )
    values.update(changes)
    fields = {
        "capacity": "gauge",
        "reserved": "gauge",
        "running": "gauge",
        "queued": "gauge",
        "admitted_total": "counter",
        "rejected_total": "counter",
        "completed_total": "counter",
        "failed_total": "counter",
        "withdrawn_total": "counter",
    }
    return (
        'python_info{version="test"} 1\n'
        + "\n".join(
            f"# TYPE delivery360_password_work_{name} {kind}\n"
            f"delivery360_password_work_{name} {values[name]}"
            for name, kind in fields.items()
        )
        + "\n"
    ).encode()


@contextmanager
def server(
    payload=None,
    *,
    status=200,
    content_type="text/plain",
    cache="no-store",
    redirect=False,
):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(
                dict(
                    method=self.command,
                    path=self.path,
                    auth=self.headers.get("Authorization"),
                )
            )
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            if cache is not None:
                self.send_header("Cache-Control", cache)
            if redirect:
                self.send_header("Location", "/private-target")
            raw = body() if payload is None else payload
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *_):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=lambda: httpd.serve_forever(poll_interval=0.01))
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}", requests
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()


class PasswordMetricsProbeTests(unittest.TestCase):
    def test_parse_known_families_ignores_unrelated_process_metrics(self):
        values = check.parse_metrics(body())
        self.assertEqual(len(values), 9)
        self.assertEqual(values["admitted_total"], 4)
        self.assertEqual(values["failed_total"], 1)

    def test_observes_running_queued_and_withdrawn_states(self):
        for changes in [
            dict(running=0, queued=1),
            dict(reserved=0, running=0, admitted_total=3),
            dict(completed_total=1, withdrawn_total=2),
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(len(check.parse_metrics(body(**changes))), 9)

    def test_nonfinite_negative_fractional_or_oversized_values_are_rejected(self):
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
                check.parse_metrics(body(rejected_total=value))

    def test_incoherent_occupancy_and_lifecycle_counts_are_rejected(self):
        for changes in [
            dict(capacity=0),
            dict(capacity=33),
            dict(reserved=5),
            dict(running=2),
            dict(queued=1),
            dict(admitted_total=99),
            dict(failed_total=3),
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check.parse_metrics(body(**changes))

    def test_missing_or_unknown_families_are_rejected(self):
        for raw in [
            body().replace(b"delivery360_password_work_running", b"other_running"),
            body() + b"delivery360_password_work_private_identity 1\n",
            b"private-response-token",
        ]:
            with self.subTest(raw_length=len(raw)), self.assertRaises(
                ValueError
            ) as error:
                check.parse_metrics(raw)
            self.assertNotIn("private-response-token", str(error.exception))

    def test_duplicate_and_labelled_samples_are_rejected(self):
        for raw in [
            body() + b"delivery360_password_work_running 1\n",
            body().replace(
                b"delivery360_password_work_running 1",
                b'delivery360_password_work_running{user="private"} 1',
            ),
        ]:
            with self.subTest(raw_length=len(raw)), self.assertRaises(ValueError):
                check.parse_metrics(raw)

    def test_family_types_are_required_unique_and_exact(self):
        for raw in [
            body().replace(
                b"# TYPE delivery360_password_work_running gauge",
                b"# TYPE delivery360_password_work_running counter",
            ),
            body() + b"# TYPE delivery360_password_work_running gauge\n",
            body().replace(b"# TYPE delivery360_password_work_running gauge\n", b""),
        ]:
            with self.subTest(raw_length=len(raw)), self.assertRaises(ValueError):
                check.parse_metrics(raw)

    def test_only_explicit_plain_loopback_target_is_accepted_before_transport(self):
        self.assertEqual(
            check.local_base("http://localhost:8073/"), "http://localhost:8073"
        )
        for target in [
            "https://127.0.0.1:8073",
            "http://example.com:8073",
            "http://127.0.0.1.example.com:8073",
            "http://127.0.0.1",
            "http://127.0.0.1:0",
            "http://127.0.0.1:65536",
            "http://127.0.0.1:bad",
            "http://private:secret@127.0.0.1:8073",
            "http://127.0.0.1:8073/path",
            "http://127.0.0.1:8073?token=secret",
            "http://127.0.0.1:8073#fragment",
        ]:
            with self.subTest(target=target), patch.object(
                check, "build_opener"
            ) as opener:
                with self.assertRaises(ValueError) as error:
                    check.probe(target)
                opener.assert_not_called()
                self.assertNotIn("secret", str(error.exception))

    def test_live_transport_is_one_read_only_get_and_bypasses_proxy_settings(self):
        with server() as (base, requests), patch.dict(
            os.environ,
            {
                "http_proxy": "http://127.0.0.1:1",
                "HTTP_PROXY": "http://127.0.0.1:1",
                "no_proxy": "",
            },
        ):
            result = check.probe(base)
        self.assertTrue(
            result["password_pool_metrics_verified"] and result["read_only"]
        )
        self.assertEqual(requests, [dict(method="GET", path="/metrics", auth=None)])
        self.assertEqual(len(result["samples"]), 9)

    def test_redirect_is_not_followed_or_retried(self):
        with server(status=302, redirect=True) as (base, requests):
            with self.assertRaises(Exception):
                check.probe(base)
        self.assertEqual([r["path"] for r in requests], ["/metrics"])

    def test_status_content_type_and_no_store_are_required(self):
        for options in [
            dict(status=503),
            dict(content_type="application/json"),
            dict(cache=None),
            dict(cache="public"),
        ]:
            with self.subTest(options=options), server(**options) as (base, requests):
                with self.assertRaises(Exception):
                    check.probe(base)
                self.assertEqual(len(requests), 1)

    def test_body_size_and_encoding_are_bounded(self):
        for raw in [body() + b" " * check.MAX_BODY, b"\xff"]:
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                check.parse_metrics(raw)
        with server(payload=body() + b" " * check.MAX_BODY) as (base, requests):
            with self.assertRaises(ValueError):
                check.probe(base)
            self.assertEqual(len(requests), 1)

    def test_cli_failure_does_not_echo_body_url_or_transport_details(self):
        stdout = io.StringIO()
        with patch(
            "sys.argv", ["check", "--base-url", "http://127.0.0.1:8073"]
        ), patch.object(
            check, "probe", side_effect=URLError("private-token-and-body")
        ), redirect_stdout(
            stdout
        ):
            with self.assertRaises(SystemExit) as error:
                check.main()
        self.assertEqual(str(error.exception), "Password pool metrics check failed")
        self.assertEqual(stdout.getvalue(), "")

    def test_cli_success_reports_only_fixed_aggregates(self):
        stdout = io.StringIO()
        with server() as (base, requests), patch(
            "sys.argv", ["check", "--base-url", base]
        ), redirect_stdout(stdout):
            check.main()
        report = json.loads(stdout.getvalue())
        self.assertEqual(
            set(report),
            {"version", "password_pool_metrics_verified", "read_only", "samples"},
        )
        self.assertEqual(set(report["samples"]), set(check.FIELDS))
        self.assertEqual(len(requests), 1)


if __name__ == "__main__":
    unittest.main()
