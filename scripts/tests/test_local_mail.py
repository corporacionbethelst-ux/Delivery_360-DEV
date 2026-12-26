"""Local SMTP scope, TLS defaults, private state, retry boundaries and rollback."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import local_mail as mail, local_test


class MailTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name) / "state"
        self.state.mkdir(mode=0o700)
        p = patch.object(local_test, "STATE", self.state)
        p.start()
        self.addCleanup(p.stop)
        self.data = {"instance": "a" * 16, "api_port": 8088, "web_port": 3088}
        self.material = {
            n: (
                "PUBLIC-CERTIFICATE\n"
                if n.endswith(".pem") and n != "smtp-key.pem"
                else "PRIVATE-FIXTURE\n"
            )
            for n in mail.FILES
        }

    def initialize(self, security=None):
        def fake(args, **kwargs):
            if args[1] == "info":
                return json.dumps(security or ["name=seccomp"]).encode()
            self.assertIn("exec", args)
            return json.dumps(self.material).encode()

        with patch.object(mail, "run", side_effect=fake):
            return mail.initialize(self.data, ["docker"])

    def enable(self):
        c = self.initialize()
        c["enabled"] = True
        mail.save_config(c)
        return c

    def test_mailbox_is_optional_and_base_compose_remains_unmodified(self):
        base = local_test.compose(self.data, ["docker"])
        self.assertIsNone(mail.overlay_path(self.data))
        self.initialize()
        self.assertEqual(local_test.compose(self.data, ["docker"]), base)
        self.assertEqual((self.state / "mail/data").stat().st_mode & 0o777, 0o700)

    def test_secure_overlay_pins_image_and_publishes_only_loopback_ui(self):
        c = self.initialize()
        v = mail.overlay(self.data, c, mail.state_dir())
        m = v["services"]["test-mail"]
        api = v["services"]["api"]
        self.assertEqual(m["image"], mail.RUNTIME_IMAGE)
        self.assertIn("FROM " + mail.IMAGE + " AS upstream", mail.RUNTIME_RECIPE)
        self.assertIn(
            "FROM scratch\nCOPY --from=upstream /mailpit /mailpit", mail.RUNTIME_RECIPE
        )
        self.assertNotIn("RUN ", mail.RUNTIME_RECIPE)
        self.assertEqual(m["ports"], ["127.0.0.1:3099:8025"])
        self.assertTrue(m["read_only"])
        self.assertEqual(m["cap_drop"], ["ALL"])
        self.assertEqual(m["environment"]["MP_SMTP_REQUIRE_STARTTLS"], "true")
        self.assertEqual(m["environment"]["MP_SMTP_AUTH_ALLOW_INSECURE"], "false")
        self.assertEqual(api["environment"]["SMTP_TLS"], "true")
        self.assertEqual(api["environment"]["SMTP_SSL"], "false")
        self.assertIn("SSL_CERT_FILE", api["environment"])
        self.assertNotIn("setup", v["services"])
        self.assertNotIn("NOTIFICATIONS_ENABLED", api["environment"])
        self.assertNotIn("volumes", v)

    def test_keys_and_credentials_private_and_public_ca_readable_with_restrictive_umask(
        self,
    ):
        previous = os.umask(0o077)
        try:
            self.initialize()
        finally:
            os.umask(previous)
        if os.name != "nt":
            for n in ["smtp-key.pem", "auth", "config.json", "compose.json"]:
                self.assertEqual((mail.state_dir() / n).stat().st_mode & 0o777, 0o600)
            self.assertEqual(
                (mail.state_dir() / "ca-bundle.pem").stat().st_mode & 0o777, 0o644
            )

        # Docker Desktop hosts may lack these Unix-only constants/functions.
        public = self.state / "portable-public-ca.pem"
        with patch.object(mail.os, "fchmod", None), patch.object(
            mail.os, "O_NOFOLLOW", 0
        ):
            mail.private(public, b"public certificate", public=True)
        self.assertEqual(public.read_bytes(), b"public certificate")

    def test_reinitializing_retains_mail_data_credentials_and_port(self):
        c = self.initialize()
        message = mail.state_dir() / "data" / "message"
        message.write_text("existing private sample")
        with patch.object(
            mail, "run", side_effect=AssertionError("no Docker operation expected")
        ):
            repeated = mail.initialize(self.data, ["docker"], port=4001)
        self.assertEqual(c, repeated)
        self.assertEqual(message.read_text(), "existing private sample")

    def test_reserved_colliding_or_invalid_ports_fail_before_creating_state(self):
        for port in [22, 8000, 8088, 3088, 9222, 0, 65536, True]:
            with self.subTest(port=port), self.assertRaises(ValueError):
                mail.initialize(self.data, ["docker"], port)
        self.assertFalse(mail.state_dir().exists())

    def test_enabled_overlay_binds_matching_instance_and_existing_file_digests(self):
        self.enable()
        self.assertIn(
            str(mail.state_dir() / "compose.json"),
            local_test.compose(self.data, ["docker"]),
        )
        bad = {**self.data, "instance": "b" * 16}
        with self.assertRaises(ValueError):
            mail.overlay_path(bad)

    def test_tampered_tls_or_compose_state_cannot_start_mail(self):
        self.enable()
        (mail.state_dir() / "smtp-key.pem").write_text("replaced")
        with self.assertRaises(ValueError):
            local_test.compose(self.data, ["docker"])

    def test_symlink_assets_and_data_directory_are_rejected(self):
        self.enable()
        f = mail.state_dir() / "auth"
        f.unlink()
        f.symlink_to(self.state / "elsewhere")
        with self.assertRaises(ValueError):
            mail.load(self.data)

    def test_symlink_config_is_not_replaced(self):
        root = mail.state_dir()
        root.mkdir()
        target = self.state / "target"
        target.write_text("unchanged")
        (root / "config.json").symlink_to(target)
        with self.assertRaises(ValueError):
            mail.save_config({"enabled": False})
        self.assertEqual(target.read_text(), "unchanged")

    def test_rootless_daemon_uses_the_private_mount_owner_namespace(self):
        c = self.initialize(["name=rootless"])
        self.assertEqual(c["container_user"], "0:0")

    def test_image_preparation_retries_only_transient_pull_and_records_immutable_digest(
        self,
    ):
        results = [
            subprocess.CompletedProcess([], 1, b"", b"503 service unavailable"),
            subprocess.CompletedProcess([], 0, b"", b""),
        ]
        with patch.object(
            mail.subprocess, "run", side_effect=results
        ) as pull, patch.object(
            mail,
            "run",
            side_effect=[
                json.dumps(["axllent/mailpit@" + mail.IMAGE.split("@")[1]]).encode(),
                b"",
                json.dumps("sha256:" + "a" * 64).encode(),
            ],
        ):
            r = mail.prepare_image(["docker"])
        self.assertEqual(pull.call_count, 2)
        self.assertEqual(r["attempts"], 2)
        self.assertEqual(r["resolved_digest"], mail.IMAGE.split("@")[1])
        self.assertEqual(r["runtime_id"], "sha256:" + "a" * 64)
        self.assertEqual(r["recipe_sha256"], mail.RECIPE_SHA256)
        self.assertTrue(
            all(
                c.args[0][:3] == ["docker", "pull", "--quiet"]
                for c in pull.call_args_list
            )
        )

    def test_runtime_build_failure_is_not_retried_as_a_pull_or_hidden(self):
        with patch.object(
            mail.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0, b"", b""),
        ) as pull, patch.object(
            mail,
            "run",
            side_effect=[
                json.dumps([mail.IMAGE]).encode(),
                ValueError("sanitized failure"),
            ],
        ) as invoke:
            with self.assertRaises(ValueError):
                mail.prepare_image(["docker"])
        self.assertEqual(pull.call_count, 1)
        self.assertEqual(invoke.call_count, 2)
        self.assertEqual(invoke.call_args.kwargs["raw"], mail.RUNTIME_RECIPE.encode())
        self.assertIn("--network=none", invoke.call_args.args[0])

    def test_runtime_requires_a_content_addressed_image_id(self):
        with patch.object(
            mail.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0, b"", b""),
        ), patch.object(
            mail,
            "run",
            side_effect=[json.dumps([mail.IMAGE]).encode(), b"", b'"mutable-tag"'],
        ):
            with self.assertRaises(ValueError):
                mail.prepare_image(["docker"])

    def test_image_authorization_failure_is_not_retried_or_reflected(self):
        with patch.object(
            mail.subprocess,
            "run",
            return_value=subprocess.CompletedProcess(
                [], 1, b"", b"denied PRIVATE-CREDENTIAL"
            ),
        ) as pull:
            with self.assertRaises(ValueError) as error:
                mail.prepare_image(["docker"])
        self.assertEqual(pull.call_count, 1)
        self.assertNotIn("PRIVATE-CREDENTIAL", str(error.exception))

    def test_other_dependency_digest_is_not_accepted(self):
        with patch.object(
            mail.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0, b"", b""),
        ), patch.object(
            mail, "run", return_value=json.dumps(["other@sha256:" + "b" * 64]).encode()
        ):
            with self.assertRaises(ValueError):
                mail.prepare_image(["docker"])

    def test_redirects_are_rejected_without_echoing_target(self):
        with self.assertRaises(ValueError) as e:
            mail.NoRedirect().redirect_request(
                None, None, 302, "PRIVATE", {}, "https://private.example/"
            )
        self.assertNotIn("private.example", str(e.exception))

    def test_private_api_checks_require_anonymous_denial_and_verified_tls(self):
        self.enable()
        with patch.object(
            mail, "mailbox", side_effect=[(401, None), (200, {"messages": []})]
        ), patch.object(mail, "run", return_value=b"TLS_AUTH_OK\n") as invoke:
            r = mail.check(self.data, ["docker"])
        self.assertTrue(r["tls_verified"] and r["untrusted_certificate_rejected"])
        self.assertFalse(r["external_mail_sent"])
        script = invoke.call_args.args[0][-1]
        self.assertIn("validate_certs=True", script)
        self.assertIn("CERTIFICATE_VERIFY_FAILED", script)

    def test_anonymous_mailbox_access_blocks_readiness(self):
        self.enable()
        with patch.object(mail, "mailbox", return_value=(200, {})), patch.object(
            mail, "run"
        ) as invoke:
            with self.assertRaises(ValueError):
                mail.check(self.data, ["docker"])
        invoke.assert_not_called()

    def test_enable_failure_restores_base_config_and_stops_only_mailbox(self):
        c = self.initialize()
        commands = []

        def invoke(args, **kwargs):
            commands.append(args)
            return b""

        with patch.object(mail, "prepare_image", return_value={}), patch.object(
            mail, "run", side_effect=invoke
        ), patch.object(mail, "check", side_effect=ValueError("test failure")):
            with self.assertRaises(ValueError):
                mail.up(self.data, ["docker"])
        self.assertFalse(mail.load(self.data)["enabled"])
        self.assertEqual(commands[-1][-2:], ["stop", "test-mail"])
        self.assertNotIn(str(mail.state_dir() / "compose.json"), commands[-2])
        self.assertTrue(all("down" not in c and "--volumes" not in c for c in commands))

    def test_disable_retains_files_and_does_not_reset_disabled_instance(self):
        c = self.initialize()
        before = (mail.state_dir() / "config.json").read_bytes()
        with patch.object(mail, "run") as invoke:
            r = mail.disable(self.data, ["docker"])
        invoke.assert_not_called()
        self.assertTrue(r["volumes_and_mail_retained"])
        self.assertEqual(before, (mail.state_dir() / "config.json").read_bytes())
        c["enabled"] = True
        mail.save_config(c)
        with patch.object(mail, "run", side_effect=ValueError("API recreation failed")):
            with self.assertRaises(ValueError):
                mail.disable(self.data, ["docker"])
        self.assertTrue(mail.load(self.data)["enabled"])
        with patch.object(mail, "run", return_value=b"") as invoke:
            mail.disable(self.data, ["docker"])
        self.assertEqual(invoke.call_count, 2)
        self.assertFalse(mail.load(self.data)["enabled"])
        self.assertTrue((mail.state_dir() / "smtp-key.pem").exists())

    def test_partial_initialization_is_retained_for_review_instead_of_overwritten(self):
        mail.state_dir().mkdir()
        f = mail.state_dir() / "smtp-key.pem"
        f.write_text("retain")
        with self.assertRaises(ValueError):
            mail.initialize(self.data, ["docker"])
        self.assertEqual(f.read_text(), "retain")

    def test_startup_diagnostics_do_not_reflect_private_daemon_output(self):
        with patch.object(
            mail.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 1, b"PRIVATE", b"SECRET"),
        ):
            with self.assertRaises(ValueError) as e:
                mail.run(["docker", "inspect"])
        self.assertNotIn("PRIVATE", str(e.exception))
        self.assertNotIn("SECRET", str(e.exception))


if __name__ == "__main__":
    unittest.main()
