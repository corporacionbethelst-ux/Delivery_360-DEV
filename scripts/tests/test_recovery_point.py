"""Backup age is conservative local evidence, never inferred from filesystem mtime."""
import copy
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import recovery_point as tool
from scripts.tests.test_recovery_bundle_snapshot import make_bundle

START = "2026-12-31T00:00:00+00:00"
END = "2026-12-31T00:00:10+00:00"


def capture():
    return dict(schema=1, scope="local_offline_backup_capture",
                started_at_utc=START, completed_at_utc=END, elapsed_seconds=10)


class RecoveryPointTests(unittest.TestCase):
    def test_age_uses_capture_start_instead_of_completion(self):
        result = tool.review_point({"capture_window": capture()}, "2026-12-31T00:01:00Z", 60)
        self.assertEqual(result["age_upper_bound_seconds"], "60")
        self.assertIs(result["local_age_objective_met"], True)

    def test_microsecond_over_goal_is_not_rounded_into_success(self):
        result = tool.review_point({"capture_window": capture()}, "2026-12-31T00:01:00.000001Z", 60)
        self.assertEqual(result["age_upper_bound_seconds"], "60.000001")
        self.assertIs(result["local_age_objective_met"], False)

    def test_no_objective_is_invented(self):
        result = tool.review_point({"capture_window": capture()}, END)
        self.assertIsNone(result["maximum_age_seconds"])
        self.assertIsNone(result["local_age_objective_met"])

    def test_legacy_capture_is_unknown_even_with_an_objective(self):
        result = tool.review_point({}, END, 60)
        self.assertIs(result["capture_available"], False)
        self.assertIsNone(result["age_upper_bound_seconds"])
        self.assertIsNone(result["local_age_objective_met"])

    def test_local_age_never_approves_production_or_a_backup_schedule(self):
        result = tool.review_point({"capture_window": capture()}, END, 60)
        for key in ("transaction_loss_measured", "backup_schedule_verified", "offsite_copy_verified",
                    "authenticity_verified", "production_rpo_verified", "production_rto_verified", "changes_readiness"):
            self.assertIs(result[key], False)

    def test_reference_before_capture_completion_is_rejected(self):
        with self.assertRaises(ValueError):
            tool.review_point({"capture_window": capture()}, START, 60)

    def test_non_utc_or_naive_reference_is_rejected(self):
        for stamp in ("2026-12-31T00:01:00", "2026-12-31T00:01:00-04:00", "private"):
            with self.assertRaises(ValueError):
                tool.review_point({}, stamp)

    def test_clock_reversal_and_wall_clock_jump_are_rejected(self):
        for changed in ({"completed_at_utc": "2026-12-30T23:59:59Z"}, {"elapsed_seconds": 1}):
            data = {**capture(), **changed}
            with self.assertRaises(ValueError):
                tool.validate_capture(data)

    def test_nonfinite_and_boolean_durations_are_rejected(self):
        for value in (True, float("nan"), float("inf"), -1):
            with self.assertRaises(ValueError):
                tool.validate_capture({**capture(), "elapsed_seconds": value})

    def test_objectives_are_explicit_bounded_whole_seconds(self):
        for value in (True, 0, -1, 2592001, "60", 60.5):
            with self.assertRaises(ValueError):
                tool.review_point({}, END, value)

    def test_input_manifest_remains_unchanged(self):
        data = {"capture_window": capture()}
        before = copy.deepcopy(data)
        tool.review_point(data, END, 60)
        self.assertEqual(data, before)

    def test_capture_clock_records_monotonic_duration_once(self):
        clock = iter((100, 110))
        now = iter((datetime.fromisoformat(START), datetime.fromisoformat(END)))
        timer = tool.CaptureClock(clock=lambda: next(clock), now=lambda: next(now))
        self.assertEqual(timer.finish(), capture())
        with self.assertRaises(ValueError):
            timer.finish()

    def test_capture_clock_rejects_reversed_monotonic_source(self):
        clock = iter((100, 99))
        timer = tool.CaptureClock(clock=lambda: next(clock), now=lambda: datetime.now(timezone.utc))
        with self.assertRaises(ValueError):
            timer.finish()

    def test_cli_binds_manifest_preserves_failed_goal_and_private_output(self):
        from scripts.recovery_bundle import read_bundle
        with tempfile.TemporaryDirectory() as directory:
            path, manifest = make_bundle(directory)
            manifest["capture_window"] = capture()
            (path / "manifest.json").write_text(json.dumps(manifest))
            digest = read_bundle(path).manifest_sha256
            output = Path(directory) / "report.json"
            argv = ["recovery_point", str(path), "--expected-manifest-sha256", digest,
                    "--reference-utc", "2026-12-31T00:02:00Z",
                    "--maximum-age-seconds", "60", "--output", str(output)]
            with patch("sys.argv", argv), patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit) as error:
                tool.main()
            self.assertEqual(error.exception.code, 2)
            self.assertIs(json.loads(output.read_text())["local_age_objective_met"], False)
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            original = output.read_bytes()
            with patch("sys.argv", argv), patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit):
                tool.main()
            self.assertEqual(output.read_bytes(), original)

    def test_cli_mismatched_manifest_hash_produces_no_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _ = make_bundle(directory)
            output = Path(directory) / "report.json"
            argv = ["point", str(path), "--expected-manifest-sha256", "sha256:" + "0" * 64,
                    "--reference-utc", END, "--output", str(output)]
            with patch("sys.argv", argv), patch("sys.stderr", new=io.StringIO()) as stderr, self.assertRaises(SystemExit):
                tool.main()
            self.assertFalse(output.exists())
            self.assertNotIn(str(path), stderr.getvalue())
