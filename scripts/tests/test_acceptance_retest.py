"""Paired declarations retain incidents and never certify acceptance."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from scripts import acceptance_retest as tool
from scripts import local_acceptance as acceptance

ROOT = Path(__file__).resolve().parents[2]
BEFORE, AFTER = "a" * 40, "b" * 40
BH, AH = "sha256:" + "c" * 64, "sha256:" + "d" * 64
FIXTURES = json.loads((ROOT / "frontend/src/data/acceptance-retest-cases.json").read_text())


def report(status, after=False):
    return dict(
        schema=1, format="delivery360.local-acceptance", catalog_schema=2,
        evidence_kind="operator_declaration", acceptance_verified=False, changes_readiness=False,
        context=dict(revision=AFTER if after else BEFORE, device="PRIVATE DEVICE", browser="PRIVATE BROWSER",
                     operator_id="22222222-2222-4222-8222-222222222222" if after else "11111111-1111-4111-8111-111111111111",
                     operator_role="GERENTE", started_at="2026-12-23T00:02:00.000Z" if after else "2026-12-23T00:00:00.000Z"),
        exported_at="2026-12-23T00:03:00.000Z" if after else "2026-12-23T00:01:00.000Z",
        results=[dict(id=c["id"], status=status, note="PRIVATE NOTE" if status in ("failed", "blocked") else "") for c in acceptance.catalog()["cases"]],
        counts={s: 15 if s == status else 0 for s in acceptance.STATUSES},
        ready_for_review=status == "passed", baseline=dict(verified=23, total=35),
    )


def compare(before, after):
    return tool.compare(before, after, BEFORE, AFTER, BH, AH)


class RetestTests(unittest.TestCase):
    def test_shared_transition_matrix(self):
        for item in FIXTURES["cases"]:
            before, after = report(item["before"]), report(item["after"], True)
            original = copy.deepcopy([before, after])
            with self.subTest(case=item["id"]):
                value = compare(before, after)
                self.assertTrue(all(c["change"] == item["change"] for c in value["cases"]))
                self.assertEqual(value["counts"][item["change"]], 15)
                self.assertEqual(value["ready_for_responsible_review"], item["ready"])
                self.assertTrue(all(c["ready_for_responsible_review"] == item["ready"] for c in value["criteria"]))
                self.assertEqual(value["baseline"], dict(verified=23, total=35, percent=66))
                self.assertEqual([before, after], original)
                self.assertFalse(value["authenticity_verified"] or value["acceptance_verified"] or value["changes_readiness"])

    def test_incompatible_or_forged_pairs_rejected(self):
        for mode in ("device", "browser", "role", "before-revision", "after-revision", "same-round", "overlap", "missing", "counts", "approval"):
            before, after = report("failed"), report("passed", True)
            if mode == "device": after["context"]["device"] = "Other"
            if mode == "browser": after["context"]["browser"] = "Other"
            if mode == "role": after["context"]["operator_role"] = "SUPERADMIN"
            if mode == "before-revision": before["context"]["revision"] = AFTER
            if mode == "after-revision": after["context"]["revision"] = BEFORE
            if mode == "same-round": after["context"]["started_at"] = before["context"]["started_at"]
            if mode == "overlap": after["context"]["started_at"] = "2026-12-23T00:00:30.000Z"
            if mode == "missing": after["results"].pop()
            if mode == "counts": after["counts"]["passed"] = 14
            if mode == "approval": after["acceptance_verified"] = True
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                compare(before, after)

    def test_hash_identity_must_be_distinct_and_complete(self):
        for value in (BH, "sha256:a", "d" * 64):
            with self.subTest(value=value), self.assertRaises(ValueError):
                tool.compare(report("failed"), report("passed", True), BEFORE, AFTER, BH, value)

    def test_same_revision_new_round_and_normalized_context(self):
        before, after = report("blocked"), report("passed", True)
        after["context"].update(revision=BEFORE, device="\ufeffPRIVATE DEVICE\u00a0", browser="\u2007PRIVATE BROWSER\u2007",
                                operator_id=before["context"]["operator_id"])
        value = tool.compare(before, after, BEFORE, BEFORE, BH, AH)
        self.assertEqual(value["counts"]["declared_recovered"], 15)
        self.assertTrue(value["same_declared_actor"])
        self.assertFalse(value["acceptance_verified"])

    def test_historical_catalog_and_private_handoff(self):
        before, after = report("failed"), report("not_run", True)
        before.update(catalog_schema=1, baseline=dict(verified=22, total=35))
        value = compare(before, after)
        self.assertEqual(value["unresolved_prior_incident_count"], 15)
        self.assertEqual(value["sources"]["before"]["catalog_schema"], 1)
        text = tool.markdown(value)
        self.assertEqual(text.count("\n### "), 15)
        for secret in ("PRIVATE DEVICE", "PRIVATE BROWSER", "PRIVATE NOTE", before["context"]["operator_id"], after["context"]["operator_id"]):
            self.assertNotIn(secret, text + json.dumps(value))
        self.assertIn("23/35 (66%)", text)

    def test_cli_original_bytes_private_outputs_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            b, a, target = root / "before.json", root / "after.json", root / "output"
            b.write_text(json.dumps(report("failed"), indent=2) + "\n")
            a.write_text(json.dumps(report("passed", True)))
            old = [b.read_bytes(), a.read_bytes()]
            digest = lambda path: "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
            command = [sys.executable, str(ROOT / "scripts/acceptance_retest.py"), "--before", str(b), "--after", str(a),
                       "--expected-before-revision", BEFORE, "--expected-after-revision", AFTER,
                       "--expected-before-sha256", digest(b), "--expected-after-sha256", digest(a), "--output-dir", str(target)]
            bad = list(command)
            bad[bad.index("--expected-after-sha256") + 1] = "sha256:" + "0" * 64
            self.assertNotEqual(subprocess.run(bad, capture_output=True, text=True).returncode, 0)
            self.assertFalse(target.exists())
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            value = json.loads((target / "retest.json").read_text())
            self.assertEqual(value["sources"]["before"]["sha256"], digest(b))
            self.assertEqual([b.read_bytes(), a.read_bytes()], old)
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)
            for name in ("retest.json", "retest.md"):
                self.assertEqual((target / name).stat().st_mode & 0o777, 0o600)
            saved = (target / "retest.json").read_bytes()
            self.assertNotEqual(subprocess.run(command, capture_output=True, text=True).returncode, 0)
            self.assertEqual((target / "retest.json").read_bytes(), saved)

    def test_cli_omits_private_malformed_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "bad.json"
            p.write_text("PRIVATE PAYLOAD")
            digest = "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()
            result = subprocess.run([sys.executable, str(ROOT / "scripts/acceptance_retest.py"), "--before", str(p), "--after", str(p),
                "--expected-before-revision", BEFORE, "--expected-after-revision", AFTER, "--expected-before-sha256", digest,
                "--expected-after-sha256", digest, "--output-dir", str(root / "output")], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("PRIVATE PAYLOAD", result.stdout + result.stderr)
            self.assertFalse((root / "output").exists())


if __name__ == "__main__":
    unittest.main()
