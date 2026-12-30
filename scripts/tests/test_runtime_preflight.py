"""Runtime prerequisites reject invalid inputs before TLS, PVC or any apply."""

import base64
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

from backend.app.core.auth_configuration import DEFAULT_SECRET_KEY
from scripts import release
from scripts.runtime_preflight import (
    MAX_VALUE_BYTES,
    RuntimeSecretError,
    validate_runtime_secret,
)
from scripts.tests.runtime_fixtures import runtime_secret
from scripts.tests.tls_fixtures import tls_secret, write_test_ca


class RuntimePreflightTests(unittest.TestCase):
    def rejected(self, secret, code):
        before = deepcopy(secret)
        with self.assertRaises(RuntimeSecretError) as raised:
            validate_runtime_secret(secret)
        self.assertEqual(raised.exception.code, code)
        self.assertTrue(
            raised.exception.__suppress_context__ or code == "RUNTIME_SECRET"
        )
        self.assertNotIn("PRIVATE-MARKER", str(raised.exception))
        self.assertEqual(secret, before)

    def test_valid_settings_and_extra_provider_values_are_not_mutated_or_returned(self):
        secret = runtime_secret()
        secret["data"]["UNREVIEWED_PROVIDER_FIELD"] = "not-validated-here"
        before = deepcopy(secret)
        self.assertIsNone(validate_runtime_secret(secret))
        self.assertEqual(secret, before)

    def test_invalid_or_absent_runtime_objects_have_a_fixed_error(self):
        for value in (
            None,
            [],
            True,
            "PRIVATE-MARKER",
            {},
            {"data": None},
            {"data": []},
        ):
            with self.subTest(kind=type(value).__name__):
                self.rejected(value, "RUNTIME_SECRET")

    def test_every_required_setting_is_checked(self):
        for name, code in (
            ("DATABASE_URL", "RUNTIME_DATABASE_URL"),
            ("REDIS_URL", "RUNTIME_REDIS_URL"),
            ("SECRET_KEY", "RUNTIME_AUTH"),
        ):
            secret = runtime_secret()
            del secret["data"][name]
            with self.subTest(name=name):
                self.rejected(secret, code)

    def test_base64_and_value_shapes_are_checked_for_each_required_setting(self):
        for name, code in (
            ("DATABASE_URL", "RUNTIME_DATABASE_URL"),
            ("REDIS_URL", "RUNTIME_REDIS_URL"),
            ("SECRET_KEY", "RUNTIME_AUTH"),
        ):
            for value in (None, [], 17, True, "", "%%PRIVATE-MARKER%%", "é"):
                secret = runtime_secret()
                secret["data"][name] = value
                with self.subTest(name=name, kind=type(value).__name__):
                    self.rejected(secret, code)

    def test_invalid_utf8_and_control_characters_do_not_cross_the_error_boundary(self):
        for value in (
            b"\xffPRIVATE-MARKER",
            b"\0PRIVATE-MARKER",
            b"PRIVATE-MARKER\n",
            b" PRIVATE-MARKER",
            b"PRIVATE-MARKER\x7f",
        ):
            secret = runtime_secret()
            secret["data"]["DATABASE_URL"] = base64.b64encode(value).decode("ascii")
            with self.subTest(value=value[:1]):
                self.rejected(secret, "RUNTIME_DATABASE_URL")

    def test_oversized_decoded_and_encoded_values_are_rejected(self):
        for name, code in (
            ("DATABASE_URL", "RUNTIME_DATABASE_URL"),
            ("REDIS_URL", "RUNTIME_REDIS_URL"),
            ("SECRET_KEY", "RUNTIME_AUTH"),
        ):
            for value in (
                base64.b64encode(b"x" * (MAX_VALUE_BYTES + 1)).decode("ascii"),
                "A" * (8 * MAX_VALUE_BYTES),
            ):
                secret = runtime_secret()
                secret["data"][name] = value
                with self.subTest(name=name, size=len(value)):
                    self.rejected(secret, code)

    def test_supported_postgresql_urls_include_the_legacy_normalized_scheme(self):
        for value in (
            "postgresql://user:password@postgres/delivery360",
            "postgresql+asyncpg://user:p%40ss%3Aword@database/delivery360?ssl=require",
            "postgresql+asyncpg://user@[2001:db8::1]:5432/delivery360",
            "postgresql://database/delivery360",
        ):
            with self.subTest(scheme=value.split(":")[0]):
                validate_runtime_secret(runtime_secret(DATABASE_URL=value))

    def test_database_scheme_host_database_and_port_are_required(self):
        for value in (
            "sqlite:///PRIVATE-MARKER",
            "POSTGRESQL://database/PRIVATE-MARKER",
            "mysql://database/PRIVATE-MARKER",
            "postgresql+psycopg2://database/PRIVATE-MARKER",
            "postgresql+asyncpg:///PRIVATE-MARKER",
            "postgresql://database",
            "postgresql://database/",
            "postgresql://database:0/PRIVATE-MARKER",
            "postgresql://database:65536/PRIVATE-MARKER",
            "postgresql://database:wrong/PRIVATE-MARKER",
            "postgresql://[broken/PRIVATE-MARKER",
        ):
            with self.subTest(value=value):
                self.rejected(
                    runtime_secret(DATABASE_URL=value), "RUNTIME_DATABASE_URL"
                )

    def test_url_whitespace_fragments_and_bad_percent_encoding_are_rejected(self):
        for name, base, code in (
            (
                "DATABASE_URL",
                "postgresql://database/delivery360",
                "RUNTIME_DATABASE_URL",
            ),
            ("REDIS_URL", "redis://cache/0", "RUNTIME_REDIS_URL"),
        ):
            for value in (
                base + "#PRIVATE-MARKER",
                base + " ",
                base + "?password=%zz",
                base + "?a=PRIVATE MARKER",
            ):
                with self.subTest(name=name):
                    self.rejected(runtime_secret(**{name: value}), code)

    def test_redis_tls_acl_ipv6_and_default_database_are_supported(self):
        for value in (
            "redis://cache",
            "redis://cache/",
            "redis://cache/0",
            "rediss://user:p%40ss@cache:6380/2?socket_timeout=1.5",
            "redis://[2001:db8::1]:6379/0",
            "redis://cache/%30",
            "redis://cache/0?db=2",
        ):
            with self.subTest(value=value):
                validate_runtime_secret(runtime_secret(REDIS_URL=value))

    def test_redis_scheme_host_port_and_database_are_checked(self):
        for value in (
            "http://cache/0",
            "REDIS://cache/0",
            "unix:///PRIVATE-MARKER",
            "redis:///0",
            "redis://cache:65536/0",
            "redis://cache:wrong/0",
            "redis://cache/-1",
            "redis://cache/not-a-database",
            "redis://cache/0/1",
            "redis://cache/0?db=",
            "redis://cache/0?db=-1",
            "redis://cache/0?db=1&db=2",
        ):
            with self.subTest(value=value):
                self.rejected(runtime_secret(REDIS_URL=value), "RUNTIME_REDIS_URL")

    def test_optional_sync_url_has_its_own_supported_drivers(self):
        for value in (
            "postgresql://database/delivery360",
            "postgresql+psycopg2://database/delivery360",
        ):
            validate_runtime_secret(runtime_secret(DATABASE_URL_SYNC=value))
        for value in (
            "",
            "sqlite:///PRIVATE-MARKER",
            "postgresql+asyncpg://database/PRIVATE-MARKER",
            "postgresql://database/",
        ):
            self.rejected(
                runtime_secret(DATABASE_URL_SYNC=value), "RUNTIME_DATABASE_URL_SYNC"
            )

    def test_authentication_reuses_existing_algorithm_minimums(self):
        for algorithm, minimum in (("HS256", 32), ("HS384", 48), ("HS512", 64)):
            with self.subTest(algorithm=algorithm):
                validate_runtime_secret(
                    runtime_secret(JWT_ALGORITHM=algorithm, SECRET_KEY="x" * minimum)
                )
                self.rejected(
                    runtime_secret(
                        JWT_ALGORITHM=algorithm, SECRET_KEY="x" * (minimum - 1)
                    ),
                    "RUNTIME_AUTH",
                )

    def test_default_empty_and_edge_whitespace_secrets_are_rejected(self):
        for value in (
            DEFAULT_SECRET_KEY,
            "short",
            " " * 64,
            "x" * 64 + " ",
            " " + "x" * 64,
        ):
            with self.subTest(size=len(value)):
                self.rejected(runtime_secret(SECRET_KEY=value), "RUNTIME_AUTH")

    def test_each_algorithm_field_is_validated_without_changing_effective_defaults(
        self,
    ):
        for name in ("JWT_ALGORITHM", "ALGORITHM"):
            for value in ("none", "RS256", "hs256", "", "PRIVATE-MARKER"):
                with self.subTest(name=name, value=value):
                    self.rejected(runtime_secret(**{name: value}), "RUNTIME_AUTH")
        # The API's JWT_ALGORITHM default remains HS256 even with the legacy alias.
        validate_runtime_secret(runtime_secret(ALGORITHM="HS512", SECRET_KEY="x" * 32))

    def test_optional_lifetimes_use_existing_defaults_and_reject_unusable_values(self):
        validate_runtime_secret(
            runtime_secret(
                ACCESS_TOKEN_EXPIRE_MINUTES="30", REFRESH_TOKEN_EXPIRE_DAYS="7"
            )
        )
        for name in ("ACCESS_TOKEN_EXPIRE_MINUTES", "REFRESH_TOKEN_EXPIRE_DAYS"):
            for value in ("0", "-1", "1.5", "true", "NaN", "", "PRIVATE-MARKER"):
                with self.subTest(name=name, value=value):
                    self.rejected(runtime_secret(**{name: value}), "RUNTIME_AUTH")

    def test_runtime_failure_stops_before_tls_storage_or_any_cluster_write(self):
        secret = runtime_secret(DATABASE_URL="PRIVATE-MARKER")
        reader = Mock(side_effect=[{}, secret])
        with self.assertRaises(RuntimeSecretError):
            release.preflight(
                "production",
                "APPLY delivery360",
                "expected",
                reader,
                lambda: "expected",
                expected_host="app.delivery360.com",
            )
        self.assertEqual(
            [call.args[0] for call in reader.call_args_list],
            [
                ["get", "namespace", "delivery360"],
                ["get", "secret", "delivery360-runtime", "-n", "delivery360"],
            ],
        )

    def test_null_runtime_data_is_a_controlled_failure(self):
        reader = Mock(side_effect=[{}, {"data": None}])
        with self.assertRaises(RuntimeSecretError) as raised:
            release.preflight(
                "production",
                "APPLY delivery360",
                "expected",
                reader,
                lambda: "expected",
                expected_host="app.delivery360.com",
            )
        self.assertEqual(raised.exception.code, "RUNTIME_SECRET")

    def cli(self, directory, runtime):
        directory = Path(directory)
        fixtures = {"runtime": runtime, "tls": tls_secret()}
        (directory / "inputs.json").write_text(json.dumps(fixtures))
        program = directory / "kubectl"
        program.write_text(
            "#!" + sys.executable + "\n"
            "import json,sys\nfrom pathlib import Path\n"
            "root=Path(__file__).parent\nargs=sys.argv[1:]\n"
            "with (root/'calls.jsonl').open('a') as log: log.write(json.dumps(args)+'\\n')\n"
            "if args[:2]==['--context','expected']: args=args[2:]\n"
            "assert args[0] in {'config','get'}\n"
            "data=json.loads((root/'inputs.json').read_text())\n"
            "if args==['config','current-context']: print('expected')\n"
            "elif args[1]=='namespace': print('{}')\n"
            "elif args[2]=='delivery360-runtime': print(json.dumps(data['runtime']))\n"
            "elif args[2]=='delivery360-tls': print(json.dumps(data['tls']))\n"
            "elif args[2]=='delivery360-uploads': print(json.dumps({'status':{'phase':'Bound'},'spec':{'accessModes':['ReadWriteMany']}}))\n"
            "else: raise SystemExit(1)\n"
        )
        program.chmod(0o700)
        environment = {
            **os.environ,
            "PATH": str(directory) + os.pathsep + os.environ["PATH"],
            "SSL_CERT_FILE": write_test_ca(directory),
        }
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(release.ROOT / "scripts/release.py"),
                "preflight",
                "--environment",
                "production",
                "--confirmation",
                "APPLY delivery360",
                "--context",
                "expected",
                "--host",
                "app.delivery360.com",
            ],
            cwd=directory,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
        )
        calls = [
            json.loads(line)
            for line in (directory / "calls.jsonl").read_text().splitlines()
        ]
        return result, calls

    def test_actual_cli_from_another_directory_accepts_valid_settings_and_tls(self):
        with tempfile.TemporaryDirectory() as directory:
            # The CLI must not import application settings or consume this .env.
            Path(directory, ".env").write_text(
                "SECRET_KEY=PRIVATE-MARKER\nJWT_ALGORITHM=none\n"
            )
            result, calls = self.cli(directory, runtime_secret())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "delivery360")
        self.assertEqual(len(calls), 5)

    def test_actual_cli_redacts_values_and_stops_before_tls_after_bad_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            result, calls = self.cli(
                directory, runtime_secret(DATABASE_URL="PRIVATE-MARKER")
            )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("[RUNTIME_DATABASE_URL]", result.stderr)
        self.assertNotIn("PRIVATE-MARKER", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(len(calls), 3)

    def test_error_codes_cannot_be_used_to_reflect_private_input(self):
        error = RuntimeSecretError("PRIVATE-MARKER")
        self.assertEqual(error.code, "RUNTIME_SECRET")
        self.assertNotIn("PRIVATE-MARKER", str(error))

    def test_optional_worker_timezone_accepts_known_iana_overrides(self):
        for value in ("America/Caracas", "UTC", "America/New_York"):
            with self.subTest(value=value):
                validate_runtime_secret(runtime_secret(CELERY_TIMEZONE=value))

    def test_invalid_timezone_is_redacted_before_any_cluster_apply(self):
        for value in ("", "../PRIVATE-MARKER", "PRIVATE-MARKER"):
            with self.subTest(value=value):
                self.rejected(runtime_secret(CELERY_TIMEZONE=value), "RUNTIME_TIMEZONE")


if __name__ == "__main__":
    unittest.main()
