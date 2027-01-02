"""Offline reports cannot certify delivery, hide failed cases or bypass network guards."""

from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from scripts import check_notification_runtime as runner
from scripts import verify_provider_contract as reviewer


def report(profile="providers", platform="linux-x86_64"):
    return {
        "schema": 1, "runtime": profile, "platform": platform, "python": "3.11",
        "offline_contract": "passed", "external_delivery_verified": False,
        "network_calls": 0,
        "checks": list(runner.BASE_CHECKS if profile == "base" else runner.PROVIDER_CHECKS),
    }


class ProviderImageContractTests(unittest.TestCase):
    def test_both_supported_architectures_and_profiles_are_offline_only(self):
        for profile in ("base", "providers"):
            for platform in ("linux-x86_64", "linux-aarch64"):
                with self.subTest(profile=profile, platform=platform):
                    result = reviewer.verify(report(profile, platform), profile, platform)
                    self.assertFalse(result["external_delivery_verified"])
                    self.assertEqual(result["runtime"], profile)
                    self.assertGreater(result["checks"], 0)

    def test_contract_requires_twilio_failures_and_meta_gates(self):
        required = {
            "sms.known_statuses", "sms.missing_sid", "sms.invalid_phone",
            "sms.rate_limit", "sms.timeout", "sms.cleanup_ack", "sms.master_pause",
            "meta.template_ack", "meta.malformed_ack", "meta.rate_limit",
            "meta.server_error", "meta.timeout", "meta.cleanup_ack",
            "meta.master_pause", "meta.channel_pause",
        }
        self.assertTrue(required <= set(runner.PROVIDER_CHECKS))
        self.assertTrue(set(runner.META_CHECKS) <= set(runner.BASE_CHECKS))

    def test_missing_duplicate_or_foreign_cases_cannot_be_approved(self):
        for mode in ("missing", "duplicate", "foreign"):
            data = report()
            if mode == "missing":
                data["checks"].remove("sms.timeout")
            elif mode == "duplicate":
                data["checks"].append(data["checks"][0])
            else:
                data["checks"][-1] = "REAL_MESSAGE_RECEIVED"
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                reviewer.verify(data, "providers", "linux-x86_64")

    def test_private_fields_and_contradictory_flags_are_rejected(self):
        for change in (
            {"token": "PRIVATE_PROVIDER_SECRET"}, {"network_calls": 1},
            {"network_calls": False}, {"schema": True},
            {"external_delivery_verified": True}, {"external_delivery_verified": 0},
            {"offline_contract": "failed"}, {"runtime": "base"},
            {"python": "3.12"}, {"platform": "linux-aarch64"},
        ):
            data = report()
            data.update(change)
            with self.subTest(fields=list(change)), self.assertRaises(ValueError):
                reviewer.verify(data, "providers", "linux-x86_64")

    def test_unknown_runtime_and_platform_cannot_be_approved(self):
        for runtime, platform in (("unknown", "linux-x86_64"), ("providers", "win32-AMD64")):
            with self.assertRaises(ValueError):
                reviewer.verify(report(), runtime, platform)

    def test_cli_failure_does_not_print_a_partial_report_or_private_exception(self):
        for error in (RuntimeError("PRIVATE_PROVIDER_SECRET"), ModuleNotFoundError("PRIVATE_PATH")):
            out, err = io.StringIO(), io.StringIO()
            with patch.object(runner, "check_providers", AsyncMock(side_effect=error)), redirect_stdout(out), redirect_stderr(err):
                result = runner.main(["--expected", "providers"])
            self.assertEqual(result, 1)
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(err.getvalue().strip(), runner.ERROR)
            self.assertNotIn("PRIVATE", err.getvalue())

    def test_swallowed_network_attempt_still_fails_without_leaking_its_target(self):
        async def attempted():
            import socket
            try:
                socket.create_connection(("PRIVATE_PROVIDER_HOST.invalid", 443))
            except RuntimeError:
                pass
            return list(runner.PROVIDER_CHECKS)
        out, err = io.StringIO(), io.StringIO()
        with patch.object(runner, "check_providers", attempted), redirect_stdout(out), redirect_stderr(err):
            result = runner.main(["--expected", "providers"])
        self.assertEqual(result, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn("PRIVATE_PROVIDER_HOST", err.getvalue())

    def test_success_report_is_projected_and_does_not_claim_live_homologation(self):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(runner, "check_providers", AsyncMock(return_value=list(runner.PROVIDER_CHECKS))), redirect_stdout(out), redirect_stderr(err):
            result = runner.main(["--expected", "providers"])
        self.assertEqual(result, 0)
        data = json.loads(out.getvalue())
        self.assertFalse(data["external_delivery_verified"])
        self.assertEqual(data["network_calls"], 0)
        reviewer.verify(data, "providers", data["platform"])

    def test_base_profile_rejects_an_unexpected_optional_sdk(self):
        with patch.object(runner, "find_spec", return_value=object()), self.assertRaises(RuntimeError):
            runner.check_base()

    def test_private_or_oversized_input_is_not_echoed_by_review_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            duplicate = json.dumps(report()).replace('"network_calls": 0', '"network_calls": 1, "network_calls": 0')
            for raw in (json.dumps({**report(), "secret": "PRIVATE_PROVIDER_SECRET"}), "PRIVATE_PROVIDER_SECRET" * 2000, duplicate):
                path.write_text(raw)
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    result = reviewer.main(["--expected", "providers", "--platform", "linux-x86_64", "--report", str(path)])
                self.assertEqual(result, 1)
                self.assertEqual(out.getvalue(), "")
                self.assertNotIn("PRIVATE_PROVIDER_SECRET", err.getvalue())


if __name__ == "__main__":
    unittest.main()
