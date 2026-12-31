"""Keep incomplete or invalid CI outcomes distinct from successful scenarios."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml
from scripts import ci_browser_summary as summary

REVISION = "a" * 40
ROOT = Path(__file__).resolve().parents[2]


class BrowserSummaryTests(unittest.TestCase):
    def test_complete_success_is_explicit_and_source_bound(self):
        statuses = {key: "success" for key, _ in summary.SCENARIOS}
        data, markdown = summary.report(statuses, REVISION, "123")
        self.assertEqual(data["total"], 50)
        self.assertEqual(data["counts"]["success"], 50)
        self.assertTrue(data["all_scenarios_succeeded"])
        self.assertEqual(data["source_revision"], REVISION)
        self.assertIn("Aprobados: 50/50", markdown)

    def test_failure_cancellation_and_skip_never_become_success(self):
        for outcome in ("failure", "cancelled", "skipped", ""):
            with self.subTest(outcome=outcome):
                statuses = {key: "success" for key, _ in summary.SCENARIOS}
                statuses["sessions"] = outcome
                data, _ = summary.report(statuses, REVISION, "123")
                self.assertFalse(data["all_scenarios_succeeded"])
                self.assertEqual(data["counts"]["success"], 49)
                self.assertEqual(data["counts"][outcome], 1)

    def test_missing_steps_remain_unexecuted(self):
        data, markdown = summary.report({}, REVISION, "123")
        self.assertEqual(data["counts"][""], 50)
        self.assertFalse(data["all_scenarios_succeeded"])
        self.assertIn("Sin ejecutar: 50", markdown)

    def test_provider_inspection_is_required_in_its_own_unchanged_request_budget(self):
        statuses = {key: "success" for key, _ in summary.SCENARIOS}
        statuses["provider_scope"] = "failure"
        data, _ = summary.report(statuses, REVISION, "123")
        self.assertFalse(data["all_scenarios_succeeded"])
        self.assertEqual(data["counts"]["success"], 49)
        workflow = yaml.load((ROOT / ".github/workflows/ci-cd.yml").read_text(), Loader=yaml.BaseLoader)
        job = workflow["jobs"]["local-functional-test"]
        step = next(s for s in job["steps"] if s.get("id") == "provider_scope")
        self.assertEqual(job["timeout-minutes"], "92")
        self.assertEqual(step["timeout-minutes"], "3")
        self.assertNotIn("continue-on-error", step)
        self.assertIn("--wait-request-window", step["run"])
        self.assertIn('--revision "$SOURCE_REVISION"', step["run"])
        self.assertEqual(step["env"]["SOURCE_REVISION"], "${{ github.event.pull_request.head.sha || github.sha }}")
        next_step = job["steps"][job["steps"].index(step) + 1]
        self.assertIn("--wait-request-window", next_step["run"])

    def test_unreviewed_metadata_is_rejected_without_echoing_payloads(self):
        for outcomes, revision, run in (
            ({"unknown": "private-payload"}, REVISION, "123"),
            ({"sessions": "private-payload"}, REVISION, "123"),
            ({"sessions": {"outcome": "success"}}, REVISION, "123"),
            ([], REVISION, "123"),
            ({}, "short", "123"),
            ({}, REVISION, "0"),
            ({}, REVISION, "123\n"),
        ):
            with self.subTest(revision=revision, run=run):
                with self.assertRaises(ValueError) as error:
                    summary.report(outcomes, revision, run)
                self.assertNotIn("private-payload", str(error.exception))

    def test_workflow_binds_every_reported_scenario_to_its_outcome(self):
        workflow = yaml.load(
            (ROOT / ".github/workflows/ci-cd.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        steps = workflow["jobs"]["local-functional-test"]["steps"]
        reporter = next(
            s for s in steps if s.get("name") == "Summarize real laboratory scenarios"
        )
        self.assertIn("always()", reporter["if"])
        env = json.loads(reporter["env"]["SCENARIO_RESULTS"])
        expected = [key for key, _ in summary.SCENARIOS]
        self.assertEqual(list(env), expected)
        actual = [s["id"] for s in steps if s.get("id") in expected]
        self.assertEqual(actual, expected)
        for key in expected:
            self.assertEqual(env[key], "${{ steps." + key + ".outcome }}")
        self.assertEqual(
            reporter["env"]["SOURCE_REVISION"],
            "${{ github.event.pull_request.head.sha || github.sha }}",
        )

    def test_catalog_reads_are_mandatory_and_keep_their_bounded_workflow(self):
        statuses = {key: "success" for key, _ in summary.SCENARIOS}
        statuses["fleet_catalog_reads"] = "failure"
        data, _ = summary.report(statuses, REVISION, "123")
        self.assertFalse(data["all_scenarios_succeeded"])
        self.assertEqual(data["counts"]["success"], 49)
        workflow = yaml.load(
            (ROOT / ".github/workflows/ci-cd.yml").read_text(), Loader=yaml.BaseLoader
        )
        native = next(
            s
            for s in workflow["jobs"]["local-functional-test"]["steps"]
            if s.get("id") == "fleet_catalog_reads"
        )
        self.assertEqual(native["timeout-minutes"], "5")
        self.assertIn("local-fleet-catalog-reads.browser.py", native["run"])
        self.assertIn("--wait-request-window", native["run"])
        production = next(
            s
            for s in workflow["jobs"]["frontend-container"]["steps"]
            if s.get("name")
            == "Verify bounded legacy fleet catalogs in the production browser"
        )
        self.assertEqual(production["timeout-minutes"], "5")
        self.assertIn("fleet-catalog-reads.browser.py", production["run"])

    def test_functional_guide_is_mandatory_without_claiming_human_acceptance(self):
        statuses = {key: "success" for key, _ in summary.SCENARIOS}
        statuses["functional_guide"] = "failure"
        data, _ = summary.report(statuses, REVISION, "123")
        self.assertFalse(data["all_scenarios_succeeded"])
        self.assertEqual(data["counts"]["success"], 49)
        workflow = yaml.load(
            (ROOT / ".github/workflows/ci-cd.yml").read_text(), Loader=yaml.BaseLoader
        )
        step = next(
            s
            for s in workflow["jobs"]["local-functional-test"]["steps"]
            if s.get("id") == "functional_guide"
        )
        self.assertEqual(step["timeout-minutes"], "5")
        self.assertIn("local-functional-acceptance-guide.browser.py", step["run"])
        self.assertIn("--wait-request-window", step["run"])
        self.assertIn("--artifacts-dir browser-real/functional-guide", step["run"])
        self.assertIn('--revision "$SOURCE_REVISION"', step["run"])
        self.assertEqual(
            step["env"]["SOURCE_REVISION"],
            "${{ github.event.pull_request.head.sha || github.sha }}",
        )
        production = next(
            s
            for s in workflow["jobs"]["frontend-container"]["steps"]
            if s.get("name")
            == "Verify functional acceptance guide without business writes"
        )
        self.assertEqual(production["timeout-minutes"], "5")
        self.assertIn(
            "--artifacts-dir browser-artifacts/functional-guide", production["run"]
        )

    def test_local_smtp_scenario_is_required_and_source_bound(self):
        statuses = {key: "success" for key, _ in summary.SCENARIOS}
        statuses["mail_otp"] = "failure"
        data, _ = summary.report(statuses, REVISION, "123")
        self.assertFalse(data["all_scenarios_succeeded"])
        workflow = yaml.load(
            (ROOT / ".github/workflows/ci-cd.yml").read_text(), Loader=yaml.BaseLoader
        )
        step = next(
            s
            for s in workflow["jobs"]["local-functional-test"]["steps"]
            if s.get("id") == "mail_otp"
        )
        self.assertEqual(step["timeout-minutes"], "10")
        self.assertIn("local_mail_probe.py", step["run"])
        self.assertIn("browser-real/mail-otp", step["run"])
        self.assertIn('--revision "$SOURCE_REVISION"', step["run"])
        self.assertEqual(
            step["env"]["SOURCE_REVISION"],
            "${{ github.event.pull_request.head.sha || github.sha }}",
        )

        from scripts.local_mail import RUNTIME_IMAGE

        security = workflow["jobs"]["security-scan"]["steps"]
        mail = next(
            s for s in security if s.get("with", {}).get("scan-type") == "image"
        )
        self.assertEqual(mail["with"]["image-ref"], RUNTIME_IMAGE)
        self.assertEqual(mail["with"]["exit-code"], "1")
        self.assertEqual(set(mail["with"]["severity"].split(",")), {"HIGH", "CRITICAL"})
        upload = next(
            s
            for s in security
            if s.get("with", {}).get("name") == "repository-security-reports"
        )
        self.assertIn("trivy-local-mail-results.json", upload["with"]["path"])
        self.assertIn("trivy-*-results.sarif", upload["with"]["path"])

    def test_attempt_evidence_is_preserved_before_updating_the_stable_artifact(self):
        workflow=yaml.load((ROOT/".github/workflows/ci-cd.yml").read_text(),Loader=yaml.BaseLoader)
        steps=workflow["jobs"]["local-functional-test"]["steps"]
        latest=next(s for s in steps if s.get("with",{}).get("name")=="local-functional-browser-checks")
        archive=next(s for s in steps if s.get("with",{}).get("name")=="local-functional-browser-attempt-${{ github.run_attempt }}")
        self.assertLess(steps.index(archive),steps.index(latest))
        self.assertEqual(archive["with"]["path"],latest["with"]["path"])
        self.assertEqual(archive["if"],latest["if"])
        self.assertEqual(archive["uses"],latest["uses"])
        self.assertNotIn("overwrite",archive["with"])
        self.assertEqual(latest["with"]["overwrite"],"true")
        self.assertEqual(archive["with"]["retention-days"],"30")
        self.assertFalse(any("continue-on-error" in s for s in (archive,latest)))

    def test_cli_writes_only_sanitized_summary_and_appends_existing_notes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            notes = root / "summary.md"
            notes.write_text("Existing notes\n")
            env = {
                **os.environ,
                "SCENARIO_RESULTS": '{"sessions":"failure"}',
                "SOURCE_REVISION": REVISION,
                "GITHUB_RUN_ID": "123",
                "GITHUB_STEP_SUMMARY": str(notes),
                "PRIVATE_TEST_TOKEN": "never-print-this",
            }
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/ci_browser_summary.py"),
                    "--output-dir",
                    str(root / "artifacts"),
                ],
                env=env,
                text=True,
                capture_output=True,
                check=True,
            )
            data = json.loads((root / "artifacts/ci-summary.json").read_text())
            self.assertFalse(data["all_scenarios_succeeded"])
            self.assertEqual(data["counts"]["failure"], 1)
            self.assertTrue(notes.read_text().startswith("Existing notes\n"))
            self.assertNotIn(
                "never-print-this", result.stdout + result.stderr + notes.read_text()
            )


if __name__ == "__main__":
    unittest.main()
