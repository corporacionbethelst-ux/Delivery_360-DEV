"""Reject unsafe targets and optimistic or substituted worker close evidence."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from scripts.check_sync_rate_shutdown import (
    COUNTS,
    FLAGS,
    STRATEGIES,
    main,
    probe,
    validate_image_result,
    validate_report,
    validate_target,
)


def report():
    return dict(
        version=1,
        uid=10001,
        writes_user_tables=False,
        strategies=[
            dict(strategy=s, **COUNTS, **{name: True for name in FLAGS})
            for s in STRATEGIES
        ],
    )


def facts():
    return dict(
        container="a" * 64,
        image="sha256:" + "b" * 64,
        pid=0,
        running=False,
        restarts=0,
        exit_code=0,
        oom_killed=False,
        runtime_error=False,
        started_at="2026-12-17T10:00:00Z",
        finished_at="2026-12-17T10:00:01Z",
        user="10001:10001",
        read_only=True,
        cap_drop=["ALL"],
        security_opt=["no-new-privileges"],
    )


class SyncRateShutdownProbeTests(unittest.TestCase):
    def test_complete_three_strategy_report(self):
        self.assertEqual(validate_report(report())["successful_closes"], 3)

    def test_actual_nonroot_image_success(self):
        self.assertTrue(validate_image_result(report(), facts())["clean_exit"])

    def test_explicit_isolated_targets(self):
        for url in [
            "redis://localhost:63798/15",
            "redis://127.0.0.1/15",
            "redis://[::1]:6379/15",
            "redis://backend-redis-ci:6379/15",
        ]:
            with self.subTest(url=url):
                self.assertEqual(validate_target(url, True), url)

    def test_flag_required_before_importing_application_or_connecting(self):
        for value in [False, None, 1, "true"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_target("redis://localhost/15", value)
        with self.assertRaises(ValueError):
            probe("redis://localhost/15")

    def test_remote_credentials_other_databases_and_parameters_rejected(self):
        for url in [
            "redis://example.com/15",
            "redis://127.0.0.2/15",
            "redis://localhost.evil.test/15",
            "redis://user:private@localhost/15",
            "redis://localhost/0",
            "redis://localhost/150",
            "redis://localhost/15/",
            "redis://localhost/15?db=0",
            "redis://localhost/15#private",
            "rediss://localhost/15",
            "http://localhost/15",
            "redis://localhost:0/15",
            "redis://localhost:65536/15",
            "redis://localhost:invalid/15",
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_target(url, True)

    def test_command_validates_before_any_probe_io(self):
        with patch("scripts.check_sync_rate_shutdown.probe") as operation:
            for args in [
                ["--redis-url", "redis://localhost/15"],
                ["--redis-url", "redis://example.com/15", "--allow-isolated-rate-test"],
            ]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    main(args)
            operation.assert_not_called()

    def test_missing_extra_and_private_fields_rejected(self):
        base = report()
        cases = [
            {},
            {**base, "redis_url": "private"},
            {k: v for k, v in base.items() if k != "writes_user_tables"},
        ]
        extra = deepcopy(base)
        extra["strategies"][0]["key"] = "private"
        cases.append(extra)
        for data in cases:
            with self.subTest(fields=list(data)), self.assertRaises(ValueError):
                validate_report(data)

    def test_missing_duplicate_or_unknown_strategy_rejected(self):
        base = report()
        for rows in [
            [],
            base["strategies"][:2],
            [base["strategies"][0]] * 3,
            list(reversed(base["strategies"])),
        ]:
            with self.subTest(rows=len(rows)), self.assertRaises(ValueError):
                validate_report({**base, "strategies": rows})

    def test_counts_cannot_be_booleans_negative_or_optimistic(self):
        for name, expected in COUNTS.items():
            for value in [False, True, -1, "1", expected + 1]:
                data = report()
                data["strategies"][0][name] = value
                with self.subTest(name=name, value=value), self.assertRaises(
                    ValueError
                ):
                    validate_report(data)

    def test_every_close_phase_and_no_sql_fact_required(self):
        for name in FLAGS:
            data = report()
            data["strategies"][0][name] = False
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_report(data)
        with self.assertRaises(ValueError):
            validate_report({**report(), "writes_user_tables": True})

    def test_uid_and_version_types_and_actual_root_rejected(self):
        for key in ["uid", "version"]:
            for value in [False, True, -1, "10001"]:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    validate_report({**report(), key: value})
        with self.assertRaises(ValueError):
            validate_image_result({**report(), "uid": 0}, facts())

    def test_image_identity_and_restrictions_cannot_be_substituted(self):
        for key, value in [
            ("container", "invalid"),
            ("image", "latest"),
            ("user", "root"),
            ("read_only", False),
            ("cap_drop", []),
            ("security_opt", []),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_image_result(report(), {**facts(), key: value})
        with self.assertRaises(ValueError):
            validate_image_result(report(), {**facts(), "environment": "private"})

    def test_crash_sigkill_oom_restart_and_live_process_rejected(self):
        for key, value in [
            ("exit_code", 1),
            ("exit_code", 137),
            ("exit_code", 143),
            ("exit_code", False),
            ("oom_killed", True),
            ("runtime_error", True),
            ("restarts", 1),
            ("running", True),
            ("pid", 101),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_image_result(report(), {**facts(), key: value})

    def test_finish_before_start_and_nonaware_timestamp_rejected(self):
        for value in ["2026-12-17T09:59:00Z", "2026-12-17T10:00:01", "not-a-date"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_image_result(report(), {**facts(), "finished_at": value})


if __name__ == "__main__":
    unittest.main()
