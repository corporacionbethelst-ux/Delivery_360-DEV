"""Independent closed-schema provider review, with no credential values."""
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import provider_scope_review as tool


def fixture():
    return dict(
        version=1, scope="local_only", external_delivery_verified=False,
        checked_at="2026-12-31T00:00:00Z", notifications_enabled=True,
        providers=[dict(channel=channel, provider=provider, state="locally_configured",
                        checks=[dict(code=code, state="ok") for code in codes])
                   for channel, (provider, codes) in tool.LAYOUTS.items()],
    )


class ProviderScopeReviewTests(unittest.TestCase):
    def test_complete_local_configuration_cannot_approve_scope_or_delivery(self):
        result = tool.review(fixture(), ["PUSH", "EMAIL"])
        self.assertEqual(result["selected_channels"], ["EMAIL", "PUSH"])
        self.assertIs(result["locally_configured_selected"], True)
        for key in ("selection_approved", "credentials_verified", "external_delivery_verified",
                    "provider_receipt_verified", "authenticity_verified", "production_scope_verified",
                    "providers_homologated", "changes_readiness", "otp_email_configuration_verified"):
            self.assertIs(result[key], False)
        self.assertEqual(set(result["external_checks"]["EMAIL"].values()), {"pending"})

    def test_whatsapp_meta_selection_cannot_approve_external_delivery(self):
        data = fixture()
        result = tool.review(data, ["EMAIL", "SMS", "WHATSAPP"])
        self.assertEqual(result["channels"]["WHATSAPP"]["provider"], "META")
        self.assertFalse(result["providers_homologated"])
        self.assertFalse(result["changes_readiness"])
        legacy = copy.deepcopy(data)
        legacy["providers"] = [row for row in legacy["providers"] if row["channel"] != "WHATSAPP"]
        self.assertIsNotNone(tool.review(legacy, ["SMS"]))
        with self.assertRaises(ValueError):
            tool.review(legacy, ["WHATSAPP"])

    def test_empty_selection_is_unknown_instead_of_vacuously_approved(self):
        result = tool.review(fixture(), [])
        self.assertIsNone(result["locally_configured_selected"])
        self.assertEqual(result["external_checks"], {})

    def test_duplicate_unknown_and_non_channel_selection_is_rejected(self):
        for selected in (["EMAIL", "EMAIL"], ["BANK"], "EMAIL", [False], [{}]):
            with self.assertRaises(ValueError):
                tool.review(fixture(), selected)

    def test_disabled_master_overrides_complete_configuration(self):
        data = fixture()
        data["notifications_enabled"] = False
        for provider in data["providers"]:
            provider["state"] = "paused"
        self.assertIs(tool.review(data, ["EMAIL"])["locally_configured_selected"], False)

    def test_disabled_email_does_not_pause_sms(self):
        data = fixture()
        data["providers"][0]["checks"][0]["state"] = "disabled"
        data["providers"][0]["state"] = "paused"
        result = tool.review(data, ["EMAIL", "SMS"])
        self.assertEqual(result["channels"]["EMAIL"]["local_state"], "paused")
        self.assertEqual(result["channels"]["SMS"]["local_state"], "locally_configured")

    def test_state_must_match_all_checks(self):
        for state in ("paused", "incomplete"):
            data = fixture()
            data["providers"][0]["state"] = state
            with self.assertRaises(ValueError):
                tool.review(data, ["EMAIL"])

    def test_missing_credentials_cannot_be_reported_as_ready(self):
        data = fixture()
        data["providers"][1]["checks"][1]["state"] = "missing"
        data["providers"][1]["state"] = "incomplete"
        result = tool.review(data, ["SMS"])
        self.assertEqual(result["channels"]["SMS"]["blocking_checks"], ["auth_token"])
        self.assertIs(result["locally_configured_selected"], False)

    def test_duplicate_and_missing_channels_are_rejected(self):
        for bad in (fixture()["providers"][:2], [fixture()["providers"][0]] * 3):
            data = fixture()
            data["providers"] = bad
            with self.assertRaises(ValueError):
                tool.review(data, [])

    def test_duplicate_missing_and_unknown_check_codes_are_rejected(self):
        for bad in ([{"code": "timeout", "state": "ok"}] * 5,
                    [], [{"code": "private-value", "state": "ok"}] * 5):
            data = fixture()
            data["providers"][1]["checks"] = bad
            with self.assertRaises(ValueError):
                tool.review(data, [])

    def test_private_extra_fields_are_rejected_not_echoed(self):
        data = fixture()
        data["smtp_password"] = "must-not-appear"
        with self.assertRaises(ValueError) as error:
            tool.review(data, [])
        self.assertNotIn("must-not-appear", str(error.exception))

    def test_claimed_external_delivery_and_boolean_version_are_rejected(self):
        for changes in ({"external_delivery_verified": True}, {"version": True}):
            with self.assertRaises(ValueError):
                tool.review({**fixture(), **changes}, [])

    def test_checked_at_must_be_explicit_utc(self):
        for stamp in ("2026-12-31T00:00:00", "2026-12-31T00:00:00-04:00", "private"):
            with self.assertRaises(ValueError):
                tool.review({**fixture(), "checked_at": stamp}, [])

    def test_inputs_are_not_modified(self):
        data = fixture()
        before = copy.deepcopy(data)
        tool.review(data, ["EMAIL"])
        self.assertEqual(data, before)

    def test_cli_hash_binding_and_exclusive_private_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "input.json", Path(directory) / "output.json"
            raw = json.dumps(fixture()).encode()
            source.write_bytes(raw)
            digest = "sha256:" + hashlib.sha256(raw).hexdigest()
            argv = ["review", str(source), "--expected-diagnostics-sha256", digest,
                    "--channel", "EMAIL", "--output", str(output)]
            with patch("sys.argv", argv), patch("sys.stdout", new=io.StringIO()):
                tool.main()
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(output.read_text())["input_sha256"], digest)
            before = output.read_bytes()
            with patch("sys.argv", argv), patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit):
                tool.main()
            self.assertEqual(output.read_bytes(), before)

    def test_cli_rejects_hash_mismatch_without_an_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "input.json", Path(directory) / "output.json"
            source.write_text(json.dumps(fixture()))
            argv = ["review", str(source), "--expected-diagnostics-sha256", "sha256:" + "0" * 64,
                    "--output", str(output)]
            with patch("sys.argv", argv), patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit):
                tool.main()
            self.assertFalse(output.exists())
