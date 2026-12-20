"""Actual loopback HTTP, independent quota model and negative transport contracts."""

from contextlib import contextmanager, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from threading import Lock, Thread
import unittest
from unittest.mock import patch
from urllib.error import URLError

from scripts import check_shared_rate_budget as check
from scripts.tests.test_password_metrics_probe import body as metrics_body


@contextmanager
def servers(*, local=False, override=None):
    state = dict(up=True, counters={}, requests=[], lock=Lock())
    instances = []
    threads = []
    for index in range(2):

        def handler_for(node):
            class Handler(BaseHTTPRequestHandler):
                def respond(self):
                    raw_request = self.rfile.read(
                        int(self.headers.get("Content-Length", "0"))
                    )
                    with state["lock"]:
                        state["requests"].append(
                            dict(
                                target=node,
                                method=self.command,
                                path=self.path,
                                raw=raw_request,
                                auth=self.headers.get("Authorization"),
                                cookie=self.headers.get("Cookie"),
                                content_type=self.headers.get("Content-Type"),
                            )
                        )
                        headers = {"Content-Type": "application/json"}
                        if self.path == "/health/ready":
                            status = 200 if state["up"] else 503
                            payload = dict(
                                checks=dict(database=True, redis=state["up"])
                            )
                        elif self.path == "/health/live":
                            status, payload = 200, {"status": "alive"}
                        elif self.path == "/metrics":
                            status, payload = 200, metrics_body(
                                reserved=0,
                                running=0,
                                admitted_total=0,
                                completed_total=0,
                                rejected_total=0,
                                failed_total=0,
                                withdrawn_total=0,
                            )
                            headers = {
                                "Content-Type": "text/plain",
                                "Cache-Control": "no-store",
                            }
                        else:
                            policy = self.path.rsplit("/", 1)[-1]
                            limit, window = {
                                "login": (5, 60),
                                "register": (3, 300),
                                "forgot-password": (2, 300),
                            }[policy]
                            key = (node if local else 0, policy)
                            spent = state["counters"].get(key, 0)
                            denied = not state["up"] or spent >= limit
                            retry = window if state["up"] else 1
                            if not denied:
                                state["counters"][key] = spent + 1
                            remaining = 0 if denied else limit - spent - 1
                            headers.update(
                                {
                                    "X-RateLimit-Limit": str(limit),
                                    "X-RateLimit-Remaining": str(remaining),
                                    "X-RateLimit-Reset": "1000",
                                }
                            )
                            status = 429 if denied else 422
                            if denied:
                                headers["Retry-After"] = str(retry)
                                payload = dict(
                                    error=dict(
                                        code="RATE_LIMIT_EXCEEDED",
                                        limit=limit,
                                        remaining=0,
                                        reset_at=1000,
                                        retry_after=retry,
                                    )
                                )
                            else:
                                payload = dict(
                                    detail=[dict(msg="private-response-validation")]
                                )
                        if override:
                            status, payload, headers = override(
                                node, self.path, status, payload, headers
                            )
                        raw = (
                            payload
                            if isinstance(payload, bytes)
                            else json.dumps(payload).encode()
                        )
                    self.send_response(status)
                    for key, value in headers.items():
                        self.send_header(key, value)
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)

                do_GET = respond
                do_POST = respond

                def log_message(self, *_):
                    pass

            return Handler

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(index))
        thread = Thread(
            target=lambda server=httpd: server.serve_forever(poll_interval=0.01)
        )
        thread.start()
        instances.append(httpd)
        threads.append(thread)
    try:
        yield [f"http://127.0.0.1:{server.server_port}" for server in instances], state
    finally:
        for server in instances:
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=5)
            assert not thread.is_alive()


def run(urls, phase="available"):
    return check.probe(urls, phase, allow_isolated_rate_test=True)


