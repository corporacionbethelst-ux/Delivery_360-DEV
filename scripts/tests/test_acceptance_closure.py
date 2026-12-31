"""Private closure plans organize evidence without accepting production."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import acceptance_closure as closure
from scripts import local_acceptance as acceptance

ROOT = Path(__file__).resolve().parents[2]
SHA = "a" * 40


def fixture():
    return dict(
        schema=1, format="delivery360.local-acceptance", catalog_schema=2,
        evidence_kind="operator_declaration", acceptance_verified=False, changes_readiness=False,
        context=dict(revision=SHA, device="PRIVATE DEVICE", browser="PRIVATE BROWSER",
                     operator_id="11111111-1111-4111-8111-111111111111", operator_role="GERENTE",
                     started_at="2026-12-23T00:00:00.000Z"),
        exported_at="2026-12-23T00:01:00.000Z",
        results=[dict(id=c["id"], status="not_run", note="") for c in acceptance.catalog()["cases"]],
        counts=dict(not_run=15, passed=0, failed=0, blocked=0), ready_for_review=False,
        baseline=dict(verified=23, total=35),
    )


class ClosureTests(unittest.TestCase):
    def test_exact_twelve_pending_criteria_and_six_phases(self):
        plan = closure.closure(fixture(), SHA)
        self.assertEqual(len(plan["phases"]), 6)
        self.assertEqual((plan["pending_count"], plan["local_count"], plan["environment_count"], plan["local_ready_count"]), (12, 3, 9, 0))
        self.assertEqual({c["id"] for c in plan["criteria"]}, {c["id"] for c in acceptance.catalog()["pending"]})
        self.assertEqual(plan["baseline"], dict(verified=23, total=35, percent=66))
        self.assertTrue(all(c["state"] == "needs_evidence" for c in plan["criteria"] if c["scope"] == "environment"))

    def test_passes_prepare_responsible_review_without_changing_approval(self):
        data = fixture()
        for row in data["results"]:
            row.update(status="passed", note="PRIVATE NOTE")
        data.update(counts=dict(not_run=0, passed=15, failed=0, blocked=0), ready_for_review=True)
        before = copy.deepcopy(data)
        plan = closure.closure(data, SHA)
        self.assertEqual(data, before)
        self.assertEqual(plan["local_ready_count"], 3)
        for field in ("authenticity_verified", "acceptance_verified", "changes_readiness"):
            self.assertIs(plan[field], False)
        self.assertNotIn("PRIVATE NOTE", json.dumps(plan))

    def test_incident_counts_and_legacy_reports_preserve_current_baseline(self):
        data = fixture()
        data["results"][0].update(status="failed", note="PRIVATE INCIDENT")
        data["results"][1].update(status="blocked", note="PRIVATE BLOCKER")
        data["counts"].update(not_run=13, failed=1, blocked=1)
        data.update(catalog_schema=1, baseline=dict(verified=22, total=35))
        plan = closure.closure(data, SHA)
        item = next(c for c in plan["criteria"] if c["id"] == "operations.acceptance")
        self.assertEqual(item["state"], "issues_declared")
        self.assertEqual(item["counts"], dict(not_run=3, passed=0, failed=1, blocked=1))
        self.assertEqual(plan["baseline"], dict(verified=23, total=35, percent=66))
        text = closure.markdown(plan, SHA, data["exported_at"])
        self.assertEqual(text.count("\n### "), 12)
        self.assertEqual(text.count("\n## Fase "), 6)
        for secret in ("PRIVATE INCIDENT", "PRIVATE BLOCKER", data["context"]["device"], data["context"]["browser"], data["context"]["operator_id"]):
            self.assertNotIn(secret, text + json.dumps(plan))
        self.assertIn("23/35 (66%)", text)

    def test_closed_layout_known_ids_local_mapping_and_acyclic_preparation(self):
        base = closure.validate_layout()
        for mode in ("extra", "schema", "phase", "phase-duplicate", "phase-title", "missing", "duplicate", "unknown", "scope", "local-mismatch", "self", "foreign", "duplicate-after", "cycle"):
            data = copy.deepcopy(base)
            if mode == "extra": data["private"] = "omitted"
            if mode == "schema": data["schema"] = True
            if mode == "phase": data["criteria"][0]["phase"] = 7
            if mode == "phase-duplicate": data["phases"][1]["id"] = data["phases"][0]["id"]
            if mode == "phase-title": data["phases"][0]["title"] = " "
            if mode == "missing": data["criteria"].pop()
            if mode == "duplicate": data["criteria"][1] = data["criteria"][0]
            if mode == "unknown": data["criteria"][0]["id"] = "not-in-catalog"
            if mode == "scope": data["criteria"][0]["scope"] = ["local"]
            if mode == "local-mismatch": data["criteria"][0]["scope"] = "environment"
            if mode == "self": data["criteria"][0]["after"] = [data["criteria"][0]["id"]]
            if mode == "foreign": data["criteria"][0]["after"] = ["not-in-catalog"]
            if mode == "duplicate-after": data["criteria"][1]["after"] = [data["criteria"][0]["id"]] * 2
            if mode == "cycle":
                data["criteria"][0]["after"] = [data["criteria"][1]["id"]]
                data["criteria"][1]["after"] = [data["criteria"][0]["id"]]
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                closure.validate_layout(data)

    def test_shared_utf16_boundaries_with_browser(self):
        boundaries = json.loads((ROOT / "frontend/src/data/acceptance-text-boundaries.json").read_text())
        self.assertEqual(boundaries["encoding"], "utf16-code-units")
        for row in boundaries["cases"]:
            data = fixture()
            value = row["unit"] * row["count"]
            if row["field"] == "note":
                data["results"][0]["note"] = value
            else:
                data["context"][row["field"]] = value
            with self.subTest(case=row["id"]):
                if row["valid"]:
                    closure.closure(data, SHA)
                else:
                    with self.assertRaises(ValueError):
                        closure.closure(data, SHA)

    def test_rejects_wrong_revision_incomplete_or_forged_declarations(self):
        for mode in ("revision", "missing", "duplicate", "notes", "approval"):
            data = fixture()
            if mode == "missing": data["results"].pop()
            if mode == "duplicate": data["results"][1]["id"] = data["results"][0]["id"]
            if mode == "notes":
                data["results"][0]["status"] = "failed"
                data["counts"].update(not_run=14, failed=1)
            if mode == "approval": data["acceptance_verified"] = True
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                closure.closure(data, "b" * 40 if mode == "revision" else SHA)

    def test_cli_hash_private_outputs_original_preserved_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "report.json"
            source.write_text(json.dumps(fixture()))
            original = source.read_bytes()
            digest = "sha256:" + hashlib.sha256(original).hexdigest()
            target = root / "closure"
            command = [sys.executable, str(ROOT / "scripts/acceptance_closure.py"), str(source),
                       "--expected-report-sha256", digest, "--expected-revision", SHA,
                       "--output-dir", str(target)]
            bad = list(command)
            bad[bad.index(digest)] = "sha256:" + "0" * 64
            rejected = subprocess.run(bad, capture_output=True, text=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertFalse(target.exists())
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads((target / "closure.json").read_text())
            self.assertEqual(plan["input_sha256"], digest)
            self.assertEqual(plan["declared_revision"], SHA)
            self.assertFalse(plan["acceptance_verified"])
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)
            for name in ("closure.json", "closure.md"):
                self.assertEqual((target / name).stat().st_mode & 0o777, 0o600)
                self.assertNotIn("PRIVATE DEVICE", (target / name).read_text())
                self.assertNotIn(fixture()["context"]["operator_id"], (target / name).read_text())
            saved = (target / "closure.json").read_bytes()
            self.assertNotEqual(subprocess.run(command, capture_output=True, text=True).returncode, 0)
            self.assertEqual((target / "closure.json").read_bytes(), saved)

    def test_cli_omits_malformed_private_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "bad.json"
            source.write_text("PRIVATE PAYLOAD")
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/acceptance_closure.py"), str(source),
                 "--expected-report-sha256", "sha256:" + "0" * 64, "--expected-revision", SHA,
                 "--output-dir", str(Path(tmp) / "output")], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("PRIVATE PAYLOAD", result.stdout + result.stderr)
            self.assertFalse((Path(tmp) / "output").exists())


if __name__ == "__main__":
    unittest.main()
