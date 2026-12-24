"""Offline shape/identity review must not authenticate imported vehicle files."""

import copy, json, os, stat, subprocess, sys, tempfile, unittest
from pathlib import Path
from scripts.vehicle_evidence_review import review

ACTOR = "11111111-1111-4111-8111-111111111111"
KEY = "22222222-2222-4222-8222-222222222222"


def key():
    return dict(
        schema="delivery360.vehicle-creation-key",
        version=1,
        actor_id=ACTOR,
        request_key=KEY,
    )


def receipt():
    return dict(
        schema="delivery360.vehicle-creation-evidence",
        version=1,
        authenticity_verified=False,
        current_state_verified=False,
        receipt=dict(
            version=1,
            actor_id=ACTOR,
            request_key=KEY,
            vehicle_id="33333333-3333-4333-8333-333333333333",
            created_at="2026-12-24T00:00:00.123456Z",
            current_state_verified=False,
            original=dict(
                plate="V251",
                type="MOTO",
                model="Model",
                color="Blue",
                year=2026,
                insurance_expiry=None,
                notes=None,
            ),
        ),
    )


class VehicleEvidenceTests(unittest.TestCase):
    def test_minimal_shape_is_never_existence_or_authenticity(self):
        r = review(key())
        self.assertTrue(r["key_shape_valid"])
        self.assertFalse(r["receipt_shape_valid"])
        self.assertEqual(r["network_requests"], 0)

    def test_matching_files_only_establish_internal_shape(self):
        r = review(key(), receipt())
        self.assertTrue(r["identities_match"])
        self.assertTrue(r["receipt_shape_valid"])
        for k in [
            "authenticity_verified",
            "current_state_verified",
            "acceptance_verified",
            "changes_readiness",
        ]:
            self.assertIs(r[k], False)
        self.assertNotIn(ACTOR, json.dumps(r))
        self.assertNotIn("V251", json.dumps(r))

    def test_canonical_uuid_matching(self):
        k = key()
        k["actor_id"] = ACTOR.upper()
        k["request_key"] = KEY.upper()
        self.assertTrue(review(k, receipt())["identities_match"])

    def test_key_fields_versions_and_identities(self):
        for value in [
            None,
            [],
            {},
            key() | {"extra": "private"},
            key() | {"version": True},
            key() | {"version": 2},
            key() | {"actor_id": "bad"},
            key() | {"schema": "other"},
            key() | {"request_key": "bad"},
        ]:
            with self.subTest(value=value), self.assertRaises((TypeError, ValueError)):
                review(value)

    def test_receipt_envelope_and_identity_mismatches(self):
        for value in [
            None,
            {},
            receipt() | {"version": True},
            receipt() | {"extra": "private"},
            receipt() | {"authenticity_verified": True},
            receipt() | {"current_state_verified": True},
            receipt() | {"schema": "other"},
        ]:
            if value is None:
                continue
            with self.subTest(value=value), self.assertRaises((TypeError, ValueError)):
                review(key(), value)
        for field, value in [
            ("actor_id", KEY),
            ("request_key", ACTOR),
            ("vehicle_id", "bad"),
            ("created_at", "2026-02-30T00:00:00Z"),
            ("created_at", "2026-12-24T24:00:00Z"),
            ("version", True),
            ("current_state_verified", True),
        ]:
            item = receipt()
            item["receipt"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(
                (TypeError, ValueError)
            ):
                review(key(), item)

    def test_original_payload_bounds_and_dates(self):
        for field, value in [
            ("plate", "lower"),
            ("model", " Model"),
            ("color", ""),
            ("year", True),
            ("year", 2101),
            ("notes", "x" * 5001),
            ("notes", "😀" * 2501),
            ("insurance_expiry", "2026-02-30"),
            ("insurance_expiry", "2026-1-1"),
            ("type", "OTHER"),
        ]:
            item = receipt()
            item["receipt"]["original"][field] = value
            with self.subTest(field=field, value=str(value)[:25]), self.assertRaises(
                (TypeError, ValueError)
            ):
                review(key(), item)

    def test_cli_creates_private_summary_without_private_fields(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "key.json").write_text(json.dumps(key()))
            (p / "receipt.json").write_text(json.dumps(receipt()))
            out = p / "out.json"
            r = self.cli(p, out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)
            self.assertNotIn(ACTOR, out.read_text())
            self.assertNotIn("V251", out.read_text())
            self.assertFalse(json.loads(out.read_text())["authenticity_verified"])

    def cli(self, p, out, *extra):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.vehicle_evidence_review",
                "--key",
                str(p / "key.json"),
                "--receipt",
                str(p / "receipt.json"),
                "--output",
                str(out),
                *extra,
            ],
            text=True,
            capture_output=True,
        )

    def test_cli_rejects_ambiguous_links_duplicates_and_oversize_privately(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "receipt.json").write_text(json.dumps(receipt()))
            out = p / "out.json"
            for text in [
                '{"schema":"private-token","schema":"other"}',
                "x" * 4097,
                "\ud800",
                "null",
            ]:
                (p / "key.json").write_text(text, errors="surrogatepass")
                r = self.cli(p, out)
                self.assertEqual(r.returncode, 2)
                self.assertFalse(out.exists())
                self.assertNotIn("private-token", r.stderr)
            (p / "key.json").unlink()
            (p / "target").write_text(json.dumps(key()))
            (p / "key.json").symlink_to(p / "target")
            self.assertEqual(self.cli(p, out).returncode, 2)
            self.assertFalse(out.exists())

    def test_cli_does_not_treat_a_null_receipt_as_an_absent_option(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "key.json").write_text(json.dumps(key()))
            (p / "receipt.json").write_text("null")
            out = p / "out.json"
            self.assertEqual(self.cli(p, out).returncode, 2)
            self.assertFalse(out.exists())

    def test_cli_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "key.json").write_text(json.dumps(key()))
            (p / "receipt.json").write_text(json.dumps(receipt()))
            out = p / "out.json"
            out.write_text("preserved")
            self.assertEqual(self.cli(p, out).returncode, 2)
            self.assertEqual(out.read_text(), "preserved")


if __name__ == "__main__":
    unittest.main()
