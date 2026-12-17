"""Graceful shutdown facts cannot substitute killed or different processes."""

import unittest

from scripts.check_shared_rate_budget import validate_shutdown


def records():
    before = [
        dict(
            container=str(i + 1) * 64,
            pid=100 + i,
            started_at="2026-12-17T10:00:00Z",
            restarts=0,
            image="sha256:" + "a" * 64,
            uid=10001,
            running=True,
            read_only=True,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges"],
            host_ip="127.0.0.1",
            host_port=8074 + i,
        )
        for i in range(2)
    ]
    after = [
        dict(
            container=x["container"],
            pid=0,
            image=x["image"],
            started_at=x["started_at"],
            finished_at="2026-12-17T10:01:00Z",
            restarts=0,
            running=False,
            exit_code=0,
            oom_killed=False,
            runtime_error=False,
            graceful_shutdown_complete=True,
            server_process_finished=True,
        )
        for x in before
    ]
    return before, after


class SharedRateShutdownTests(unittest.TestCase):
    def test_clean_stop_and_graceful_sigterm_are_accepted(self):
        before, after = records()
        after[1]["exit_code"] = 143
        self.assertEqual(validate_shutdown(before, after)["graceful_stops"], 2)

    def test_sigkill_crash_and_non_integer_exit_codes_rejected(self):
        for value in [137, 1, 139, False, "0"]:
            before, after = records()
            after[0]["exit_code"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_shutdown(before, after)

    def test_exit_zero_or_sigterm_without_both_completion_markers_rejected(self):
        for code in [0, 143]:
            for field in ["graceful_shutdown_complete", "server_process_finished"]:
                before, after = records()
                after[0]["exit_code"] = code
                after[0][field] = False
                with self.subTest(code=code, field=field), self.assertRaises(
                    ValueError
                ):
                    validate_shutdown(before, after)

    def test_running_oom_runtime_failure_or_active_pid_rejected(self):
        for field, value in [
            ("running", True),
            ("oom_killed", True),
            ("runtime_error", True),
            ("pid", 123),
        ]:
            before, after = records()
            after[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_shutdown(before, after)

    def test_replaced_image_identity_start_or_restarted_process_rejected(self):
        for field, value in [
            ("container", "f" * 64),
            ("image", "sha256:" + "b" * 64),
            ("started_at", "2026-12-17T10:00:01Z"),
            ("restarts", 1),
        ]:
            before, after = records()
            after[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_shutdown(before, after)

    def test_missing_duplicate_extra_or_private_facts_rejected(self):
        before, after = records()
        cases = [
            [],
            after[:1],
            [after[0], after[0]],
            after + [after[0]],
            [{**after[0], "environment": "private"}, after[1]],
        ]
        for rows in cases:
            with self.subTest(rows=len(rows)), self.assertRaises(ValueError):
                validate_shutdown(before, rows)

    def test_finish_before_start_malformed_or_naive_timestamp_rejected(self):
        for timestamp in ["2026-12-17T09:59:00Z", "not-a-date", "2026-12-17T10:01:00"]:
            before, after = records()
            after[0]["finished_at"] = timestamp
            with self.subTest(timestamp=timestamp), self.assertRaises(
                (ValueError, TypeError)
            ):
                validate_shutdown(before, after)

    def test_original_process_restrictions_remain_required(self):
        for field, value in [
            ("uid", 0),
            ("read_only", False),
            ("cap_drop", []),
            ("host_ip", "0.0.0.0"),
        ]:
            before, after = records()
            before[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_shutdown(before, after)


if __name__ == "__main__":
    unittest.main()
