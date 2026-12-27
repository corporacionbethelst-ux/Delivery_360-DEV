"""Validate real ephemeral certificates through the platform TLS implementation."""

import base64
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import release, tls_preflight
from scripts.tests.tls_fixtures import tls_material, tls_secret, write_test_ca

HOST = "app.delivery360.com"


class TLSPreflightTests(unittest.TestCase):
    def setUp(self):
        self.material = tls_material()
        directory = tempfile.TemporaryDirectory(prefix="delivery360-test-trust-")
        self.addCleanup(directory.cleanup)
        self.ca = write_test_ca(directory.name)
        trust = patch.dict(os.environ, {"SSL_CERT_FILE": self.ca})
        trust.start()
        self.addCleanup(trust.stop)

    def validate(self, secret=None, hostname=HOST, now=None):
        tls_preflight.validate_tls_secret(
            tls_secret() if secret is None else secret,
            hostname,
            now=self.material["now"] if now is None else now,
        )

    def assert_rejected(self, secret=None, hostname=HOST, now=None):
        with self.assertRaises(ValueError) as raised:
            self.validate(secret, hostname, now)
        self.assertEqual(str(raised.exception), tls_preflight.ERROR)
        self.assertTrue(raised.exception.__suppress_context__)

    def test_trusted_server_chain_and_matching_key_are_accepted(self):
        self.validate()

    def test_both_dns_names_in_subject_alternative_names_are_accepted(self):
        self.validate(hostname="staging.delivery360.com")

    def test_another_dns_name_is_rejected(self):
        self.assert_rejected(hostname="other.delivery360.com")

    def test_mismatched_private_key_is_rejected(self):
        self.assert_rejected(tls_secret(key=self.material["other_key"]))

    def test_missing_intermediate_is_rejected(self):
        self.assert_rejected(tls_secret(certificate=self.material["leaf"]))

    def test_untrusted_root_is_rejected_even_if_included_in_the_chain(self):
        with patch.dict(os.environ, {"SSL_CERT_FILE": os.devnull}):
            self.assert_rejected(
                tls_secret(certificate=self.material["chain"] + self.material["ca"])
            )

    def test_client_only_certificate_is_rejected(self):
        self.assert_rejected(tls_secret(certificate=self.material["client_chain"]))

    def test_expired_certificate_is_rejected(self):
        self.assert_rejected(now=self.material["now"] + 3 * 86400)

    def test_certificate_not_yet_valid_is_rejected(self):
        self.assert_rejected(now=self.material["now"] - 3600)

    def test_certificate_with_less_than_24_hours_remaining_is_rejected(self):
        self.assert_rejected(now=self.material["now"] + 36 * 3600)

    def test_malformed_base64_and_pem_are_rejected_without_echo(self):
        for value in ("%%PRIVATE-MARKER%%", "á", "", None, 17, True):
            with self.subTest(value=type(value).__name__):
                secret = tls_secret()
                secret["data"]["tls.crt"] = value
                self.assert_rejected(secret)
        self.assert_rejected(tls_secret(certificate=b"PRIVATE-MARKER"))
        self.assert_rejected(tls_secret(key=b"PRIVATE-MARKER"))
        self.assert_rejected(
            tls_secret(certificate=b"-----BEGIN CERTIFICATE-----\nPRIVATE-MARKER")
        )

    def test_absent_or_wrong_secret_shapes_are_rejected(self):
        for secret in (
            [], "PRIVATE-MARKER", {},
            {"type": "Opaque", "data": {}},
            {"type": "kubernetes.io/tls", "data": []},
            {"type": "kubernetes.io/tls", "data": None},
            {"type": "kubernetes.io/tls", "data": {"tls.crt": "YQ=="}},
        ):
            with self.subTest(shape=type(secret).__name__):
                self.assert_rejected(secret)

    def test_oversized_material_is_rejected_before_files_or_commands(self):
        for field in ("tls.crt", "tls.key"):
            secret = tls_secret()
            secret["data"][field] = base64.b64encode(
                b"x" * (tls_preflight.MAX_PEM_BYTES + 1)
            ).decode("ascii")
            with self.subTest(field=field), patch.object(
                tls_preflight.tempfile, "TemporaryDirectory"
            ) as directory, patch.object(tls_preflight.subprocess, "run") as command:
                self.assert_rejected(secret)
                directory.assert_not_called()
                command.assert_not_called()

    def test_encrypted_key_is_rejected_without_a_password_prompt(self):
        for key in (
            b"-----BEGIN ENCRYPTED PRIVATE KEY-----\nPRIVATE-MARKER",
            b"-----BEGIN RSA PRIVATE KEY-----\nProc-Type: 4,ENCRYPTED\nPRIVATE-MARKER",
        ):
            with self.subTest(header=key.splitlines()[0]), patch.object(
                tls_preflight.subprocess, "run"
            ) as command:
                self.assert_rejected(tls_secret(key=key))
                command.assert_not_called()

    def test_invalid_hostname_is_rejected_before_secret_access(self):
        for hostname in (
            None, "", "localhost", "127.0.0.1", "*.delivery360.com",
            "https://app.delivery360.com", "app.delivery360.com:443",
            "app.delivery360.com\n", "app.delivery360.com;id",
        ):
            with self.subTest(hostname=hostname), patch.object(
                tls_preflight.tempfile, "TemporaryDirectory"
            ) as directory:
                self.assert_rejected(hostname=hostname)
                directory.assert_not_called()

    def test_verification_commands_are_bounded_silent_and_check_both_times(self):
        run = subprocess.run
        with patch.object(tls_preflight.subprocess, "run", wraps=run) as command:
            self.validate()
        self.assertEqual(command.call_count, 2)
        times = []
        for call in command.call_args_list:
            arguments = call.args[0]
            self.assertEqual(arguments[:4], ["openssl", "verify", "-purpose", "sslserver"])
            self.assertEqual(arguments[arguments.index("-verify_hostname") + 1], HOST)
            times.append(int(arguments[arguments.index("-attime") + 1]))
            self.assertNotIn("-trusted", arguments)
            self.assertNotIn("-partial_chain", arguments)
            self.assertNotIn("shell", call.kwargs)
            self.assertTrue(call.kwargs["check"])
            self.assertEqual(call.kwargs["timeout"], 10)
            self.assertEqual(call.kwargs["stdout"], subprocess.DEVNULL)
            self.assertEqual(call.kwargs["stderr"], subprocess.DEVNULL)
            self.assertNotIn(self.material["key"].decode("ascii"), repr(call))
        self.assertEqual(
            times, [self.material["now"], self.material["now"] + 86400]
        )

    def test_unavailable_or_timed_out_openssl_fails_closed_without_private_details(self):
        for failure in (
            FileNotFoundError("PRIVATE-MARKER"),
            subprocess.TimeoutExpired(["PRIVATE-MARKER"], 10),
            subprocess.CalledProcessError(1, ["PRIVATE-MARKER"], stderr="PRIVATE-MARKER"),
        ):
            with self.subTest(failure=type(failure).__name__), patch.object(
                tls_preflight.subprocess, "run", side_effect=failure
            ):
                self.assert_rejected()

    def test_temporary_private_files_are_removed_after_success_and_failure(self):
        for failure in (False, True):
            paths = []
            write = tls_preflight._private_file

            def record(path, data):
                write(path, data)
                paths.append(path)
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
                self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)

            with self.subTest(failure=failure), patch.object(
                tls_preflight, "_private_file", side_effect=record
            ):
                if failure:
                    self.assert_rejected(
                        tls_secret(key=self.material["other_key"])
                    )
                else:
                    self.validate()
            self.assertEqual(len(paths), 2)
            self.assertTrue(all(not path.exists() for path in paths))
            self.assertFalse(paths[0].parent.exists())

    def test_invalid_clock_values_fail_closed(self):
        for now in (True, -1, "PRIVATE-MARKER", float("inf")):
            with self.subTest(now=type(now).__name__):
                self.assert_rejected(now=now)

    def test_cli_requires_an_explicit_host(self):
        result = subprocess.run(
            [
                sys.executable, str(release.ROOT / "scripts/release.py"), "preflight",
                "--environment", "staging",
                "--confirmation", "APPLY delivery360-staging", "--context", "test",
            ],
            capture_output=True, text=True, timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("--host", result.stderr)


if __name__ == "__main__":
    unittest.main()
