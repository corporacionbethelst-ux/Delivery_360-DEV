"""Bounded load, measured overlap and preserved failure evidence without Docker."""

import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from scripts import local_capacity_burst as burst


class CapacityBurstTests(unittest.TestCase):
    def client(self, *, error=None, status=200, milliseconds=2):
        return Mock(
            sample=lambda name: {
                "endpoint": name,
                "status": status,
                "error": error,
                "milliseconds": milliseconds,
            }
        )

    def exercise(self, *, changed=False, client=None, workers=50, max_p95_ms=None):
        before = {"orders": {"rows": 1, "sha256": "before"}}
        after = {"orders": {"rows": 2, "sha256": "after"}} if changed else before
        with patch.object(
            burst.bench, "verify_target", return_value="sha256:" + "a" * 64
        ), patch.object(
            burst.bench, "authenticated_client", return_value=client or self.client()
        ), patch.object(
            burst.bench, "snapshot", side_effect=[before, after]
        ):
            return burst.run(Mock(), workers, max_p95_ms)

    def test_invalid_options_fail_before_docker_or_http(self):
        for workers, threshold in [
            (True, None),
            (1, None),
            (51, None),
            (2.5, None),
            (2, True),
            (2, 0),
            (2, 60001),
        ]:
            with self.subTest(workers=workers, threshold=threshold), patch.object(
                burst.bench, "verify_target"
            ) as target, self.assertRaises(ValueError):
                burst.run(Mock(), workers, threshold)
            target.assert_not_called()

    def test_foreign_target_is_rejected_before_login_and_snapshots(self):
        with patch.object(
            burst.bench, "verify_target", side_effect=ValueError("foreign")
        ), patch.object(burst.bench, "authenticated_client") as login, patch.object(
            burst.bench, "snapshot"
        ) as snapshot:
            with self.assertRaises(ValueError):
                burst.run(Mock())
            login.assert_not_called()
            snapshot.assert_not_called()

    def test_fifty_workers_have_bounded_budget_and_no_capacity_or_rider_claim(self):
        report = self.exercise()
        self.assertTrue(report["passed"])
        self.assertEqual([s["requests"] for s in report["stages"]], [3, 51])
        self.assertEqual(report["workload"]["measured_requests"], 54)
        self.assertEqual(report["workload"]["authenticated_accounts"], 1)
        self.assertFalse(report["workload"]["sustained_load"])
        self.assertFalse(report["production_capacity_verified"])
        self.assertFalse(report["rider_sessions_verified"])
        self.assertIsNone(report["latency_objective"]["max_p95_ms"])
        for s in report["stages"]:
            self.assertLessEqual(
                s["observed_peak_client_calls"], s["configured_workers"]
            )
            self.assertEqual(set(s["endpoints"]), set(burst.bench.PAGE_PATHS))

    def test_peak_is_observed_overlap_not_configured_worker_count(self):
        barrier = threading.Barrier(6)
        client = self.client()

        def sample(name):
            barrier.wait(timeout=5)
            return {"endpoint": name, "status": 200, "error": None, "milliseconds": 2}

        client.sample = sample
        result = burst.stage(client, 6, 6)
        self.assertEqual(result["observed_peak_client_calls"], 6)
        self.assertEqual(result["succeeded"], 6)
        fast = burst.stage(self.client(), 50, 3)
        self.assertLessEqual(fast["observed_peak_client_calls"], 3)

    def test_rate_limit_failures_are_counted_and_cannot_pass(self):
        report = self.exercise(client=self.client(status=429, error="http_status"))
        self.assertFalse(report["passed"])
        self.assertTrue(report["protected_data_unchanged"])
        self.assertEqual(sum(s["failed"] for s in report["stages"]), 54)
        self.assertTrue(
            all(s["successful_latency_ms"] is None for s in report["stages"])
        )

    def test_business_changes_fail_even_when_all_requests_succeed(self):
        report = self.exercise(changed=True)
        self.assertFalse(report["passed"])
        self.assertNotEqual(
            report["protected_snapshots"]["before"],
            report["protected_snapshots"]["after"],
        )

    def test_explicit_latency_goal_is_enforced_without_inventing_default(self):
        report = self.exercise(workers=6, max_p95_ms=1)
        self.assertFalse(report["passed"])
        self.assertEqual(len(report["latency_objective"]["violations"]), 6)
        self.assertTrue(self.exercise(workers=6, max_p95_ms=2)["passed"])

    def test_existing_file_and_dangling_symlink_are_not_followed_or_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "report.json"
            for symlink in [False, True]:
                if symlink:
                    p.unlink()
                    p.symlink_to(Path(temp) / "missing")
                else:
                    p.write_text("preserved")
                with patch("sys.argv", ["burst", "--output", str(p)]), patch.object(
                    burst.bench.recovery, "Recovery"
                ) as tool, self.assertRaises(ValueError):
                    burst.main()
                tool.assert_not_called()

    def test_failed_report_is_written_privately_before_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "report.json"
            report = self.exercise(changed=True)
            with patch("sys.argv", ["burst", "--output", str(p)]), patch.object(
                burst.bench.recovery, "Recovery"
            ), patch.object(burst.bench, "verify_target"), patch.object(
                burst, "run", return_value=report
            ), self.assertRaises(
                SystemExit
            ):
                burst.main()
            self.assertEqual(json.loads(p.read_text()), report)
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)

    def test_real_burst_is_required_alongside_both_existing_benchmarks(self):
        import yaml

        workflow = yaml.load(
            (
                Path(__file__).resolve().parents[2] / ".github/workflows/ci-cd.yml"
            ).read_text(),
            Loader=yaml.BaseLoader,
        )
        job = workflow["jobs"]["local-functional-test"]
        step = next(s for s in job["steps"] if s.get("id") == "benchmark")
        self.assertEqual(step["timeout-minutes"], "5")
        self.assertNotIn("continue-on-error", step)
        self.assertEqual(
            step["run"].strip().splitlines(),
            [
                "python scripts/local_read_benchmark.py --wait-request-window --output browser-real/performance/read-baseline.json",
                "python scripts/local_read_benchmark.py --profile operational-pages --wait-request-window --output browser-real/performance/operational-pages.json",
                "python scripts/local_capacity_burst.py --workers 50 --wait-request-window --output browser-real/performance/capacity-burst.json",
                "python scripts/local_role_reads.py --wait-request-window --output browser-real/performance/authenticated-roles.json",
                'python scripts/local_provider_readiness.py --revision "$GITHUB_SHA" --output browser-real/providers/readiness.json',
            ],
        )


if __name__ == "__main__":
    unittest.main()
