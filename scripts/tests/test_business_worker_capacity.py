"""A real broker trace is required; partial, eager or foreign work cannot pass."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
import tempfile
from unittest.mock import Mock, patch

import yaml
from scripts import business_worker_capacity as load, business_worker_fixture as fixture
from scripts.tests.test_local_rider_capacity import sessions

IMAGE = "sha256:" + "a" * 64


def evidence():
    windows = [
        dict(index=i, started_at=10000 + i * 15, completed_at=10002 + i * 15)
        for i in range(61)
    ]
    cycles = [
        dict(
            slot=i,
            started_at=10000 + i * 60,
            opened_at=10001 + i * 60,
            completed_at=10031 + i * 60,
            verified=True,
        )
        for i in range(15)
    ]
    tasks = []
    for slot in range(30):
        index = (slot // 2) * 4 + slot % 2
        tasks.append(
            dict(
                slot=slot,
                round_index=index,
                alerts_created=1 - slot % 2,
                persisted_breach_alerts=1,
                warning_inbox_created=0,
                timing=dict(
                    task=load.TASK,
                    queue="capacity302-"
                    + "a" * 16
                    + "-00000000-0000-4000-8000-000000000001",
                    eager=False,
                    pid=45,
                    state="SUCCESS",
                    started_at=windows[index]["started_at"] + 0.1,
                    completed_at=windows[index]["started_at"] + 0.2,
                ),
            )
        )
    samples = []
    for slot in range(15):
        for endpoint in [
            "create",
            "assign",
            "pickup",
            "start",
            "complete",
            "order_read",
        ]:
            index = slot * 4 + (2 if endpoint in ("complete", "order_read") else 0)
            start = windows[index]["started_at"] + 0.1
            samples.append(
                dict(
                    slot=slot,
                    endpoint=endpoint,
                    started_at=start,
                    completed_at=start + 0.1,
                    status=201 if endpoint == "create" else 200,
                    error=None,
                    milliseconds=100,
                )
            )
    return dict(
        schema=1,
        worker_image=IMAGE,
        worker_limits=dict(
            nano_cpus=1000000000, memory_bytes=536870912, published_ports=False
        ),
        worker_stopped=True,
        business_fixtures_removed=True,
        business_api_samples=samples,
        worker=dict(
            pid=45,
            pool="celery.concurrency.solo:TaskPool",
            max_concurrency=1,
            eager=False,
        ),
        cycles=cycles,
        tasks=tasks,
        windows=windows,
    )


class BusinessWorkerTests(unittest.TestCase):
    def test_approved_profile_and_exported_plan_keep_the_same_workload(self):
        data, digest = load.reference()
        before = copy.deepcopy(data)
        load.validate_reference(data)
        self.assertEqual(data, before)
        self.assertEqual(
            data["order_cycles"] * data["order_cycle_interval_seconds"],
            data["minimum_duration_seconds"],
        )
        self.assertEqual(data["order_cycles"] * data["sla_tasks_per_cycle"], 30)
        self.assertRegex(digest, r"^sha256:[a-f0-9]{64}$")

    def test_modified_cadence_scope_or_worker_cannot_relabel_the_approved_load(self):
        data, _ = load.reference()
        for name, value in [
            ("schema", True),
            ("riders", 50.0),
            ("order_cycle_interval_seconds", 15),
            ("order_completion_offset_seconds", 60),
            ("worker_concurrency", 2),
            ("worker_queue", "celery"),
            ("latency_basis", "fast_rounds"),
            ("approval_basis", "engineering_proposal"),
            ("production_capacity_verified", True),
            ("sla_clock_fixture", "real_customer"),
            ("latency_endpoints", ["heartbeat"]),
            ("unknown", 1),
        ]:
            changed = copy.deepcopy(data)
            changed[name] = value
            with self.subTest(field=name), self.assertRaises(ValueError):
                load.validate_reference(changed)
        for bad in [
            None,
            [],
            {key: value for key, value in data.items() if key != "order_cycles"},
        ]:
            with self.assertRaises(ValueError):
                load.validate_reference(bad)

    def test_mixed_and_read_profiles_cannot_disagree_silently(self):
        reads, digest = load.business.read_profile()
        with patch.object(
            load.business,
            "read_profile",
            return_value=({**reads, "riders": 49}, digest),
        ):
            with self.assertRaises(ValueError):
                load.reference()

    def test_restore_starts_only_the_identified_api_without_setup_dependencies(self):
        import hashlib

        baseline = object.__new__(load.LaboratoryBaseline)
        baseline.image, baseline.rows, baseline.tables = IMAGE, {}, {}
        baseline.api_id, baseline.guards, baseline.phase = (
            "a" * 64,
            "2",
            "backup_verified",
        )
        tool = baseline.tool = Mock()
        tool.source = dict(instance="a" * 16, api_port=8088)
        tool.compose, tool.docker = ["docker", "compose"], ["docker"]
        tool.source_sql.side_effect = ["a" * 16, "0", "2"]
        tool.source_tables.return_value = {}
        workload = Mock()
        workload.channel.command.return_value = {}
        with tempfile.TemporaryDirectory() as folder:
            baseline.path = Path(folder) / "baseline.private"
            raw = b"PGDMPtest-only"
            baseline.path.write_bytes(raw)
            baseline.digest = hashlib.sha256(raw).hexdigest()
            with patch.object(
                load.mixed.cap.bench, "verify_target", return_value=IMAGE
            ), patch.object(
                load.mixed,
                "document_command",
                return_value={
                    "remaining_document_rows": 0,
                    "remaining_document_folders": 0,
                },
            ), patch.object(
                load.mixed.cap.bench.recovery.local_test,
                "api_request",
                return_value=(200, {"checks": {"database": True, "redis": True}}),
            ), patch.object(
                load, "command", side_effect=[{"own_task_keys_removed": True}, {}]
            ):
                baseline.restore(workload, "00000000-0000-4000-8000-000000000001")
        self.assertTrue(baseline.restored)
        self.assertEqual(baseline.phase, "recovery_verified")
        calls = [call.args[0] for call in tool.run.call_args_list]
        self.assertIn(["start", "a" * 64], calls)
        self.assertNotIn(["compose", "start", "api"], calls)
        self.assertTrue(
            any(
                "pg_restore" in args and "--single-transaction" in args
                for args in calls
            )
        )

    def test_measurement_window_does_not_claim_to_observe_later_recovery(self):
        from scripts.tests.test_capacity_resources import (
            report,
            REVISION,
            IMAGE as resource_image,
        )

        data = report()
        data["window"] = "driver_startup_through_measurement"
        with self.assertRaises(ValueError):
            load.capacity_resources.review(data, REVISION, resource_image)
        result = load.capacity_resources.review(
            data, REVISION, resource_image, window="driver_startup_through_measurement"
        )
        self.assertIs(result["sampling_window_includes_setup_and_cleanup"], False)

    def test_recovery_evidence_recomputes_all_unowned_rows_and_keeps_guards(self):
        before = {"table_" + str(i): dict(rows=i, sha256="a" * 64) for i in range(55)}
        extra = dict(
            original_tables=sorted(before),
            laboratory_recovery=dict(
                schema=1,
                mode="exclusive_marked_testing_baseline",
                phase="recovery_verified",
                backup_sha256="b" * 64,
                baseline=before,
                unowned_before_restore=copy.deepcopy(before),
                restored=True,
                historical_guards_preserved=True,
            ),
        )
        self.assertEqual(load.review_laboratory_recovery(extra), 55)
        for field, value in [
            ("historical_guards_preserved", False),
            ("restored", False),
            ("backup_sha256", "invalid"),
            ("schema", True),
            ("phase", "database_restored"),
            ("unowned_before_restore", {}),
        ]:
            data = copy.deepcopy(extra)
            data["laboratory_recovery"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                load.review_laboratory_recovery(data)

    def test_foreign_change_refuses_restore_before_stopping_api(self):
        baseline = object.__new__(load.LaboratoryBaseline)
        baseline.image, baseline.rows = IMAGE, {
            "users": {"rows": 1, "sha256": "a" * 64}
        }
        tool = baseline.tool = Mock()
        workload = Mock()
        workload.channel.command.return_value = {
            "users": {"rows": 2, "sha256": "b" * 64}
        }
        with patch.object(
            load.mixed.cap.bench, "verify_target", return_value=IMAGE
        ), patch.object(
            load.mixed,
            "document_command",
            return_value={
                "remaining_document_rows": 0,
                "remaining_document_folders": 0,
            },
        ):
            with self.assertRaises(ValueError):
                baseline.restore(workload, "00000000-0000-4000-8000-000000000001")
        tool.run.assert_not_called()
        workload.channel.close.assert_not_called()

    def test_tampered_backup_cannot_be_restored(self):
        baseline = object.__new__(load.LaboratoryBaseline)
        baseline.image, baseline.rows, baseline.tables = IMAGE, {}, {}
        tool = baseline.tool = Mock()
        tool.source = {"instance": "a" * 16}
        tool.compose, tool.docker = ["docker", "compose"], ["docker"]
        tool.source_tables.return_value = {}
        tool.source_sql.side_effect = ["a" * 16, "0"]
        workload = Mock()
        workload.channel.command.return_value = {}
        with tempfile.TemporaryDirectory() as folder:
            baseline.path = Path(folder) / "baseline.private"
            baseline.path.write_bytes(b"PGDMPtampered")
            baseline.digest = "a" * 64
            with patch.object(
                load.mixed.cap.bench, "verify_target", return_value=IMAGE
            ), patch.object(
                load.mixed,
                "document_command",
                return_value={
                    "remaining_document_rows": 0,
                    "remaining_document_folders": 0,
                },
            ):
                with self.assertRaises(ValueError):
                    baseline.restore(workload, "00000000-0000-4000-8000-000000000001")
        self.assertFalse(
            any("pg_restore" in call.args[0] for call in tool.run.call_args_list)
        )

    def test_database_preservation_is_recomputed_from_all_table_hashes(self):
        before = {"table_" + str(i): dict(rows=i, sha256="a" * 64) for i in range(55)}
        extra = dict(
            database_snapshots=dict(before=before, after=copy.deepcopy(before)),
            original_tables=sorted(before),
            original_database_unchanged=True,
        )
        self.assertEqual(load.review_database_snapshots(extra), 55)
        for change in ["changed", "missing", "duplicate", "boolean", "hash"]:
            data = copy.deepcopy(extra)
            if change == "changed":
                data["database_snapshots"]["after"]["table_0"]["rows"] = 1
            if change == "missing":
                data.pop("database_snapshots")
            if change == "duplicate":
                data["original_tables"] += ["table_0"]
            if change == "boolean":
                for side in ("before", "after"):
                    data["database_snapshots"][side]["table_0"]["rows"] = True
            if change == "hash":
                for side in ("before", "after"):
                    data["database_snapshots"][side]["table_0"]["sha256"] = "bad"
            with self.subTest(change=change), self.assertRaises(ValueError):
                load.review_database_snapshots(data)

    def test_business_order_payload_uses_required_contact_and_scoped_keys(self):
        run_id = "00000000-0000-4000-8000-000000000001"
        body = fixture.order_payload(run_id, 0)
        self.assertEqual(body["delivery_contact"], "Laboratory recipient")
        self.assertNotIn("external_id", body)
        self.assertEqual(
            len({fixture.order_request_key(run_id, i) for i in range(15)}), 15
        )
        for slot in [True, -1, 15, 50]:
            with self.assertRaises(ValueError):
                fixture.order_request_key(run_id, slot)

    def test_fifteen_committed_cycles_and_thirty_real_worker_tasks(self):
        r = load.review_workload(evidence(), IMAGE)
        self.assertEqual(r["order_cycles_verified"], 15)
        self.assertEqual(r["worker_tasks_verified"], 30)
        self.assertEqual(r["tasks_overlapping_rider_rounds"], 30)
        self.assertEqual(r["repeated_tasks_without_duplicate_alerts"], 15)

    def test_eager_different_image_pid_queue_or_partial_results_cannot_pass(self):
        mutations = [
            lambda d: d.update(worker_image="sha256:" + "b" * 64),
            lambda d: d["worker_limits"].update(published_ports=True),
            lambda d: d["worker_limits"].update(nano_cpus=0),
            lambda d: d.update(worker_stopped=False),
            lambda d: d.update(business_fixtures_removed=False),
            lambda d: d["worker"].update(eager=True),
            lambda d: d["worker"].update(max_concurrency=2),
            lambda d: d["worker"].update(pool="mock"),
            lambda d: d["cycles"].pop(),
            lambda d: d["tasks"].pop(),
            lambda d: d["windows"].pop(),
            lambda d: d["business_api_samples"].pop(),
            lambda d: d["business_api_samples"][0].update(status=400),
            lambda d: d["business_api_samples"][0].update(error="request_failed"),
            lambda d: d["business_api_samples"][0].update(milliseconds=float("nan")),
            lambda d: d["windows"][0].update(completed_at=float("inf")),
            lambda d: d["cycles"][0].update(verified=False),
            lambda d: d["cycles"][0].update(completed_at=None),
            lambda d: d["cycles"][0].update(otp_code="private"),
            lambda d: d["tasks"][0]["timing"].update(eager=True),
            lambda d: d["tasks"][0]["timing"].update(pid=999),
            lambda d: d["tasks"][0]["timing"].update(queue="celery"),
            lambda d: d["tasks"][0]["timing"].update(state="FAILURE"),
            lambda d: d["tasks"][0]["timing"].update(task="app.workers.other"),
            lambda d: d["tasks"][1]["timing"].update(
                queue="capacity302-"
                + "b" * 16
                + "-00000000-0000-4000-8000-000000000001"
            ),
            lambda d: d["tasks"][1].update(alerts_created=1),
            lambda d: d["tasks"][0].update(persisted_breach_alerts=0),
            lambda d: d["tasks"][0].update(warning_inbox_created=1),
            lambda d: d["tasks"][0].update(round_index=3),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutations.index(mutate)):
                d = evidence()
                mutate(d)
                with self.assertRaises((ValueError, TypeError)):
                    load.review_workload(d, IMAGE)

    def test_tasks_finished_before_riders_do_not_count_as_concurrent_load(self):
        d = evidence()
        for t in d["tasks"]:
            t["timing"]["started_at"] -= 5
            t["timing"]["completed_at"] -= 5
        with self.assertRaises(ValueError):
            load.review_workload(d, IMAGE)

    def test_fixture_refuses_production_foreign_context_and_unbounded_slots(self):
        good = dict(
            action="prepare",
            run_id="00000000-0000-4000-8000-000000000001",
            instance="a" * 16,
            slot=0,
        )
        self.assertEqual(str(fixture.validate_context(good, "testing")), good["run_id"])
        for data, env in [
            (good, "production"),
            ({**good, "extra": 1}, "testing"),
            ({**good, "slot": True}, "testing"),
            ({**good, "slot": 30}, "testing"),
            ({**good, "instance": "foreign"}, "testing"),
            ({**good, "action": "purge_all"}, "testing"),
        ]:
            with self.subTest(data=data, env=env), self.assertRaises(ValueError):
                fixture.validate_context(data, env)

    def test_public_report_never_contains_tokens_otp_or_business_identities(self):
        w = load.Workload()
        self.addCleanup(w.pool.shutdown)
        w.token = "PRIVATE_TOKEN"
        w.cycles = [
            dict(
                slot=0,
                started_at=1,
                opened_at=2,
                completed_at=None,
                verified=False,
                order_id="PRIVATE_ORDER",
                delivery_id="PRIVATE_DELIVERY",
                otp_code="PRIVATE_OTP",
            )
        ]
        raw = json.dumps(w.report())
        self.assertNotIn("PRIVATE", raw)
        self.assertNotIn("otp", raw)

    def test_same_riders_keep_owned_seed_and_reject_foreign_or_excess_orders(self):
        s = sessions()[0]
        client = SimpleNamespace(session=s)

        def page(items):
            return dict(
                total=len(items),
                limit=20,
                offset=0,
                owner_rider_id=s["rider_id"],
                items=items,
            )

        seed = dict(
            id=s["order_id"], rider_id=s["rider_id"], assigned_rider_id=s["rider_id"]
        )
        extra = {**seed, "id": "00000000-0000-4000-8000-000000000077"}
        for items, valid in [
            ([seed], True),
            ([seed, extra], True),
            ([extra], False),
            (
                [seed, {**extra, "rider_id": "00000000-0000-4000-8000-000000000099"}],
                False,
            ),
            ([seed, seed], False),
        ]:
            client.request = Mock(return_value=(200, page(items), None))
            sample = load.owned_sample(client, "owned_orders")
            self.assertEqual(sample["error"] is None, valid)

    def test_unknown_or_multiple_private_frames_are_rejected(self):
        tool = Mock(
            source=dict(instance="a" * 16),
            compose=["docker", "compose"],
            docker=["docker"],
        )
        for raw in [
            b"{}",
            b"BUSINESS302:{}\nBUSINESS302:{}",
            b'BUSINESS302:{"fixture_error":"private"}',
        ]:
            tool.run.return_value = raw
            with self.assertRaises(ValueError):
                load.command(tool, "seed", "00000000-0000-4000-8000-000000000001")

    def test_business_capacity_is_a_required_independent_publication_gate(self):
        root = Path(__file__).resolve().parents[2]
        workflow = yaml.safe_load((root / ".github/workflows/ci-cd.yml").read_text())
        self.assertIn(
            "business-worker-capacity", workflow["jobs"]["release-readiness"]["needs"]
        )
        job = workflow["jobs"]["business-worker-capacity"]
        self.assertNotIn("continue-on-error", job)
        self.assertIn("business_worker_capacity.py review", str(job))
        compose = yaml.safe_load((root / "compose.testing.yml").read_text())
        worker = compose["services"]["capacity-worker"]
        self.assertEqual(worker["profiles"], ["capacity"])
        self.assertNotIn("ports", worker)
        self.assertEqual(worker["environment"]["WORKER_SLA_MONITOR_ENABLED"], "true")
        self.assertEqual(worker["environment"]["NOTIFICATIONS_ENABLED"], "false")
        self.assertEqual(worker["environment"]["EMAILS_ENABLED"], "false")
        self.assertIn("--pool=solo", worker["command"])


if __name__ == "__main__":
    unittest.main()
