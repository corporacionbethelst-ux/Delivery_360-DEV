"""A diagnostic reader cannot become a dispatch client or approve a provider."""
import copy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts import local_provider_readiness as tool
from scripts.tests.test_provider_scope_review import fixture


class LocalProviderReadinessTests(unittest.TestCase):
    def call(self, *, operator_status=403, changed=False):
        source = SimpleNamespace(source={"api_port": 8000})
        rows = {"orders": {"rows": 1, "sha256": "a" * 64}}
        def authenticated(owner, role, factory):
            number = tool.ROLES.index(role) + 1
            def request(path):
                if path == "/api/v1/auth/me":
                    return 200, {"id": f"00000000-0000-4000-8000-{number:012d}", "role": role}, None
                if role in ("SUPERADMIN", "GERENTE"):
                    return 200, fixture(), None
                return operator_status if role == "OPERADOR" else 403, None, "http_status"
            return SimpleNamespace(request=request)
        after = copy.deepcopy(rows)
        if changed:
            after["orders"]["rows"] += 1
        with patch.object(tool.bench, "verify_target", return_value="sha256:" + "a" * 64), \
             patch.object(tool.bench, "authenticated_client", side_effect=authenticated), \
             patch.object(tool.bench, "snapshot", side_effect=[rows, after]), \
             patch.object(tool.ProviderClient, "request", return_value=(401, None, "http_status")):
            return tool.run(source, "a" * 40, ["EMAIL"])

    def test_real_lab_contract_preserves_false_external_claims(self):
        report = self.call()
        self.assertEqual(report["access_checks"], {
            "anonymous": 401, "SUPERADMIN": 200, "GERENTE": 200, "OPERADOR": 403, "REPARTIDOR": 403,
        })
        self.assertIs(report["protected_data_unchanged"], True)
        self.assertIs(report["external_delivery_verified"], False)
        self.assertIs(report["production_scope_verified"], False)
        self.assertNotIn("00000000", str(report))

    def test_unexpected_operator_access_cannot_produce_success_report(self):
        with self.assertRaises(ValueError):
            self.call(operator_status=200)

    def test_changed_protected_data_cannot_produce_success_report(self):
        with self.assertRaises(ValueError):
            self.call(changed=True)

    def test_dispatch_and_foreign_urls_are_blocked_before_transport(self):
        client = tool.ProviderClient(8000)
        with patch.object(tool.bench, "build_opener") as opener:
            for path in ("/api/v1/notifications/test-send", "https://example.com", tool.PATH + "?token=x"):
                with self.assertRaises(ValueError):
                    client.request(path)
            opener.assert_not_called()

    def test_invalid_scope_or_revision_precedes_target_and_login(self):
        with patch.object(tool.bench, "verify_target") as verify:
            for revision, channels in (("bad", []), ("a" * 40, ["BANK"])):
                with self.assertRaises(ValueError):
                    tool.run(Mock(), revision, channels)
            verify.assert_not_called()