class SharedRateProbeTests(unittest.TestCase):
    def test_two_actual_container_processes_and_restrictions_are_required(self):
        rows = [
            dict(
                container=str(i + 1) * 64,
                pid=i + 1,
                started_at="2026-12-17T00:00:00Z",
                restarts=0,
                image="sha256:" + "a" * 64,
                uid=10001,
                running=True,
                read_only=True,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
                host_ip="127.0.0.1",
                host_port=8074 + i,
            )
            for i in range(2)
        ]
        self.assertEqual(
            check.validate_processes(rows, rows)["distinct_primary_processes"], 2
        )
        for field in ["container", "pid", "host_port"]:
            changed = [dict(x) for x in rows]
            changed[1][field] = changed[0][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                check.validate_processes(changed, changed)

    def test_api_restart_or_replacement_cannot_pass_recovery_verification(self):
        rows = [
            dict(
                container=str(i + 1) * 64,
                pid=i + 1,
                started_at="2026-12-17T00:00:00Z",
                restarts=0,
                image="sha256:" + "a" * 64,
                uid=10001,
                running=True,
                read_only=True,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
                host_ip="127.0.0.1",
                host_port=8074 + i,
            )
            for i in range(2)
        ]
        for field, value in [
            ("restarts", 1),
            ("pid", 900),
            ("started_at", "later"),
            ("container", "c" * 64),
        ]:
            changed = [dict(x) for x in rows]
            changed[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check.validate_processes(rows, changed)

    def test_weakened_container_restrictions_or_extra_metadata_rejected(self):
        rows = [
            dict(
                container=str(i + 1) * 64,
                pid=i + 1,
                started_at="2026-12-17T00:00:00Z",
                restarts=0,
                image="sha256:" + "a" * 64,
                uid=10001,
                running=True,
                read_only=True,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
                host_ip="127.0.0.1",
                host_port=8074 + i,
            )
            for i in range(2)
        ]
        for field, value in [
            ("uid", 0),
            ("running", False),
            ("read_only", False),
            ("cap_drop", []),
            ("security_opt", []),
            ("host_ip", "0.0.0.0"),
            ("environment", "private"),
        ]:
            changed = [dict(x) for x in rows]
            changed[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check.validate_processes(changed, changed)

    def test_real_two_target_protocol_available_outage_and_recovered(self):
        with servers() as (urls, state):
            available = run(urls)
            state["up"] = False
            outage = run(urls, "outage")
            state["up"] = True
            recovered = run(urls, "recovered")
        self.assertEqual(
            [
                x["admitted_validation_rejections"]
                for x in [available, outage, recovered]
            ],
            [5, 0, 2],
        )
        self.assertEqual(
            [x["quota_rejections"] for x in [available, outage, recovered]], [2, 4, 2]
        )
        self.assertEqual(
            [len(x["requests"]) for x in [available, outage, recovered]], [13, 10, 10]
        )
        self.assertEqual(
            [r["remaining"] for r in available["requests"] if r["method"] == "POST"],
            [4, 3, 2, 1, 0, 0, 0],
        )
        posts = [r for r in state["requests"] if r["method"] == "POST"]
        self.assertTrue(
            all(
                r["raw"] == b"{" and r["content_type"] == "application/json"
                for r in posts
            )
        )
        self.assertTrue(
            all(r["auth"] is None and r["cookie"] is None for r in state["requests"])
        )

    def test_independent_per_process_quotas_cannot_pass(self):
        with servers(local=True) as (urls, state):
            with self.assertRaises(ValueError):
                run(urls)
            self.assertEqual(
                len([r for r in state["requests"] if r["method"] == "POST"]), 2
            )

    def test_outage_local_fallback_is_rejected_on_unspent_policy(self):
        def fallback(node, path, status, payload, headers):
            if path.endswith("/register"):
                return 422, dict(detail=[]), {**headers, "X-RateLimit-Remaining": "2"}
            return status, payload, headers

        with servers(override=fallback) as (urls, state):
            state["up"] = False
            with self.assertRaises(ValueError):
                run(urls, "outage")
            self.assertEqual(
                [r["path"] for r in state["requests"] if r["method"] == "POST"],
                ["/api/v1/auth/login", "/api/v1/auth/register"],
            )

    def test_recovery_still_requires_shared_quota(self):
        with servers(local=True) as (urls, _):
            with self.assertRaises(ValueError):
                run(urls, "recovered")

    def test_previously_spent_available_policy_fails_instead_of_resetting(self):
        with servers() as (urls, state):
            state["counters"][(0, "login")] = 5
            with self.assertRaises(ValueError):
                run(urls)
            self.assertEqual(state["counters"][(0, "login")], 5)

    def altered_attempt(self, mutate):
        def override(node, path, status, payload, headers):
            if path.startswith("/api/"):
                return mutate(node, status, payload, headers)
            return status, payload, headers

        with servers(override=override) as (urls, _):
            with self.assertRaises((ValueError, TypeError)):
                run(urls)

    def test_wrong_limit_rejected(self):
        self.altered_attempt(lambda n, s, p, h: (s, p, {**h, "X-RateLimit-Limit": "6"}))

    def test_wrong_remaining_rejected(self):
        self.altered_attempt(
            lambda n, s, p, h: (s, p, {**h, "X-RateLimit-Remaining": "99"})
        )

    def test_fractional_negative_missing_or_oversized_numeric_headers_rejected(self):
        for value in ["1.5", "-1", "", str(2**53 + 1), "1e3"]:
            with self.subTest(value=value):
                self.altered_attempt(
                    lambda n, s, p, h: (s, p, {**h, "X-RateLimit-Reset": value})
                )

    def test_distinct_reset_between_targets_rejected(self):
        self.altered_attempt(
            lambda n, s, p, h: (s, p, {**h, "X-RateLimit-Reset": str(1000 + n)})
        )

    def test_wrong_error_code_rejected(self):
        self.altered_attempt(
            lambda n, s, p, h: (
                s,
                dict(error={**p["error"], "code": "wrong"}) if s == 429 else p,
                h,
            )
        )

    def test_mismatched_error_body_rejected(self):
        self.altered_attempt(
            lambda n, s, p, h: (
                s,
                dict(error={**p["error"], "remaining": 1}) if s == 429 else p,
                h,
            )
        )

    def test_zero_retry_and_retry_over_window_rejected(self):
        for value in ["0", "61"]:
            with self.subTest(value=value):
                self.altered_attempt(
                    lambda n, s, p, h: (
                        (s, p, {**h, "Retry-After": value}) if s == 429 else (s, p, h)
                    )
                )

    def test_retry_header_on_admitted_request_rejected(self):
        self.altered_attempt(lambda n, s, p, h: (s, p, {**h, "Retry-After": "1"}))

    def test_invalid_json_and_content_type_rejected(self):
        self.altered_attempt(lambda n, s, p, h: (s, b"private-not-json", h))
        self.altered_attempt(
            lambda n, s, p, h: (s, p, {**h, "Content-Type": "text/plain"})
        )

    def test_failure_never_replays_a_post(self):
        def override(node, path, status, payload, headers):
            return (
                (500, dict(private="secret"), headers)
                if path.startswith("/api/")
                else (status, payload, headers)
            )

        with servers(override=override) as (urls, state):
            with self.assertRaises(ValueError):
                run(urls)
            self.assertEqual(
                len([r for r in state["requests"] if r["method"] == "POST"]), 1
            )

    def test_wrong_readiness_liveness_or_metrics_fail_before_any_quota_write(self):
        for path in ["/health/ready", "/health/live", "/metrics"]:

            def override(node, current, status, payload, headers):
                return (
                    (500, payload, headers)
                    if current == path
                    else (status, payload, headers)
                )

            with self.subTest(path=path), servers(override=override) as (urls, state):
                with self.assertRaises(ValueError):
                    run(urls)
                self.assertFalse(any(r["method"] == "POST" for r in state["requests"]))

    def test_readiness_payload_and_metrics_cache_are_validated(self):
        def override(node, path, status, payload, headers):
            if path == "/health/ready":
                payload = dict(checks=dict(database=False, redis=True))
            return status, payload, headers

        with servers(override=override) as (urls, _):
            with self.assertRaises(ValueError):
                run(urls)

        def cache(node, path, status, payload, headers):
            return status, payload, {**headers, "Cache-Control": "public"}

        with servers(override=cache) as (urls, _):
            with self.assertRaises(ValueError):
                run(urls)

    def test_oversized_response_is_bounded(self):
        def override(node, path, status, payload, headers):
            return status, b"x" * (check.MAX_BODY + 1), headers

        with servers(override=override) as (urls, _):
            with self.assertRaises(ValueError):
                run(urls)

    def test_redirects_never_reach_their_destination(self):
        def override(node, path, status, payload, headers):
            return 302, {}, {**headers, "Location": "/private-target"}

        with servers(override=override) as (urls, state):
            with self.assertRaises(ValueError):
                run(urls)
            self.assertEqual(len(state["requests"]), 1)
            self.assertNotEqual(state["requests"][0]["path"], "/private-target")

    def test_environment_proxy_is_ignored_for_real_loopback_http(self):
        with servers() as (urls, state), patch.dict(
            os.environ,
            {
                "HTTP_PROXY": "http://127.0.0.1:1",
                "http_proxy": "http://127.0.0.1:1",
                "HTTPS_PROXY": "http://127.0.0.1:1",
                "https_proxy": "http://127.0.0.1:1",
                "NO_PROXY": "",
                "no_proxy": "",
            },
        ):
            self.assertEqual(run(urls)["admitted_validation_rejections"], 5)
            self.assertEqual(len(state["requests"]), 13)

    def test_url_count_alias_ports_credentials_paths_and_remote_hosts_rejected_before_io(
        self,
    ):
        cases = [
            [],
            ["http://127.0.0.1:1"],
            ["http://127.0.0.1:1"] * 3,
            ["http://localhost:1", "http://127.0.0.1:1"],
        ]
        for invalid in [
            "https://127.0.0.1:1",
            "http://remote.invalid:1",
            "http://user:secret@localhost:1",
            "http://localhost",
            "http://localhost:0",
            "http://localhost:65536",
            "http://localhost:abc",
            "http://localhost:1/private",
            "http://localhost:1/?q=secret",
            "http://localhost:1/#secret",
        ]:
            cases.append([invalid, "http://127.0.0.1:2"])
        with patch.object(check, "build_opener") as opener:
            for urls in cases:
                with self.subTest(urls=urls), self.assertRaises(ValueError):
                    run(urls)
            opener.assert_not_called()

    def test_explicit_isolation_acknowledgement_and_known_phase_required_before_io(
        self,
    ):
        with patch.object(check, "build_opener") as opener:
            for allowed, phase in [
                (False, "available"),
                (1, "available"),
                (True, "unknown"),
            ]:
                with self.subTest(allowed=allowed, phase=phase), self.assertRaises(
                    ValueError
                ):
                    check.probe(
                        ["http://localhost:1", "http://localhost:2"],
                        phase,
                        allow_isolated_rate_test=allowed,
                    )
            opener.assert_not_called()

    def test_cli_redacts_transport_exceptions_and_never_prints_partial_results(self):
        arguments = [
            "probe",
            "--base-url",
            "http://localhost:1",
            "--base-url",
            "http://localhost:2",
            "--phase",
            "available",
            "--allow-isolated-rate-test",
        ]
        output = io.StringIO()
        with patch("sys.argv", arguments), patch.object(
            check, "build_opener", side_effect=URLError("private-password")
        ), redirect_stdout(output):
            with self.assertRaises(SystemExit) as error:
                check.main()
        self.assertEqual(str(error.exception), "Isolated shared rate check failed")
        self.assertEqual(output.getvalue(), "")

    def test_result_contains_no_url_credentials_or_private_validation_body(self):
        with servers() as (urls, _):
            report = run(urls)
        text = json.dumps(report)
        self.assertNotIn("private-response", text)
        self.assertNotIn("127.0.0.1", text)
        self.assertFalse(report["credentials_sent"])
        self.assertEqual(report["quota_retries"], 0)
        self.assertEqual({r["target"] for r in report["requests"]}, {0, 1})
        self.assertTrue(
            all(
                r["error_code"] == "RATE_LIMIT_EXCEEDED"
                for r in report["requests"]
                if r["status"] == 429
            )
        )


class SlidingResetEvidenceTests(unittest.TestCase):
    def test_crossing_second_boundary_keeps_exact_shared_quota_without_retries(self):
        posts = []

        def advancing(node, path, status, payload, headers):
            if path.startswith("/api/"):
                posts.append(path)
                reset = 1000 + int(len(posts) > 1)
                headers["X-RateLimit-Reset"] = str(reset)
                if status == 429:
                    payload["error"]["reset_at"] = reset
            return status, payload, headers

        for phase, limit in [("available", 5), ("recovered", 2)]:
            posts.clear()
            with self.subTest(phase=phase), servers(override=advancing) as (
                urls,
                state,
            ), patch.object(check, "monotonic", side_effect=[10.999, 11.005]):
                report = run(urls, phase)
            self.assertEqual(len(posts), limit + 2)
            self.assertEqual(report["quota_retries"], 0)
            self.assertEqual(report["admitted_validation_rejections"], limit)
            self.assertEqual(report["quota_rejections"], 2)
            self.assertEqual(report["reset_progress"]["reset_span_seconds"], 1)
            self.assertTrue(report["reset_progress"]["monotonic_reset_verified"])

    def test_impossible_clock_reset_or_probe_window_cannot_pass(self):
        cases = [
            ([1001, 1000], 1, 1.1, 60),
            ([1000, 1002], 1, 1.1, 60),
            ([1000], 2, 1, 60),
            ([1000], 0, 60, 60),
            ([1000], 0, float("inf"), 60),
            ([1000], float("nan"), 1, 60),
            ([True], 0, 1, 60),
            (["1000"], 0, 1, 60),
            ([], 0, 1, 60),
            ([1000], False, 1, 60),
            ([1000], 0, 1, True),
        ]
        for args in cases:
            with self.subTest(args=args), self.assertRaises(ValueError):
                check.validate_reset_progress(*args)
        self.assertEqual(
            check.validate_reset_progress([1000] * 4, 1, 1, 60)["reset_span_seconds"], 0
        )

    def test_clock_jump_has_private_failure_stage_and_never_retries_quota(self):
        def jump(node, path, status, payload, headers):
            if path.startswith("/api/"):
                reset = 1000 if node == 0 else 1002
                headers["X-RateLimit-Reset"] = str(reset)
                if status == 429:
                    payload["error"]["reset_at"] = reset
            return status, payload, headers

        with servers(override=jump) as (urls, state), patch.object(
            check, "monotonic", side_effect=[1, 1.01]
        ):
            with self.assertRaises(check.ProbeFailure) as error:
                run(urls, "recovered")
            report = error.exception.report
            self.assertEqual(report["stage"], "reset_progress")
            self.assertEqual(report["quota_retries"], 0)
            self.assertEqual(
                len([r for r in state["requests"] if r["method"] == "POST"]), 4
            )
            self.assertNotIn("private", json.dumps(report))
            self.assertTrue(
                all(
                    set(r) == {"target", "method", "path", "status"}
                    for r in report["requests"]
                )
            )

    def test_probe_crossing_entire_window_fails_without_replay(self):
        with servers() as (urls, state), patch.object(
            check, "monotonic", side_effect=[1, 61]
        ):
            with self.assertRaises(check.ProbeFailure):
                run(urls)
            self.assertEqual(
                len([r for r in state["requests"] if r["method"] == "POST"]), 7
            )

    def test_cli_preserves_structured_private_failure_evidence_and_nonzero_exit(self):
        import tempfile
        from pathlib import Path
        from contextlib import redirect_stderr

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "failure.json"
            args = [
                "probe",
                "--base-url",
                "http://localhost:1",
                "--base-url",
                "http://localhost:2",
                "--phase",
                "recovered",
                "--allow-isolated-rate-test",
                "--failure-report",
                str(target),
            ]
            output, diagnostic = io.StringIO(), io.StringIO()
            with patch("sys.argv", args), patch.object(
                check, "build_opener", side_effect=URLError("private-token")
            ), redirect_stdout(output), redirect_stderr(diagnostic):
                with self.assertRaises(SystemExit) as error:
                    check.main()
            self.assertEqual(str(error.exception), "Isolated shared rate check failed")
            self.assertEqual(output.getvalue(), "")
            report = json.loads(target.read_text())
            self.assertEqual(report, json.loads(diagnostic.getvalue()))
            self.assertEqual(report["stage"], "initialization")
            self.assertNotIn("private-token", target.read_text())
            self.assertNotIn("localhost", target.read_text())
            self.assertFalse(report["credentials_sent"])

    def test_failure_file_does_not_overwrite_previous_evidence(self):
        import tempfile
        from pathlib import Path
        from contextlib import redirect_stderr

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "failure.json"
            target.write_text("previous evidence")
            args = [
                "probe",
                "--base-url",
                "http://localhost:1",
                "--base-url",
                "http://localhost:2",
                "--phase",
                "available",
                "--failure-report",
                str(target),
            ]
            with patch("sys.argv", args), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    check.main()
            self.assertIn("failure report unavailable", str(error.exception))
            self.assertEqual(target.read_text(), "previous evidence")


if __name__ == "__main__":
    unittest.main()
