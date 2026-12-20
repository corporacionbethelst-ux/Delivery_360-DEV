"""No download retry may become a retry of a business or container operation."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from scripts import ci_test_dependencies as subject


class DependencyTests(unittest.TestCase):
    def runner(self, failures=()):
        responses = iter(failures)
        calls = []

        def run(args):
            calls.append(args)
            if args[1] == "pull":
                value = next(responses, (0, ""))
                if isinstance(value, Exception):
                    raise value
                return value
            image = args[-1].split(":", 1)[0]
            return 0, json.dumps([image + "@sha256:" + "a" * 64])

        return run, calls

    def test_success_requires_pull_and_digest_inspection_for_both_dependencies(self):
        run, calls = self.runner()
        report = subject.prepare(
            runner=run, wait=lambda _: self.fail("No wait"), notify=lambda _: None
        )
        self.assertEqual(len(calls), 4)
        self.assertEqual(
            [x["reference"] for x in report["dependencies"]], list(subject.IMAGES)
        )
        self.assertTrue(all(x["attempts"] == 1 for x in report["dependencies"]))
        self.assertFalse(report["container_start_retried"])
        self.assertFalse(report["application_deployed"])
        self.assertTrue(all(call[1] in {"pull", "image"} for call in calls))

    def test_timeout_is_retried_and_observed_with_bounded_backoff(self):
        run, calls = self.runner(
            [
                (1, "Client.Timeout exceeded while awaiting headers"),
                (1, "503 service unavailable"),
            ]
        )
        waits = []
        report = subject.prepare(runner=run, wait=waits.append, notify=lambda _: None)
        self.assertEqual(waits, [1, 2])
        self.assertEqual(report["dependencies"][0]["attempts"], 3)
        self.assertEqual(report["dependencies"][0]["retries"], 2)
        self.assertEqual(len(calls), 6)

    def test_subprocess_deadline_is_retried_only_for_pull(self):
        run, calls = self.runner([subprocess.TimeoutExpired(["docker"], 45)])
        waits = []
        report = subject.prepare(runner=run, wait=waits.append, notify=lambda _: None)
        self.assertEqual(waits, [1])
        self.assertEqual(report["dependencies"][0]["attempts"], 2)

    def test_exhausted_timeout_stops_without_inspection_or_second_image(self):
        run, calls = self.runner([(1, "i/o timeout")] * 3)
        waits = []
        with self.assertRaises(ValueError):
            subject.prepare(runner=run, wait=waits.append, notify=lambda _: None)
        self.assertEqual(waits, [1, 2])
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(c[-1] == subject.IMAGES[0] for c in calls))

    def test_auth_and_certificate_errors_take_precedence_over_timeout_words(self):
        for message in [
            "unauthorized: timeout exceeded",
            "x509: i/o timeout",
            "pull access denied; 503 service unavailable",
            "manifest unknown; unexpected EOF",
        ]:
            with self.subTest(message=message):
                run, calls = self.runner([(1, message)])
                with self.assertRaises(ValueError):
                    subject.prepare(
                        runner=run,
                        wait=lambda _: self.fail("No retry"),
                        notify=lambda _: None,
                    )
                self.assertEqual(len(calls), 1)

    def test_unrecognized_failure_does_not_retry(self):
        run, calls = self.runner([(1, "private arbitrary diagnostic")])
        with self.assertRaises(ValueError):
            subject.prepare(
                runner=run, wait=lambda _: self.fail("No retry"), notify=lambda _: None
            )
        self.assertEqual(len(calls), 1)

    def test_inspection_failure_is_not_retried(self):
        calls = []

        def run(args):
            calls.append(args)
            return (0, "") if args[1] == "pull" else (1, "timeout exceeded")

        with self.assertRaises(ValueError):
            subject.prepare(
                runner=run, wait=lambda _: self.fail("No retry"), notify=lambda _: None
            )
        self.assertEqual(len(calls), 2)

    def test_inspection_timeout_is_not_retried(self):
        calls = []

        def run(args):
            calls.append(args)
            if args[1] == "pull":
                return 0, ""
            raise subprocess.TimeoutExpired(["docker"], 45)

        with self.assertRaises(subprocess.TimeoutExpired):
            subject.prepare(
                runner=run, wait=lambda _: self.fail("No retry"), notify=lambda _: None
            )
        self.assertEqual(len(calls), 2)

    def test_boolean_return_code_cannot_be_success(self):
        run, calls = self.runner([(False, "")])
        with self.assertRaises(ValueError):
            subject.prepare(runner=run, notify=lambda _: None)

    def test_cancellation_is_not_converted_to_retry(self):
        def run(args):
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            subject.prepare(
                runner=run, wait=lambda _: self.fail("No retry"), notify=lambda _: None
            )

    def test_logs_do_not_include_raw_errors_or_subprocess_timeout_details(self):
        run, calls = self.runner([(1, "private-password: i/o timeout")])
        messages = []
        report = subject.prepare(
            runner=run, wait=lambda _: None, notify=messages.append
        )
        self.assertNotIn("private-password", json.dumps(messages) + json.dumps(report))

    def test_digest_must_identify_expected_repository(self):
        for output in [
            "null",
            "[]",
            "{}",
            "[true]",
            json.dumps(["other@sha256:" + "a" * 64]),
            json.dumps(["redis@latest"]),
            json.dumps(["redis@sha256:" + "A" * 64]),
            json.dumps(["redis@sha256:" + "a" * 64, "redis@sha256:" + "b" * 64]),
        ]:
            with self.subTest(output=output), self.assertRaises(ValueError):
                subject.digest_for("redis:7-alpine", output)

    def test_explicit_official_docker_hub_namespace_is_recognized(self):
        for prefix in ["redis", "docker.io/redis", "docker.io/library/redis"]:
            with self.subTest(prefix=prefix):
                self.assertEqual(
                    subject.digest_for(
                        "redis:7-alpine", json.dumps([prefix + "@sha256:" + "a" * 64])
                    ),
                    "sha256:" + "a" * 64,
                )

    def test_duplicate_identical_digest_is_not_ambiguous(self):
        value = "redis@sha256:" + "a" * 64
        self.assertEqual(
            subject.digest_for("redis:7-alpine", json.dumps([value, value])),
            "sha256:" + "a" * 64,
        )

    def test_execute_applies_deadline_and_private_output_bound(self):
        with patch.object(subject.subprocess, "run") as run:
            run.return_value.returncode = 0
            code, body = subject.execute(
                ["docker", "pull", "--quiet", subject.IMAGES[0]]
            )
        self.assertEqual(code, 0)
        self.assertEqual(body, "")
        self.assertEqual(run.call_args.kwargs["timeout"], 45)
        self.assertFalse(run.call_args.kwargs["check"])

    def test_execute_rejects_oversized_output(self):
        def run(args, **options):
            options["stderr"].write(b"x" * (subject.MAX_OUTPUT + 1))
            return type("Result", (), {"returncode": 1})()

        with patch.object(
            subject.subprocess, "run", side_effect=run
        ), self.assertRaises(ValueError):
            subject.execute(["docker", "pull", "--quiet", subject.IMAGES[0]])

    def test_cli_writes_only_a_complete_new_report(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "report.json"
            report = dict(schema=1, dependencies=[])
            with patch.object(subject, "prepare", return_value=report):
                subject.main(["--output", str(target)])
            self.assertEqual(json.loads(target.read_text()), report)
            with patch.object(subject, "prepare") as prepare, self.assertRaises(
                SystemExit
            ):
                subject.main(["--output", str(target)])
            prepare.assert_not_called()
            self.assertEqual(json.loads(target.read_text()), report)

    def test_cli_keeps_private_failure_out_of_error_and_leaves_no_report(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "report.json"
            with patch.object(
                subject, "prepare", side_effect=RuntimeError("private-token")
            ), self.assertRaises(SystemExit) as error:
                subject.main(["--output", str(target)])
            self.assertEqual(str(error.exception), "CI dependency preparation failed")
            self.assertFalse(target.exists())

    def test_cli_rejects_dangling_symlink_without_pulling(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "report.json"
            target.symlink_to(Path(folder) / "absent")
            with patch.object(subject, "prepare") as prepare, self.assertRaises(
                SystemExit
            ):
                subject.main(["--output", str(target)])
            prepare.assert_not_called()
            self.assertTrue(target.is_symlink())


class WorkflowDependencyTests(unittest.TestCase):
    def steps(self):
        import yaml

        root = Path(__file__).resolve().parents[2]
        return yaml.load(
            (root / ".github/workflows/ci-cd.yml").read_text(), Loader=yaml.BaseLoader
        )["jobs"]["backend-container"]["steps"]

    def test_preparation_precedes_startup_and_has_an_explicit_time_bound(self):
        steps = self.steps()
        prepare = next(
            i
            for i, s in enumerate(steps)
            if s.get("name") == "Prepare isolated test images with bounded pull retries"
        )
        start = next(
            i
            for i, s in enumerate(steps)
            if s.get("name") == "Start isolated database and Redis test containers"
        )
        self.assertLess(prepare, start)
        self.assertEqual(steps[prepare]["timeout-minutes"], "7")
        self.assertNotIn("continue-on-error", steps[prepare])
        self.assertEqual(
            steps[prepare]["run"],
            "python scripts/ci_test_dependencies.py --output ci-test-dependency-pulls.json",
        )

    def test_startup_cannot_trigger_another_implicit_pull(self):
        run = next(
            s["run"]
            for s in self.steps()
            if s.get("name") == "Start isolated database and Redis test containers"
        )
        self.assertEqual(run.count("docker run --pull=never"), 2)
        self.assertIn("pg_isready", run)
        self.assertIn("redis-cli ping", run)
        self.assertIn("exit 1", run)

    def test_report_is_preserved_per_profile_without_ignoring_errors(self):
        step = next(
            s
            for s in self.steps()
            if s.get("name") == "Preserve the observed test dependency digests"
        )
        self.assertEqual(
            step["with"]["name"], "test-dependency-pulls-${{ matrix.providers }}"
        )
        self.assertEqual(step["with"]["path"], "ci-test-dependency-pulls.json")
        self.assertNotIn("continue-on-error", step)

    def test_existing_native_checks_and_readonly_inventory_controls_remain(self):
        names = [s.get("name") for s in self.steps()]
        for name in [
            "Verify live dependencies, anonymous API boundary and raw body limits",
            "Run two isolated APIs with the shared Redis budget",
            "Verify the actual image inventory against its lock",
        ]:
            self.assertIn(name, names)


class AdditionalBoundaryTests(unittest.TestCase):
    def test_terminated_pull_is_not_retried_as_a_network_error(self):
        calls = []

        def run(args):
            calls.append(args)
            return -15, "i/o timeout"

        with self.assertRaises(ValueError):
            subject.prepare(
                runner=run, wait=lambda _: self.fail("No retry"), notify=lambda _: None
            )
        self.assertEqual(len(calls), 1)

    def test_unreviewed_repository_cannot_become_an_observed_dependency(self):
        with self.assertRaises(ValueError):
            subject.digest_for("other:latest", json.dumps(["other@sha256:" + "a" * 64]))


if __name__ == "__main__":
    unittest.main()
