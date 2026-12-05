"""Four sessions, scoped rows and denied cross-role access without Docker."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import local_role_reads as reads


def uid(n):
    return f"00000000-0000-4000-a000-{n:012d}"


class RoleReadTests(unittest.TestCase):
    def clients(
        self, *, duplicate=False, wrong_profile=False, leaked=False, denied_status=403
    ):
        actors = {}
        for index, role in enumerate(reads.ROLES):
            actor_id = uid(1 if duplicate and index == 1 else index + 1)

            def request(path, *, role=role, actor_id=actor_id):
                if path == "/api/v1/auth/me":
                    return 200, {"id": actor_id, "role": role}, None
                if path == reads.PROFILE:
                    return (
                        200,
                        {
                            "id": uid(100),
                            "user_id": uid(999) if wrong_profile else actor_id,
                        },
                        None,
                    )
                owned = role == "REPARTIDOR"
                if path != (reads.OWNED if owned else reads.MANAGEMENT):
                    return denied_status, None, "http_status"
                row = {
                    "id": uid(200),
                    "rider_id": uid(100),
                    "assigned_rider_id": uid(999) if leaked and owned else uid(100),
                    "customer_phone": "private-phone",
                }
                return (
                    200,
                    {
                        "total": 1,
                        "limit": 20,
                        "offset": 0,
                        "items": [row],
                        "owner_rider_id": uid(100),
                    },
                    None,
                )

            actors[role] = Mock(request=request, token="private-token")
        return actors

    def exercise(self, *, actors=None, changed=False, max_p95_ms=None):
        actors = actors or self.clients()
        before = {"orders": {"rows": 1, "sha256": "before"}}
        after = {"orders": {"rows": 2, "sha256": "after"}} if changed else before
        with patch.object(
            reads.bench, "verify_target", return_value="sha256:" + "a" * 64
        ), patch.object(
            reads.bench,
            "authenticated_client",
            side_effect=lambda tool, role, factory: actors[role],
        ) as auth, patch.object(
            reads.bench, "snapshot", side_effect=[before, after]
        ):
            report = reads.run(Mock(), max_p95_ms)
            self.assertEqual(
                [c.args[1] for c in auth.call_args_list], list(reads.ROLES)
            )
            return report

    def test_four_distinct_sessions_preserve_data_and_validate_denials(self):
        report = self.exercise()
        self.assertTrue(report["passed"])
        self.assertEqual([s["requests"] for s in report["stages"]], [12, 12])
        self.assertEqual(report["workload"]["authenticated_accounts"], 4)
        self.assertEqual(report["workload"]["measured_requests"], 24)
        self.assertTrue(
            all(r["passed"] and r["status"] == 403 for r in report["access_checks"])
        )
        self.assertFalse(report["fifty_rider_sessions_verified"])
        self.assertFalse(report["production_capacity_verified"])
        text = json.dumps(report)
        for private in ["private-phone", "private-token", uid(4), uid(100)]:
            self.assertNotIn(private, text)
        for stage in report["stages"]:
            self.assertEqual(set(stage["endpoints"]), set(reads.ROLES))
            self.assertTrue(
                all(v["requests"] == 3 for v in stage["endpoints"].values())
            )

    def test_duplicate_identities_and_wrong_profile_stop_before_snapshots(self):
        for actors in [self.clients(duplicate=True), self.clients(wrong_profile=True)]:
            with patch.object(reads.bench, "verify_target"), patch.object(
                reads.bench,
                "authenticated_client",
                side_effect=lambda tool, role, factory: actors[role],
            ), patch.object(reads.bench, "snapshot") as snapshot:
                with self.assertRaises(ValueError):
                    reads.run(Mock())
                snapshot.assert_not_called()

    def test_assignment_alias_conflict_is_a_failed_sample_not_a_leaked_row(self):
        report = self.exercise(actors=self.clients(leaked=True))
        self.assertFalse(report["passed"])
        self.assertEqual(sum(s["failed"] for s in report["stages"]), 6)
        self.assertNotIn(uid(999), json.dumps(report))

    def test_unexpected_cross_role_access_fails_with_successful_read_metrics(self):
        report = self.exercise(actors=self.clients(denied_status=200))
        self.assertFalse(report["passed"])
        self.assertTrue(all(s["failed"] == 0 for s in report["stages"]))
        self.assertFalse(any(r["passed"] for r in report["access_checks"]))

    def test_changed_business_data_fails(self):
        self.assertFalse(self.exercise(changed=True)["passed"])

    def test_explicit_latency_target_is_applied_to_every_role_and_stage(self):
        def stage(client, workers, count, roles):
            return {
                "configured_workers": workers,
                "failed": 0,
                "endpoints": {
                    role: {"successful_latency_ms": {"p95": 2}} for role in roles
                },
            }

        with patch.object(reads.burst, "stage", side_effect=stage):
            report = self.exercise(max_p95_ms=1)
            self.assertFalse(report["passed"])
            self.assertEqual(len(report["latency_objective"]["violations"]), 8)
            self.assertTrue(self.exercise(max_p95_ms=2)["passed"])

    def test_failed_report_is_written_with_private_permissions(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.json"
            report = self.exercise(changed=True)
            with patch("sys.argv", ["roles", "--output", str(output)]), patch.object(
                reads.bench.recovery, "Recovery"
            ), patch.object(reads.bench, "verify_target"), patch.object(
                reads, "run", return_value=report
            ), self.assertRaises(
                SystemExit
            ):
                reads.main()
            self.assertEqual(json.loads(output.read_text()), report)
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)

    def test_scope_requires_profile_owner_metadata_and_both_assignment_fields(self):
        body = {
            "items": [],
            "total": 0,
            "limit": 20,
            "offset": 0,
            "owner_rider_id": uid(100),
        }
        self.assertTrue(reads.valid_owned_page(body, uid(100)))
        for owner in [None, uid(101), "bad"]:
            self.assertFalse(reads.valid_owned_page(body, owner))
        for invalid in [
            None,
            [],
            {**body, "total": True},
            {**body, "owner_rider_id": uid(999)},
        ]:
            self.assertFalse(reads.valid_owned_page(invalid, uid(100)))

    def test_transport_failure_is_sanitized(self):
        actor = Mock()
        actor.request.side_effect = RuntimeError("private-token")
        result = reads.Sampler({"REPARTIDOR": actor}, uid(100)).sample("REPARTIDOR")
        self.assertEqual(result["error"], "transport")
        self.assertNotIn("private-token", json.dumps(result))

    def test_invalid_threshold_or_foreign_target_prevents_authentication(self):
        with patch.object(reads.bench, "verify_target") as target, self.assertRaises(
            ValueError
        ):
            reads.run(Mock(), True)
        target.assert_not_called()
        with patch.object(
            reads.bench, "verify_target", side_effect=ValueError("foreign")
        ), patch.object(reads.bench, "authenticated_client") as auth:
            with self.assertRaises(ValueError):
                reads.run(Mock())
            auth.assert_not_called()

    def test_role_client_allows_only_fixed_reads_and_login_post(self):
        client = reads.RoleClient(8088)
        with patch.object(reads.bench, "build_opener") as opener:
            for path, form in [
                ("https://external.test", None),
                ("/api/v1/orders", {}),
                (reads.OWNED, {}),
                (reads.PROFILE, {}),
                ("/api/v1/orders/my/page?limit=200&offset=0", None),
            ]:
                with self.assertRaises(ValueError):
                    client.request(path, form)
            opener.assert_not_called()

    def test_existing_output_or_symlink_does_not_touch_docker(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "report.json"
            p.symlink_to(Path(temp) / "missing")
            with patch("sys.argv", ["roles", "--output", str(p)]), patch.object(
                reads.bench.recovery, "Recovery"
            ) as tool, self.assertRaises(ValueError):
                reads.main()
            tool.assert_not_called()

    def test_authentication_rejects_unknown_role_before_http(self):
        with patch.object(reads.bench, "Client") as client:
            for role in ["AUDITOR", "CLIENTE", None, []]:
                with self.assertRaises(ValueError):
                    reads.bench.authenticated_client(Mock(), role)
            client.assert_not_called()

    def test_requested_role_must_match_authenticated_role(self):
        tool = Mock(source={"api_port": 8088})
        client = Mock()
        client.request.side_effect = [
            (200, {"checks": {"database": True, "redis": True}}, None),
            (200, {"access_token": "private-token"}, None),
            (200, {"role": "SUPERADMIN"}, None),
        ]
        with patch.object(
            reads.bench.local_test.ACCOUNTS.__class__,
            "read_text",
            return_value=json.dumps(
                {"GERENTE": {"email": "test", "password": "private"}}
            ),
        ), self.assertRaises(ValueError):
            reads.bench.authenticated_client(tool, "GERENTE", lambda port: client)


if __name__ == "__main__":
    unittest.main()
