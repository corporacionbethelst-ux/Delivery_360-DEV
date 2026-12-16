"""Pacing, ownership, bounded samples, cleanup and truthful sustained-read reports."""

import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from scripts import local_rider_sustained as load
from scripts.tests.test_local_rider_capacity import sessions, uid
from scripts.tests import test_local_rider_capacity as capacity_cases


class Clock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, duration):
        assert 0 < duration <= 1
        self.sleeps.append(duration)
        self.now += duration


def batch(milliseconds=1):
    samples = [
        dict(
            endpoint=name, slot=slot, status=200, error=None, milliseconds=milliseconds
        )
        for name in load.cap.PATHS
        for slot in range(50)
    ]
    return dict(
        configured_workers=50,
        rounds=1,
        observed_peak_client_calls=50,
        **load.cap.bench.summarize(samples, 0.1),
        endpoints={
            name: load.cap.bench.summarize(
                [s for s in samples if s["endpoint"] == name], 0.1
            )
            for name in load.cap.PATHS
        },
        samples=samples,
    )


class SustainedTests(unittest.TestCase):
    def exercise(
        self,
        *,
        bad=None,
        changed=False,
        after_error=False,
        seed_error=False,
        cleanup_value=0,
        cleanup_error=False,
        stage=None,
        duration=30,
        interval=10,
        threshold=2000,
        supplied_sessions=None,
        commands_sink=None,
    ):
        clock = Clock()
        before = {"users": {"rows": 2, "sha256": "original"}}
        after = {"users": {"rows": 3, "sha256": "changed"}} if changed else before
        tool = Mock(source=dict(api_port=12345, instance="a" * 16))
        commands = [] if commands_sink is None else commands_sink

        def command(tool, action, run_id):
            commands.append(action)
            if action == "seed":
                if seed_error:
                    raise load.cap.FixtureFailure("fixture_output_invalid")
                return dict(
                    sessions=(
                        sessions() if supplied_sessions is None else supplied_sessions
                    )
                )
            if cleanup_error:
                raise ValueError("private-token-secret")
            return dict(remaining_fixture_rows=cleanup_value)

        def request(client, path, form=None):
            if bad == "identity" and path == "/api/v1/auth/me":
                return 200, dict(id=uid(999), role="REPARTIDOR"), None
            if bad == "transport" and path in load.cap.PATHS.values():
                raise RuntimeError("private-token-secret")
            return capacity_cases.CapacityTests.transport(client, path, form, bad=bad)

        def staged(*args):
            return stage(clock) if stage else batch()

        with patch.object(
            load.cap.bench, "verify_target", return_value="sha256:" + "a" * 64
        ), patch.object(
            load.cap,
            "snapshot",
            side_effect=[
                before,
                ValueError("private-snapshot") if after_error else after,
            ],
        ), patch.object(
            load.cap, "fixture_command", side_effect=command
        ), patch.object(
            load.cap.RiderClient, "request", request
        ):
            if stage:
                with patch.object(load.cap, "stage", side_effect=staged):
                    result = load.run(
                        tool,
                        duration,
                        interval,
                        threshold,
                        clock=clock,
                        sleep=clock.sleep,
                    )
            else:
                result = load.run(
                    tool, duration, interval, threshold, clock=clock, sleep=clock.sleep
                )
        self.assertEqual(commands, ["seed", "cleanup"])
        return result, clock

    def test_nominal_reads_have_distinct_sessions_real_pacing_and_private_report(self):
        result, clock = self.exercise()
        self.assertTrue(result["passed"])
        self.assertEqual(result["authenticated_accounts"], 50)
        self.assertEqual(result["completed_rounds"], 4)
        self.assertEqual(result["summary"]["requests"], 400)
        self.assertEqual(result["measured_elapsed_seconds"], 30)
        self.assertEqual(
            [r["started_offset_seconds"] for r in result["rounds"]], [0, 10, 20, 30]
        )
        self.assertEqual(sum(clock.sleeps), 30)
        self.assertFalse(result["production_capacity_verified"])
        self.assertFalse(result["sustained_business_load_verified"])
        self.assertFalse(result["workload"]["business_writes"])
        self.assertTrue(result["workload"]["sustained_reads"])
        self.assertEqual(result["foreign_order_checks"]["statuses"], [403] * 50)
        for row in result["rounds"]:
            self.assertEqual({s["slot"] for s in row["samples"]}, set(range(50)))
            self.assertEqual(len(row["samples"]), 100)
        raw = json.dumps(result)
        for private in ["private-token", "private-phone", uid(1), uid(101)]:
            self.assertNotIn(private, raw)

    def test_ci_profile_is_thirteen_rounds_and_thirteen_hundred_reads(self):
        result, _ = self.exercise(duration=120, interval=10)
        self.assertTrue(result["passed"])
        self.assertEqual(result["completed_rounds"], 13)
        self.assertEqual(result["summary"]["requests"], 1300)
        self.assertEqual(result["summary"]["succeeded"], 1300)
        self.assertEqual(result["measured_elapsed_seconds"], 120)
        self.assertEqual({s["requests"] for s in result["endpoints"].values()}, {650})

    def test_invalid_options_reject_before_network_or_fixture(self):
        for duration, interval, threshold in [
            (True, 10, 2000),
            (29, 10, None),
            (301, 10, None),
            (30, True, None),
            (30, 4, None),
            (30, 31, None),
            (31, 10, None),
            (30, 10, True),
            (30, 10, 0),
        ]:
            with self.subTest(duration=duration, interval=interval), patch.object(
                load.cap.bench, "verify_target"
            ) as target:
                with self.assertRaises(ValueError):
                    load.run(Mock(), duration, interval, threshold)
                target.assert_not_called()

    def test_unmarked_lab_rejected_before_snapshots_or_seed(self):
        with patch.object(
            load.cap.bench, "verify_target", side_effect=ValueError("foreign")
        ), patch.object(load.cap, "snapshot") as snap, patch.object(
            load.cap, "fixture_command"
        ) as command:
            with self.assertRaises(ValueError):
                load.run(Mock())
            snap.assert_not_called()
            command.assert_not_called()

    def test_identity_mismatch_prevents_measured_reads_and_still_cleans(self):
        result, _ = self.exercise(bad="identity")
        self.assertFalse(result["passed"])
        self.assertEqual(result["scenario_error"], "identity_failed")
        self.assertTrue(result["fixtures_removed"])
        self.assertNotIn("rounds", result)

    def test_foreign_owner_read_must_be_forbidden(self):
        result, _ = self.exercise(bad="foreign")
        self.assertFalse(result["passed"])
        self.assertEqual(result["scenario_error"], "foreign_owner_not_denied")
        self.assertNotIn("rounds", result)

    def test_http429_is_failure_and_does_not_launch_another_round(self):
        result, clock = self.exercise(bad="429")
        self.assertFalse(result["passed"])
        self.assertEqual(result["completed_rounds"], 1)
        self.assertEqual(result["measurement_error"], "round_failed")
        self.assertFalse(clock.sleeps)

    def test_zero_elapsed_failure_keeps_samples_without_fabricated_rate(self):
        result, _ = self.exercise(bad="429")
        self.assertFalse(result["passed"])
        self.assertEqual(result["summary"]["requests"], 100)
        self.assertIsNone(result["summary"]["completed_requests_per_second"])

    def test_nonempty_owned_page_is_required(self):
        result, _ = self.exercise(bad="empty")
        self.assertFalse(result["passed"])
        self.assertEqual(result["measurement_error"], "round_failed")

    def test_wrong_owner_cannot_be_counted_as_success(self):
        result, _ = self.exercise(bad="owner")
        self.assertFalse(result["passed"])
        self.assertTrue(result["summary"]["failed"])

    def test_transport_errors_do_not_leak_details_or_pass(self):
        result, _ = self.exercise(bad="transport")
        self.assertFalse(result["passed"])
        self.assertNotIn("private-token", json.dumps(result))

    def test_latency_gate_applies_to_each_endpoint_each_round(self):
        result, _ = self.exercise(stage=lambda clock: batch(2001))
        self.assertFalse(result["passed"])
        self.assertEqual(result["measurement_error"], "latency_objective_failed")
        self.assertEqual(result["completed_rounds"], 1)

    def test_overrun_fails_instead_of_catching_up(self):
        def slow(clock):
            clock.now += 11
            return batch()

        result, clock = self.exercise(stage=slow)
        self.assertFalse(result["passed"])
        self.assertEqual(result["measurement_error"], "cadence_overrun")
        self.assertEqual(result["completed_rounds"], 1)
        self.assertFalse(clock.sleeps)

    def test_time_budget_stops_before_more_batches(self):
        def slow(clock):
            clock.now += 41
            return batch()

        result, _ = self.exercise(stage=slow)
        self.assertFalse(result["passed"])
        self.assertEqual(result["measurement_error"], "time_budget_exceeded")
        self.assertEqual(result["completed_rounds"], 1)

    def test_round_completion_does_not_shorten_start_to_start_interval(self):
        def sample(clock):
            clock.now += 0.5
            return batch()

        result, _ = self.exercise(stage=sample)
        self.assertTrue(result["passed"])
        self.assertEqual(
            [r["started_offset_seconds"] for r in result["rounds"]], [0, 10, 20, 30]
        )
        self.assertEqual(result["measured_elapsed_seconds"], 30.5)

    def test_invalid_or_duplicate_sessions_are_not_measured(self):
        values = sessions()
        values[-1]["access_token"] = values[0]["access_token"]
        result, _ = self.exercise(supplied_sessions=values)
        self.assertFalse(result["passed"])
        self.assertNotIn("rounds", result)
        self.assertNotIn("private-token", json.dumps(result))

    def test_lost_seed_output_still_attempts_owned_cleanup(self):
        result, _ = self.exercise(seed_error=True)
        self.assertFalse(result["passed"])
        self.assertTrue(result["fixtures_removed"])
        self.assertEqual(result["scenario_error"], "fixture_output_invalid")

    def test_cleanup_requires_exact_integer_zero(self):
        for value in [False, 0.0, "0", 1, None]:
            with self.subTest(value=value):
                result, _ = self.exercise(cleanup_value=value)
                self.assertFalse(result["passed"])
                self.assertFalse(result["fixtures_removed"])

    def test_cleanup_error_prevents_pass_and_redacts_diagnostics(self):
        result, _ = self.exercise(cleanup_error=True)
        self.assertFalse(result["passed"])
        self.assertEqual(result["cleanup_error"], "cleanup_failed")
        self.assertNotIn("private-token", json.dumps(result))

    def test_original_data_changes_prevent_pass(self):
        result, _ = self.exercise(changed=True)
        self.assertFalse(result["passed"])
        self.assertFalse(result["original_data_unchanged"])

    def test_unavailable_final_snapshot_is_failure(self):
        result, _ = self.exercise(after_error=True)
        self.assertFalse(result["passed"])
        self.assertIsNone(result["protected_snapshots"]["after"])
        self.assertNotIn("private-snapshot", json.dumps(result))

    def test_keyboard_interrupt_cleans_before_propagating(self):
        def interrupt(clock):
            raise KeyboardInterrupt()

        commands = []
        with self.assertRaises(KeyboardInterrupt):
            self.exercise(stage=interrupt, commands_sink=commands)
        self.assertEqual(commands, ["seed", "cleanup"])

    def test_cli_does_not_overwrite_existing_report(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text("original")
            with patch("sys.argv", ["load", "--output", str(path)]), patch.object(
                load.cap.bench.recovery, "Recovery"
            ) as tool:
                with self.assertRaises(ValueError):
                    load.main()
                tool.assert_not_called()
                self.assertEqual(path.read_text(), "original")
