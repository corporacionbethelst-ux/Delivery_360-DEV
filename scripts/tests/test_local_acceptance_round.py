"""Native technical evidence cannot grant human or production acceptance."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

import yaml
from scripts import local_acceptance_round as subject

REVISION = "a" * 40


def fixture(name):
    value = dict(checks=["real native assertion"], errors=[])
    if name == "sessions":
        value.update(configuration_restored=True, session_proof=dict(
            logout_clears_credentials=True, protected_navigation_denied=True,
            fresh_login_verified=True, separate_browser_contexts=True))
    elif name == "order_pricing":
        value.update(creation_posts=1, lost_response_after_real_commit=True,
                     orientation_proofs=[dict(width=w, height=h) for w, h in
                                         [(390, 844), (844, 390), (320, 844), (568, 320)]])
    elif name == "lifecycle":
        value.update(rider_otp_proof=dict(server_statuses=[400, 400, 200],
                                         accepted_completion_requests=1,
                                         rejected_money_unchanged=True,
                                         recovered_by_get_without_replay=True))
        value["checks"] += [
            "four completed orders agree with their deliveries; completion replay cannot pay twice",
            "operator cancellation is denied; administrative cancellation prevents further delivery progress",
        ]
    elif name == "mail_otp":
        value.update(real_api=True, real_smtp=True, tls_verified=True,
                     mailbox_auth_required=True, otp_exposed_in_report=False,
                     source_revision=REVISION)
    elif name == "collections":
        value["method_matrix"] = dict(verified_usd="4.00", cases=[
            dict(method=m, currency=c, received=r, usd="1.00",
                 independent_review=True, same_key_replay=True,
                 duplicate_rejected=True, bank_verified=False)
            for m, c, r in [("EFECTIVO", "USD", "1.00"), ("EFECTIVO", "VES", "1.50"),
                            ("TRANSFERENCIA", "VES", "1.50"), ("PAGO_MOVIL", "VES", "1.50")]
        ])
        value["checks"].append("collection validation is centered in landscape and dismissal preserves the original form without writing")
    elif name == "refunds":
        value["refund_orientations"] = [dict(width=w, height=h) for w, h in [(844, 390), (320, 844)]]
        value["checks"] += [
            "all partial refunds settle the original 0.50 USD and exactly 0.75 VES without rounding overpayment",
            "refund validation is centered in landscape and dismissal leaves the book unchanged",
        ]
    elif name in {"manager_orders", "cashbook", "financial_exact"}:
        value.update(history_preserved=True, writes=[])
    elif name == "shifts":
        value.update(real_api=True, fixtures_removed=True, original_protected_data_unchanged=True,
                     accepted_fixture_writes=[dict(operation=o) for o in ["create", "start", "end", "cancel"]])
    elif name == "currency":
        value.update(synthetic_rates_only=True, automatic_bcv_verified=False,
                     legacy_snapshot_before={"orders": "unchanged"},
                     legacy_snapshot_after={"orders": "unchanged"})
    elif name == "order_creation_lookup":
        value.update(real_api=True, business_writes=[], original_total="0.50", current_total="0.70")
    return value


class AcceptanceRoundTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.outcomes = dict.fromkeys(subject.EVIDENCE, "success")
        for name, (relative,) in subject.EVIDENCE.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(fixture(name)))

    def review(self):
        return subject.review(self.root, self.outcomes, REVISION, "123")

    def test_fifteen_cases_are_bound_to_native_results_without_human_approval(self):
        result = self.review()
        self.assertEqual(result["counts"]["technical_passed"], 15)
        self.assertTrue(result["all_technical_checks_passed"])
        self.assertEqual(result["source_revision"], REVISION)
        self.assertEqual(result["run_id"], 123)
        self.assertFalse(result["human_acceptance"])
        self.assertFalse(result["changes_readiness"])
        self.assertFalse(result["operator_declarations_created"])
        self.assertTrue(all(c["human_acceptance"] == "pending" for c in result["cases"]))
        self.assertTrue(all(e["sha256"].startswith("sha256:") for e in result["evidence"].values()))

    def test_failed_skipped_cancelled_and_missing_steps_never_pass_their_cases(self):
        for status in ("failure", "cancelled", "skipped", ""):
            with self.subTest(status=status):
                self.outcomes["collections"] = status
                result = self.review()
                self.assertFalse(result["all_technical_checks_passed"])
                self.assertTrue(all(c["status"] != "technical_passed" for c in result["cases"]
                                    if c["id"] in {"fin.cash", "fin.mobile", "ui.feedback", "ui.mobile"}))

    def test_success_outcome_needs_the_actual_valid_file(self):
        path = self.root / subject.EVIDENCE["sessions"][0]
        path.unlink()
        self.assertFalse(self.review()["all_technical_checks_passed"])
        for raw in ['{"checks": ["ok"], "checks": ["private"]}', "[]", '{"checks": []}']:
            path.write_text(raw)
            result = self.review()
            self.assertEqual(result["evidence"]["sessions"]["status"], "blocked")
            self.assertNotIn("private", json.dumps(result))

    def test_native_assertions_errors_source_and_scope_are_required(self):
        for name in subject.EVIDENCE:
            original = fixture(name)
            mutations = [
                {**original, "checks": []}, {**original, "errors": ["PRIVATE_BANK_REFERENCE"]},
                {**original, "source_revision": "b" * 40},
                {**original, "human_acceptance": True},
                {**original, "bank_transfer_performed": True},
            ]
            for value in mutations:
                with self.subTest(name=name):
                    self.assertFalse(subject.validate_evidence(name, value, REVISION))

    def test_all_four_methods_and_independent_reviews_are_needed(self):
        original = fixture("collections")
        for index in range(4):
            value = copy.deepcopy(original)
            value["method_matrix"]["cases"].pop(index)
            self.assertFalse(subject.validate_evidence("collections", value, REVISION))
            for key in ("independent_review", "same_key_replay", "duplicate_rejected"):
                value = copy.deepcopy(original)
                value["method_matrix"]["cases"][index][key] = False
                self.assertFalse(subject.validate_evidence("collections", value, REVISION))

    def test_positive_shapes_cannot_replace_execution_or_portrait_landscape_proofs(self):
        for name, field, bad in [
            ("lifecycle", "rider_otp_proof", {}),
            ("sessions", "session_proof", None),
            ("collections", "method_matrix", []),
            ("refunds", "refund_orientations", []),
            ("order_pricing", "creation_posts", 2),
            ("order_pricing", "orientation_proofs", [{"width": 390, "height": 844}]),
            ("shifts", "accepted_fixture_writes", []),
            ("mail_otp", "otp_exposed_in_report", True),
        ]:
            value = fixture(name)
            value[field] = bad
            self.assertFalse(subject.validate_evidence(name, value, REVISION))

    def test_workflow_reviews_the_same_native_step_outcomes_and_keeps_the_suite(self):
        workflow = yaml.load((subject.ROOT / ".github/workflows/ci-cd.yml").read_text(), Loader=yaml.BaseLoader)
        steps = workflow["jobs"]["local-functional-test"]["steps"]
        step = next(s for s in steps if s.get("id") == "acceptance_round")
        self.assertIn("always()", step["if"])
        self.assertNotIn("continue-on-error", step)
        bindings = json.loads(step["env"]["SCENARIO_RESULTS"])
        self.assertEqual(set(bindings), set(subject.EVIDENCE))
        for name in bindings:
            self.assertEqual(bindings[name], "${{ steps." + name + ".outcome }}")
            self.assertTrue(any(s.get("id") == name for s in steps))
        self.assertEqual(step["env"]["SOURCE_REVISION"], "${{ github.event.pull_request.head.sha || github.sha }}")
        self.assertIn("local_acceptance_round.py", step["run"])
        self.assertLess(steps.index(next(s for s in steps if s.get("id") == "recovery")), steps.index(step))
        self.assertEqual(workflow["jobs"]["local-functional-test"]["timeout-minutes"], "92")

    def test_invalid_revision_and_run_metadata_are_rejected(self):
        for revision, run in [("short", "123"), (REVISION, "0"), (REVISION, "123\n")]:
            with self.assertRaises(ValueError):
                subject.review(self.root, {}, revision, run)


if __name__ == "__main__":
    unittest.main()
