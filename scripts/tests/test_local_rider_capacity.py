"""Bounded identities, non-vacuous ownership, cleanup and truthful capacity evidence."""

import json, threading, unittest
from unittest.mock import Mock, patch
from scripts import local_rider_capacity as cap


def uid(n):
    return f"00000000-0000-4000-a000-{n:012d}"


def sessions():
    return [
        dict(
            slot=i,
            user_id=uid(i + 1),
            rider_id=uid(i + 101),
            order_id=uid(i + 201),
            access_token=f"private-token-{i}",
        )
        for i in range(50)
    ]


class CapacityTests(unittest.TestCase):
    def transport(self, path, form=None, *, bad=None):
        s = self.session
        if path == "/api/v1/auth/me":
            return 200, {"id": s["user_id"], "role": "REPARTIDOR"}, None
        if path == self.foreign_path:
            return (200 if bad == "foreign" else 403), None, "http_status"
        if bad == "429":
            return 429, None, "http_status"
        if path == cap.roles.PROFILE:
            return (
                200,
                dict(
                    id=s["rider_id"],
                    user_id=s["user_id"],
                    status="ACTIVO",
                    is_online=True,
                ),
                None,
            )
        owner = uid(999) if bad == "owner" else s["rider_id"]
        items = (
            []
            if bad == "empty"
            else [
                dict(
                    id=s["order_id"],
                    rider_id=owner,
                    assigned_rider_id=owner,
                    customer_phone="private-phone",
                )
            ]
        )
        return (
            200,
            dict(
                total=len(items),
                limit=20,
                offset=0,
                items=items,
                owner_rider_id=s["rider_id"],
            ),
            None,
        )

    def exercise(
        self,
        *,
        bad=None,
        changed=False,
        cleanup_fail=False,
        seed_fail=False,
        threshold=None,
    ):
        before = {"orders": {"rows": 1, "sha256": "before"}}
        after = {"orders": {"rows": 2, "sha256": "after"}} if changed else before
        tool = Mock(source={"api_port": 12345, "instance": "a" * 16})
        commands = []

        def command(tool, action, run_id):
            commands.append(action)
            if action == "seed":
                if seed_fail:
                    raise ValueError("private-token")
                return {"sessions": sessions()}
            if cleanup_fail:
                raise ValueError("private-cleanup")
            return {"remaining_fixture_rows": 0}

        case = self

        def request(client, path, form=None):
            return case.transport.__func__(client, path, form, bad=bad)

        with patch.object(
            cap.bench, "verify_target", return_value="sha256:" + "a" * 64
        ), patch.object(cap, "snapshot", side_effect=[before, after]), patch.object(
            cap, "fixture_command", side_effect=command
        ), patch.object(
            cap.RiderClient, "request", request
        ):
            report = cap.run(tool, rounds=1, max_p95_ms=threshold)
        self.assertEqual(commands, ["seed", "cleanup"])
        return report

    def test_fifty_distinct_http_sessions_nonempty_orders_and_privacy(self):
        report = self.exercise()
        self.assertTrue(report["passed"])
        self.assertEqual(report["authenticated_accounts"], 50)
        self.assertEqual([s["requests"] for s in report["stages"]], [100, 100])
        self.assertEqual(report["foreign_order_checks"]["statuses"], [403] * 50)
        self.assertTrue(
            report["fixtures_removed"] and report["original_data_unchanged"]
        )
        self.assertFalse(report["production_capacity_verified"])
        self.assertEqual(report["workload"]["login_requests"], 0)
        self.assertTrue(report["workload"]["fixture_jwt_issuance"])
        self.assertFalse(report["workload"]["sustained_load"])
        raw = json.dumps(report)
        for private in ["private-token", "private-phone", uid(1), uid(101)]:
            self.assertNotIn(private, raw)
        for stage in report["stages"]:
            self.assertEqual({s["slot"] for s in stage["samples"]}, set(range(50)))
            self.assertEqual(set(stage["endpoints"]), set(cap.PATHS))

    def test_foreign_target_rejected_before_fixture_or_snapshot(self):
        with patch.object(
            cap.bench, "verify_target", side_effect=ValueError("foreign")
        ), patch.object(cap, "fixture_command") as seed, patch.object(
            cap, "snapshot"
        ) as snap:
            with self.assertRaises(ValueError):
                cap.run(Mock())
            seed.assert_not_called()
            snap.assert_not_called()

    def test_invalid_options_rejected_before_docker(self):
        for rounds, threshold in [
            (0, None),
            (6, None),
            (True, None),
            (1, True),
            (1, 0),
            (1, 60001),
        ]:
            with self.subTest(rounds=rounds, threshold=threshold), patch.object(
                cap.bench, "verify_target"
            ) as target:
                with self.assertRaises(ValueError):
                    cap.run(Mock(), rounds, threshold)
                target.assert_not_called()

    def test_sessions_require_exactly_fifty_unique_users_profiles_orders_and_tokens(
        self,
    ):
        for field in ["user_id", "rider_id", "order_id", "access_token"]:
            values = sessions()
            values[1][field] = values[0][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                cap.validate_sessions(values)
        for value in [None, [], sessions()[:-1], sessions() + sessions()[:1]]:
            with self.assertRaises(ValueError):
                cap.validate_sessions(value)

    def test_invalid_session_slots_fields_and_ids_are_rejected(self):
        for field, value in [
            ("slot", True),
            ("slot", 7),
            ("rider_id", "bad"),
            ("user_id", None),
            ("access_token", ""),
        ]:
            values = sessions()
            values[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                cap.validate_sessions(values)
        values = sessions()
        values[0]["unexpected"] = "private"
        with self.assertRaises(ValueError):
            cap.validate_sessions(values)

    def test_ownership_alias_conflicts_and_empty_catalogs_are_failures(self):
        for bad in ["owner", "empty"]:
            with self.subTest(bad=bad):
                result = self.exercise(bad=bad)
                self.assertFalse(result["passed"])
                self.assertEqual(sum(s["failed"] for s in result["stages"]), 100)
                self.assertTrue(result["fixtures_removed"])

    def test_foreign_order_success_and_rate_limit_rejections_fail_explicitly(self):
        for bad in ["foreign", "429"]:
            with self.subTest(bad=bad):
                result = self.exercise(bad=bad)
                self.assertFalse(result["passed"])
                self.assertTrue(result["fixtures_removed"])
                if bad == "429":
                    self.assertEqual(sum(s["failed"] for s in result["stages"]), 200)
                else:
                    self.assertFalse(result["foreign_order_checks"]["all_denied"])

    def test_seed_output_lost_still_attempts_cleanup_and_sanitizes_error(self):
        result = self.exercise(seed_fail=True)
        self.assertFalse(result["passed"])
        self.assertTrue(result["fixtures_removed"])
        self.assertEqual(result["scenario_error"], "probe_failed")
        self.assertNotIn("private-token", json.dumps(result))

    def test_cleanup_failure_and_original_row_changes_cannot_pass(self):
        for options in [dict(cleanup_fail=True), dict(changed=True)]:
            with self.subTest(options=options):
                self.assertFalse(self.exercise(**options)["passed"])

    def test_threshold_is_inclusive_and_applies_per_endpoint_in_each_stage(self):
        def sample(client, name):
            return dict(
                endpoint=name,
                slot=client.session["slot"],
                status=200,
                error=None,
                milliseconds=10,
            )

        with patch.object(cap.RiderClient, "sample", sample):
            self.assertTrue(self.exercise(threshold=10)["passed"])
            failed = self.exercise(threshold=9)
            self.assertFalse(failed["passed"])
            self.assertEqual(len(failed["latency_objective"]["violations"]), 4)

    def test_all_transport_errors_count_without_exception_text(self):
        with patch.object(cap.RiderClient, "request", side_effect=ValueError("secret")):
            sample = cap.RiderClient(12345, sessions()[0], uid(202)).sample("profile")
        self.assertEqual(sample["error"], "transport")
        self.assertIsNone(sample["status"])
        self.assertNotIn("secret", json.dumps(sample))

    def test_stage_counts_every_identity_and_reports_measured_overlap(self):
        barrier = threading.Barrier(5)
        clients = [
            Mock(
                sample=lambda name, i=i: (
                    barrier.wait(timeout=5),
                    dict(endpoint=name, slot=i, status=200, error=None, milliseconds=2),
                )[1]
            )
            for i in range(5)
        ]
        result = cap.stage(clients, 5, 1)
        self.assertEqual(result["requests"], 10)
        self.assertEqual(result["observed_peak_client_calls"], 5)
        self.assertEqual({s["slot"] for s in result["samples"]}, set(range(5)))

    def test_client_allowlist_rejects_arbitrary_paths_before_http(self):
        client = cap.RiderClient(12345, sessions()[0], uid(202))
        for path in [
            "https://example.invalid",
            "/api/v1/orders",
            "/api/v1/riders/other",
            "/api/v1/auth/login",
        ]:
            with self.assertRaises(ValueError):
                client.request(path)
        with self.assertRaises(ValueError):
            client.request(cap.roles.PROFILE, {"password": "private"})

    def test_snapshot_requires_all_protected_tables(self):
        tool = Mock()
        tool.source_tables.return_value = {"orders": {}}
        with self.assertRaises(ValueError):
            cap.snapshot(tool)
        tool.source_tables.return_value = {
            name: {"rows": 0, "sha256": "x"} for name in cap.PROTECTED
        }
        self.assertEqual(set(cap.snapshot(tool)), set(cap.PROTECTED))

    def test_fixture_command_uses_stdin_and_verified_api_service(self):
        tool = Mock(
            source={"instance": "a" * 16},
            docker=["docker"],
            compose=["docker", "compose", "-p", "owned"],
        )
        tool.run.return_value = b'CAPACITY174:{"remaining_fixture_rows":0}\n'
        result = cap.fixture_command(tool, "cleanup", uid(1))
        self.assertEqual(result, {"remaining_fixture_rows": 0})
        args = tool.run.call_args
        self.assertEqual(
            args.args[0][:7], ["compose", "-p", "owned", "exec", "-T", "api", "python"]
        )
        self.assertEqual(json.loads(args.kwargs["data"])["run_id"], uid(1))
        self.assertNotIn(uid(1), " ".join(args.args[0]))

    def test_fixture_guard_rejects_production_and_malformed_commands(self):
        data = {"action": "seed", "run_id": uid(1), "instance": "a" * 16}
        self.assertEqual(str(cap.fixture.validate_context(data, "testing")), uid(1))
        for env in ["production", "development", None]:
            with self.assertRaises(ValueError):
                cap.fixture.validate_context(data, env)
        for field, value in [
            ("action", "truncate"),
            ("run_id", "bad"),
            ("run_id", None),
            ("instance", "foreign"),
            ("instance", "A" * 16),
        ]:
            invalid = {**data, field: value}
            with self.assertRaises(ValueError):
                cap.fixture.validate_context(invalid, "testing")
        compile(cap.fixture.SCRIPT, "capacity_fixture", "exec")

    def test_cleanup_output_requires_exact_integer_zero(self):
        for value in [False, 0.0, "0", 1, None]:
            with self.subTest(value=value), patch.object(
                cap.bench, "verify_target"
            ), patch.object(cap, "snapshot", return_value={"orders": {}}), patch.object(
                cap, "measure", return_value={"passed": True}
            ), patch.object(
                cap,
                "fixture_command",
                side_effect=[
                    {"sessions": sessions()},
                    {"remaining_fixture_rows": value},
                ],
            ):
                self.assertFalse(cap.run(Mock(source={"api_port": 12345}))["passed"])

    def test_snapshot_failure_preserves_a_safe_failed_report(self):
        with patch.object(cap.bench, "verify_target"), patch.object(
            cap, "snapshot", side_effect=[{"orders": {}}, ValueError("private-failure")]
        ), patch.object(cap, "measure", return_value={"passed": True}), patch.object(
            cap,
            "fixture_command",
            side_effect=[{"sessions": sessions()}, {"remaining_fixture_rows": 0}],
        ):
            result = cap.run(Mock(source={"api_port": 12345}))
        self.assertFalse(result["passed"])
        self.assertTrue(result["fixtures_removed"])
        self.assertIsNone(result["protected_snapshots"]["after"])
        self.assertNotIn("private-failure", json.dumps(result, default=str))

    def test_fixture_protocol_handles_noise_duplicate_frames_and_safe_errors(self):
        tool = Mock(
            source={"instance": "a" * 16},
            docker=["docker"],
            compose=["docker", "compose"],
        )
        tool.run.return_value = (
            b'library-noise\nCAPACITY174:{"remaining_fixture_rows":0}\n'
        )
        self.assertEqual(
            cap.fixture_command(tool, "cleanup", uid(1)), {"remaining_fixture_rows": 0}
        )
        for raw, code in [
            (b"not-json", "fixture_output_invalid"),
            (b"CAPACITY174:{}\nCAPACITY174:{}", "fixture_output_invalid"),
            (b'CAPACITY174:{"fixture_error":"marker_mismatch"}', "marker_mismatch"),
            (b'CAPACITY174:{"fixture_error":"private-secret"}', "fixture_failed"),
        ]:
            tool.run.return_value = raw
            with self.subTest(code=code), self.assertRaises(
                cap.FixtureFailure
            ) as error:
                cap.fixture_command(tool, "cleanup", uid(1))
            self.assertEqual(error.exception.code, code)
            self.assertNotIn("private-secret", str(error.exception))
