"""Real audit acceptance is required without weakening existing manager checks."""

from pathlib import Path
import unittest
import yaml


class SystemAuditGateTests(unittest.TestCase):
    def test_real_audit_browser_is_in_required_manager_scenario(self):
        root = Path(__file__).resolve().parents[2]
        data = yaml.load(
            (root / ".github/workflows/ci-cd.yml").read_text(), Loader=yaml.BaseLoader
        )
        job = data["jobs"]["local-functional-test"]
        step = next(s for s in job["steps"] if s.get("id") == "manager_orders")
        self.assertNotIn("continue-on-error", step)
        self.assertEqual(
            step["run"].strip().splitlines()[1:],
            [
                'python frontend/e2e/local-manager-orders.browser.py --chromium "$chromium" --wait-request-window --artifacts-dir browser-real/manager-orders',
                'python frontend/e2e/local-system-audit.browser.py --chromium "$chromium" --wait-request-window --artifacts-dir browser-real/system-audit',
            ],
        )
        self.assertIn(
            "local-functional-test", data["jobs"]["release-readiness"]["needs"]
        )


if __name__ == "__main__":
    unittest.main()
