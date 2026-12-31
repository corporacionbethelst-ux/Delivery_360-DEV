"""The private rule package and its engine checks remain mandatory."""
import json
from pathlib import Path
import unittest
import yaml

ROOT=Path(__file__).resolve().parents[2]


class MonitoringContractTests(unittest.TestCase):
    def read(self,name):
        return json.loads((ROOT/"infrastructure/monitoring"/name).read_text())

    def test_each_rule_has_an_engine_firing_case_and_fixed_public_annotations(self):
        rules=self.read("rules.json")["groups"][0]["rules"]
        tests=self.read("rules.test.json")["tests"]
        covered={c["alertname"] for t in tests for c in t["alert_rule_test"] if c["exp_alerts"]}
        self.assertEqual({r["alert"] for r in rules},covered)
        self.assertEqual(len(rules),6)
        self.assertEqual(len({r["alert"] for r in rules}),6)
        for rule in rules:
            self.assertEqual(set(rule["labels"]),{"severity","component"})
            self.assertEqual(rule["labels"]["component"],"api")
            self.assertTrue(rule["annotations"]["summary"])

    def test_local_configuration_has_bounded_scrapes_and_no_notification_destinations(self):
        config=self.read("prometheus.example.json")
        self.assertNotIn("alerting",config)
        scrape=config["scrape_configs"][0]
        self.assertEqual(scrape["static_configs"],[{"targets":["127.0.0.1:8000"]}])
        self.assertFalse(scrape["follow_redirects"])
        self.assertEqual(scrape["metrics_path"],"/metrics")
        self.assertEqual(scrape["scrape_timeout"],"4s")
        self.assertEqual(scrape["sample_limit"],1200)
        self.assertNotIn("authorization",scrape)
        self.assertNotIn("http_headers",scrape)

    def test_rule_checker_is_pinned_to_the_official_release_asset(self):
        lock=self.read("promtool-lock.json")
        self.assertEqual(lock["version"],"v3.17.0")
        self.assertEqual(lock["sha256"],"9a73a05033c76ccec9dba2285eabdd897d347186908fa79417356f915fdb9427")
        self.assertEqual(lock["url"],"https://github.com/prometheus/prometheus/releases/download/v3.17.0/prometheus-3.17.0.linux-amd64.tar.gz")
        self.assertEqual(lock["member"],"prometheus-3.17.0.linux-amd64/promtool")
        self.assertEqual(lock["scope"],"ci_rule_validation_only")

    def test_actual_rule_engine_and_checksum_are_required_by_the_release_contract(self):
        flow=yaml.load((ROOT/".github/workflows/ci-cd.yml").read_text(),Loader=yaml.BaseLoader)
        steps=flow["jobs"]["release-contract"]["steps"]
        prepare=next(s for s in steps if s.get("name")=="Prepare the official checksum-pinned Prometheus rule checker")
        engine=next(s for s in steps if s.get("name")=="Verify monitoring configuration and real firing/recovery rules")
        self.assertLess(steps.index(prepare),steps.index(engine))
        self.assertIn(self.read("promtool-lock.json")["url"],prepare["run"])
        self.assertIn("hashlib.file_digest",prepare["run"])
        self.assertNotIn("--insecure",prepare["run"])
        for command in ("check rules rules.json","check config prometheus.example.json",
                        "test rules rules.test.json"):
            self.assertIn(command,engine["run"])
        self.assertEqual(engine["working-directory"],"infrastructure/monitoring")
        self.assertNotIn("continue-on-error",engine)
        self.assertIn("release-contract",flow["jobs"]["release-readiness"]["needs"])

    def test_real_metrics_and_memory_checks_extend_the_existing_workload(self):
        flow=yaml.load((ROOT/".github/workflows/ci-cd.yml").read_text(),Loader=yaml.BaseLoader)
        steps=flow["jobs"]["local-functional-test"]["steps"]
        native=next(s for s in steps if s.get("id")=="rider_mixed")
        self.assertIn("local_rider_mixed.py",native["run"])
        self.assertIn("require_observed=True",native["run"])
        self.assertIn("api_image_id=image",native["run"])
        self.assertNotIn("continue-on-error",native)
        worker=flow["jobs"]["business-worker-capacity"]["steps"]
        review=next(s for s in worker if s.get("name")=="Independently require the agreed one-second business reference")
        self.assertLess(review["run"].index("business_worker_capacity.py review"),
                        review["run"].index("capacity_headroom.py"))
        self.assertIn("driver_startup_through_measurement",review["run"])


if __name__=="__main__": unittest.main()
