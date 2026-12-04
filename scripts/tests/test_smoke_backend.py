"""Startup retries remain bounded and do not relax readiness assertions."""

import json
import unittest
from unittest.mock import patch

from scripts import smoke_backend as smoke


class ReadinessTests(unittest.TestCase):
    def test_non_json_startup_then_structured_readiness(self):
        ready = {"checks": {"database": True, "redis": True}}
        with patch.object(smoke, "response", side_effect=[
            json.JSONDecodeError("startup", "private-body", 0),
            (200, ready, {}),
        ]) as response, patch.object(smoke.time, "sleep") as sleep:
            self.assertEqual(smoke.wait_ready("http://127.0.0.1:8073", 200), ready)
            self.assertEqual(response.call_count, 2)
            sleep.assert_called_once_with(0.5)

    def test_persistent_invalid_json_fails_at_deadline_without_body(self):
        with patch.object(smoke, "response", side_effect=json.JSONDecodeError(
            "startup", "private-body", 0,
        )), patch.object(smoke.time, "monotonic", side_effect=[0, 0.1, 1]), patch.object(smoke.time, "sleep"):
            with self.assertRaises(SystemExit) as error:
                smoke.wait_ready("http://127.0.0.1:8073", 200, timeout=0.5)
            self.assertNotIn("private-body", str(error.exception))

    def test_wrong_http_status_does_not_pass(self):
        with patch.object(smoke, "response", return_value=(503, {}, {})), patch.object(
            smoke.time, "monotonic", side_effect=[0, 1],
        ), patch.object(smoke.time, "sleep") as sleep:
            with self.assertRaises(SystemExit):
                smoke.wait_ready("http://127.0.0.1:8073", 200, timeout=0.5)
            sleep.assert_not_called()

    def test_expected_redis_outage_status_is_preserved(self):
        data = {"checks": {"database": True, "redis": False}}
        with patch.object(smoke, "response", return_value=(503, data, {})):
            self.assertEqual(smoke.wait_ready("http://127.0.0.1:8073", 503), data)

    def test_structured_but_wrong_dependency_checks_still_fail_main(self):
        with patch("sys.argv", ["smoke", "--base-url", "http://127.0.0.1:8073"]), patch.object(
            smoke, "wait_ready", return_value={"checks": {"database": False, "redis": True}},
        ):
            with self.assertRaises(AssertionError):
                smoke.main()

    def test_remote_url_remains_rejected_before_io(self):
        with patch("sys.argv", ["smoke", "--base-url", "https://example.invalid"]), patch.object(
            smoke, "wait_ready",
        ) as wait:
            with self.assertRaises(SystemExit):
                smoke.main()
            wait.assert_not_called()


if __name__ == "__main__":
    unittest.main()
