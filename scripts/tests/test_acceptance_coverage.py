"""Explicit coverage targets retain missing evidence and incidents outside the plan."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from scripts import acceptance_coverage as tool
from scripts import local_acceptance as acceptance

ROOT = Path(__file__).resolve().parents[2]
SHA = "a" * 40
FIXTURES = json.loads((ROOT / "frontend/src/data/acceptance-coverage-cases.json").read_text())


def reports(items):
    result = []
    for i, item in enumerate(items):
        rows = []
        for case in acceptance.catalog()["cases"]:
            status = item["patches"].get(case["id"], item["status"])
            rows.append(dict(id=case["id"], status=status, note="PRIVATE OBSERVATION" if status in ("failed", "blocked") else ""))
        counts = {s: sum(r["status"] == s for r in rows) for s in acceptance.STATUSES}
        result.append(dict(
            schema=1, format="delivery360.local-acceptance", catalog_schema=2,
            evidence_kind="operator_declaration", acceptance_verified=False, changes_readiness=False,
            context=dict(revision=SHA, device=item["device"], browser=item["browser"], operator_role=item["role"],
                         operator_id="11111111-1111-4111-8111-111111111111", started_at="2026-12-23T00:00:0{}.000Z".format(i)),
            exported_at="2026-12-23T00:01:00.000Z", results=rows, counts=counts,
            ready_for_review=counts["passed"] == 15, baseline=dict(verified=23, total=35)))
    return result


def plan():
    return dict(schema=1, format="delivery360.acceptance-coverage-plan", revision=SHA,
                targets=[dict(criterion=c["id"], device="PC", browser="Chrome", operator_role="GERENTE") for c in tool.local_criteria()])


def digest(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


class CoverageTests(unittest.TestCase):
    def test_shared_browser_scenarios(self):
        for item in FIXTURES["cases"]:
            source = reports(item["reports"])
            before = copy.deepcopy(source)
            data = {**plan(), "targets": item["targets"]}
            with self.subTest(case=item["id"]):
                result = tool.coverage(data, source, SHA)
                self.assertEqual([t["state"] for t in result["targets"]], item["states"])
                self.assertEqual(result["ready_for_responsible_review"], item["ready"])
                self.assertEqual(result["covered_target_count"], item["matched"])
                self.assertEqual(len(result["outside_plan_incidents"]), item["outside"])
                self.assertEqual(result["baseline"], dict(verified=23, total=35, percent=66))
                for field in ("authenticity_verified", "acceptance_verified", "changes_readiness"):
                    self.assertIs(result[field], False)
                self.assertEqual(source, before)
                self.assertNotIn("PRIVATE OBSERVATION", json.dumps(result))

    def test_unknown_plan_fields_and_metadata_rejected(self):
        for mode in ("extra", "schema", "revision", "empty", "too-many", "duplicate", "criterion", "role", "outer-space", "empty-text", "control", "astral-over"):
            data = plan()
            if mode == "extra": data["acceptance_verified"] = True
            if mode == "schema": data["schema"] = True
            if mode == "revision": data["revision"] = "b" * 40
            if mode == "empty": data["targets"] = []
            if mode == "too-many": data["targets"] = [{**data["targets"][0], "device": "Device" + str(i)} for i in range(21)]
            if mode == "duplicate": data["targets"][1] = dict(data["targets"][0])
            if mode == "criterion": data["targets"][0]["criterion"] = "infrastructure.server-domain"
            if mode == "role": data["targets"][0]["operator_role"] = "OPERADOR"
            if mode == "outer-space": data["targets"][0]["device"] = " PC "
            if mode == "empty-text": data["targets"][0]["browser"] = ""
            if mode == "control": data["targets"][0]["device"] = "private\x00"
            if mode == "astral-over": data["targets"][0]["device"] = "🚚" * 61
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                tool.validate_plan(data, SHA)

    def test_twenty_unique_targets_and_utf16_limit(self):
        data = plan()
        data["targets"] = [{**data["targets"][0], "device": "Device" + str(i)} for i in range(20)]
        data["targets"][0]["device"] = "🚚" * 60
        self.assertEqual(len(tool.validate_plan(data, SHA)["targets"]), 20)

    def test_unplanned_criteria_are_not_vacuously_ready(self):
        item = FIXTURES["cases"][0]
        result = tool.coverage({**plan(), "targets": item["targets"]}, reports(item["reports"]), SHA)
        self.assertFalse(result["ready_for_responsible_review"])
        self.assertEqual([c["target_count"] for c in result["criteria"]], [1, 0, 0])
        self.assertFalse(result["criteria"][1]["ready_for_responsible_review"])

    def test_sources_and_duplicate_rounds_still_use_full_validation(self):
        source = reports(FIXTURES["cases"][0]["reports"])
        for mode in ("missing", "duplicate", "approval", "revision"):
            changed = copy.deepcopy(source)
            if mode == "missing": changed[0]["results"].pop()
            if mode == "duplicate": changed.append(copy.deepcopy(changed[0]))
            if mode == "approval": changed[0]["acceptance_verified"] = True
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                tool.coverage(plan(), changed, "b" * 40 if mode == "revision" else SHA)

    def test_markdown_and_json_omit_notes_accounts_and_equipment(self):
        item = next(c for c in FIXTURES["cases"] if c["id"] == "outside-failures")
        source = reports(item["reports"])
        result = tool.coverage(plan(), source, SHA)
        text = tool.markdown(result) + json.dumps(result)
        for secret in ("PRIVATE OBSERVATION", source[0]["context"]["operator_id"], "PC", "Chrome", "Phone"):
            self.assertNotIn(secret, text)
        self.assertIn("Informe 2 · op.create: Falló", text)
        self.assertEqual(tool.markdown(result).count("\n## Objetivo "), 3)

    def test_duplicate_round_identity_uses_browser_whitespace(self):
        source = reports(FIXTURES["cases"][0]["reports"])
        extra = copy.deepcopy(source[0])
        extra["context"].update(device="\ufeffPC\u00a0", browser="\u2007Chrome\u2007")
        with self.assertRaises(ValueError):
            tool.coverage(plan(), source + [extra], SHA)

    def test_cli_exact_hashes_private_outputs_no_overwrite_or_source_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "output"
            p = root / "plan.json"
            source = root / "report.json"
            p.write_text(json.dumps(plan()))
            source.write_text(json.dumps(reports(FIXTURES["cases"][0]["reports"])[0]))
            original = source.read_bytes()
            command = [sys.executable, str(ROOT / "scripts/acceptance_coverage.py"), "--plan", str(p),
                       "--expected-plan-sha256", digest(p), "--expected-report-sha256", digest(source),
                       "--expected-revision", SHA, "--output-dir", str(target), str(source)]
            bad = list(command)
            bad[bad.index("--expected-report-sha256") + 1] = "sha256:" + "0" * 64
            self.assertNotEqual(subprocess.run(bad, capture_output=True, text=True).returncode, 0)
            self.assertFalse(target.exists())
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)
            for name in ("coverage.json", "coverage.md", "inputs.json"):
                self.assertEqual((target / name).stat().st_mode & 0o777, 0o600)
            model = json.loads((target / "coverage.json").read_text())
            self.assertTrue(model["ready_for_responsible_review"])
            inputs = json.loads((target / "inputs.json").read_text())
            self.assertEqual(inputs["plan_sha256"], digest(p))
            self.assertEqual(inputs["reports"], [dict(source_index=1, sha256=digest(source))])
            saved = (target / "coverage.json").read_bytes()
            self.assertNotEqual(subprocess.run(command, capture_output=True, text=True).returncode, 0)
            self.assertEqual((target / "coverage.json").read_bytes(), saved)

    def test_cli_rejects_private_invalid_payload_without_echo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "bad.json"
            p.write_text("PRIVATE PAYLOAD")
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/acceptance_coverage.py"), "--plan", str(p),
                 "--expected-plan-sha256", digest(p), "--expected-report-sha256", digest(p),
                 "--expected-revision", SHA, "--output-dir", str(root / "output"), str(p)],
                capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("PRIVATE PAYLOAD", result.stdout + result.stderr)
            self.assertFalse((root / "output").exists())


if __name__ == "__main__":
    unittest.main()
