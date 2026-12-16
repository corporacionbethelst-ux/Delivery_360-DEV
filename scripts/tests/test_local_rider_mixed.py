"""Mixed GPS contracts: real sequencing, safe samples and conservative cleanup."""

import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from scripts import local_rider_mixed as load
from scripts.tests.test_local_rider_capacity import sessions, uid
from scripts.tests.test_local_rider_sustained import Clock


class MixedTests(unittest.TestCase):
    def exercise(
        self,
        bad=None,
        doc_cleanup=None,
        seed_fail=False,
        changed=False,
        upload_changed=False,
        stage=None,
    ):
        clock = Clock()
        tool = Mock(source=dict(api_port=12345, instance="a" * 16))
        commands = []
        baseline = {"users": {"rows": 2, "sha256": "original"}}
        files = {"documents": {"kind": "directory"}}
        states = [baseline, {"users": {"rows": 3}} if changed else baseline]
        uploads = [
            files,
            (
                {"documents": {"kind": "directory"}, "foreign": {}}
                if upload_changed
                else files
            ),
        ]

        def fixture(tool, action, run_id):
            commands.append("rows:" + action)
            if action == "seed":
                if seed_fail:
                    raise ValueError("private-token")
                return {"sessions": sessions()}
            return {"remaining_fixture_rows": 0}

        def documents(tool, action, run_id):
            commands.append("docs:" + action)
            if action == "seed":
                return dict(
                    approved_documents=200, physical_files=200, eligible_riders=50
                )
            if doc_cleanup == "error":
                raise ValueError("private-file")
            return dict(
                remaining_document_rows=(
                    False if doc_cleanup == "bool" else 1 if doc_cleanup else 0
                ),
                remaining_document_folders=0,
            )

        def request(client, path, form=None):
            s = client.session
            if path == "/api/v1/auth/me":
                return (
                    200,
                    dict(
                        id=s["user_id"],
                        role="GERENTE" if bad == "identity" else "REPARTIDOR",
                    ),
                    None,
                )
            if path == client.foreign_path:
                return (200 if bad == "foreign" else 403), None, None
            lat = round(10 + s["slot"] / 1000 + client.cycle_index / 10000, 6)
            lng = round(-66 - s["slot"] / 1000 - client.cycle_index / 10000, 6)
            if path == load.cap.PATHS["profile"]:
                return (
                    200,
                    dict(
                        id=s["rider_id"],
                        user_id=uid(999) if bad == "owner" else s["user_id"],
                        status="ACTIVO",
                        is_online=True,
                        last_lat=999 if bad == "coordinates" else lat,
                        last_lng=lng,
                        last_location_at=client.stamp,
                    ),
                    None,
                )
            items = (
                []
                if bad == "empty"
                else [
                    dict(
                        id=s["order_id"],
                        rider_id=s["rider_id"],
                        assigned_rider_id=s["rider_id"],
                    )
                ]
            )
            return (
                200,
                dict(
                    total=len(items),
                    limit=20,
                    offset=0,
                    items=items,
                    owner_rider_id=s["rider_id"],
                ),
                None,
            )

        def heartbeat(client, lat, lng):
            client.cycle_index = round(
                (lat - 10 - client.session["slot"] / 1000) * 10000
            )
            client.stamp = f"2026-12-16T00:00:{client.cycle_index:02d}.000000Z"
            if bad == "429":
                return 429, None, "http_status"
            if bad == "transport":
                raise OSError("private-token")
            return (
                200,
                dict(status="wrong" if bad == "ack" else "ok", timestamp=client.stamp),
                None,
            )

        with patch.object(
            load.cap.bench, "verify_target", return_value="sha256:" + "a" * 64
        ), patch.object(load.cap, "snapshot", side_effect=states), patch.object(
            load, "uploads_snapshot", side_effect=uploads
        ), patch.object(
            load.cap, "fixture_command", side_effect=fixture
        ), patch.object(
            load, "document_command", side_effect=documents
        ), patch.object(
            load.MixedClient, "request", request
        ), patch.object(
            load.MixedClient, "heartbeat", heartbeat
        ):
            if stage:
                with patch.object(
                    load,
                    "stage",
                    side_effect=lambda clients, index: stage(clock, clients, index),
                ):
                    result = load.run(
                        tool, 30, 15, 2000, clock=clock, sleep=clock.sleep
                    )
            else:
                result = load.run(tool, 30, 15, 2000, clock=clock, sleep=clock.sleep)
        return result, commands, clock

    def test_all_fifty_cover_gps_profile_orders_in_three_paced_rounds(self):
        r, c, clock = self.exercise()
        self.assertTrue(r["passed"])
        self.assertEqual(r["summary"]["requests"], 450)
        self.assertEqual(r["completed_rounds"], 3)
        self.assertGreaterEqual(r["measured_elapsed_seconds"], 30)
        for row in r["rounds"]:
            self.assertEqual(
                {(s["slot"], s["endpoint"]) for s in row["samples"]},
                {(i, n) for i in range(50) for n in load.ENDPOINTS},
            )
        self.assertEqual(c, ["rows:seed", "docs:seed", "docs:cleanup", "rows:cleanup"])
        self.assertNotIn("private-token", json.dumps(r))
        self.assertFalse(r["production_capacity_verified"])
        self.assertFalse(r["business_slo_verified"])

    def test_sample_schema_contains_no_identity_coordinates_or_token(self):
        r, _, _ = self.exercise()
        for row in r["rounds"]:
            for s in row["samples"]:
                self.assertEqual(
                    set(s), {"endpoint", "slot", "status", "error", "milliseconds"}
                )

    def test_foreign_orders_must_be_denied(self):
        r, _, _ = self.exercise(bad="foreign")
        self.assertFalse(r["passed"])
        self.assertNotIn("rounds", r)

    def test_actual_role_is_required(self):
        r, _, _ = self.exercise(bad="identity")
        self.assertFalse(r["passed"])
        self.assertNotIn("rounds", r)

    def test_429_stops_without_a_profile_read_or_another_round(self):
        r, _, clock = self.exercise(bad="429")
        self.assertFalse(r["passed"])
        self.assertEqual(len(r["rounds"]), 1)
        self.assertEqual(r["summary"]["requests"], 50)
        self.assertEqual(
            {s["endpoint"] for s in r["rounds"][0]["samples"]}, {"heartbeat"}
        )
        self.assertFalse(clock.sleeps)

    def test_coordinates_must_match_the_acknowledged_write(self):
        r, _, _ = self.exercise(bad="coordinates")
        self.assertFalse(r["passed"])
        self.assertEqual(r["summary"]["requests"], 100)

    def test_profile_owner_must_match(self):
        r, _, _ = self.exercise(bad="owner")
        self.assertFalse(r["passed"])
        self.assertEqual(r["measurement_error"], "round_failed")

    def test_own_order_cannot_be_empty(self):
        r, _, _ = self.exercise(bad="empty")
        self.assertFalse(r["passed"])

    def test_wrong_ack_is_rejected(self):
        r, _, _ = self.exercise(bad="ack")
        self.assertFalse(r["passed"])
        self.assertEqual(r["summary"]["requests"], 50)

    def test_transport_failure_is_redacted(self):
        r, _, _ = self.exercise(bad="transport")
        self.assertFalse(r["passed"])
        self.assertNotIn("private-token", json.dumps(r))

    def test_seed_ack_loss_still_attempts_document_then_row_cleanup(self):
        r, c, _ = self.exercise(seed_fail=True)
        self.assertFalse(r["passed"])
        self.assertTrue(r["fixtures_removed"])
        self.assertEqual(c, ["rows:seed", "docs:cleanup", "rows:cleanup"])

    def test_unknown_documents_block_rider_cascade(self):
        r, c, _ = self.exercise(doc_cleanup="error")
        self.assertFalse(r["passed"])
        self.assertFalse(r["fixtures_removed"])
        self.assertNotIn("rows:cleanup", c)
        self.assertNotIn("private-file", json.dumps(r))

    def test_remaining_documents_block_rider_cascade(self):
        for value in ["remaining", "bool"]:
            with self.subTest(value=value):
                r, c, _ = self.exercise(doc_cleanup=value)
                self.assertFalse(r["passed"])
                self.assertNotIn("rows:cleanup", c)

    def test_original_database_change_fails(self):
        r, _, _ = self.exercise(changed=True)
        self.assertFalse(r["passed"])
        self.assertFalse(r["original_data_unchanged"])

    def test_original_upload_change_fails(self):
        r, _, _ = self.exercise(upload_changed=True)
        self.assertFalse(r["passed"])
        self.assertFalse(r["original_uploads_unchanged"])

    def test_round_overrun_does_not_catch_up(self):
        actual = load.stage

        def slow(clock, clients, index):
            r = actual(clients, index)
            clock.now += 16
            return r

        r, _, clock = self.exercise(stage=slow)
        self.assertFalse(r["passed"])
        self.assertEqual(r["measurement_error"], "cadence_overrun")
        self.assertFalse(clock.sleeps)

    def test_late_timestamp_is_rejected(self):
        s = sessions()[0]
        client = load.MixedClient(12345, s, uid(999))
        client.last_timestamp = load.timestamp("2026-12-16T00:00:00Z")
        with patch.object(
            client,
            "heartbeat",
            return_value=(
                200,
                dict(status="ok", timestamp="2026-12-16T00:00:00Z"),
                None,
            ),
        ):
            self.assertEqual(client.cycle(0)[0]["error"], "invalid_gps_response")

    def test_timestamp_format_and_utc_are_explicit(self):
        self.assertEqual(
            load.timestamp("2026-12-16T00:00:00Z"),
            load.timestamp("2026-12-16T00:00:00"),
        )
        for value in [None, "2026-12-16", "2026-12-16T00:00:00-04:00", "invalid"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                load.timestamp(value)


class DocumentFilesTests(unittest.TestCase):
    def plan(self):
        return load.documents.document_plan(
            "00000000-0000-4000-a000-000000000182", "a" * 16
        )

    def test_plan_has_two_hundred_distinct_documents(self):
        p = self.plan()
        self.assertEqual(len({d["id"] for r in p for d in r["documents"]}), 200)

    def test_files_are_exclusive_and_original_root_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "original.pdf").write_bytes(b"original")
            p = self.plan()
            load.documents.create_files(root, p)
            self.assertTrue(all(load.documents.check_directory(root, r) for r in p))
            load.documents.remove_files(root, p)
            self.assertEqual([x.name for x in root.iterdir()], ["original.pdf"])

    def test_existing_directory_is_never_adopted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = self.plan()
            folder = root / p[-1]["rider_id"]
            folder.mkdir()
            with self.assertRaises(ValueError):
                load.documents.create_files(root, p)
            self.assertEqual(list(root.iterdir()), [folder])

    def test_unknown_file_blocks_all_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = self.plan()
            load.documents.create_files(root, p)
            (root / p[-1]["rider_id"] / "foreign.txt").write_text("foreign")
            with self.assertRaises(ValueError):
                load.documents.remove_files(root, p)
            self.assertTrue(
                (root / p[0]["rider_id"] / p[0]["documents"][0]["filename"]).exists()
            )

    def test_symlink_blocks_deletion_without_touching_its_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = self.plan()
            load.documents.create_files(root, p)
            target = root / "original"
            target.write_bytes(b"original")
            file = root / p[0]["rider_id"] / p[0]["documents"][0]["filename"]
            file.unlink()
            file.symlink_to(target)
            with self.assertRaises(ValueError):
                load.documents.remove_files(root, p)
            self.assertEqual(target.read_bytes(), b"original")

    def test_changed_marker_or_file_is_not_removed(self):
        for which in ["marker", "file"]:
            with self.subTest(which=which), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                p = self.plan()
                load.documents.create_files(root, p)
                f = (
                    root
                    / p[0]["rider_id"]
                    / (
                        ".mixed182.json"
                        if which == "marker"
                        else p[0]["documents"][0]["filename"]
                    )
                )
                f.write_text("changed")
                with self.assertRaises((ValueError, json.JSONDecodeError)):
                    load.documents.remove_files(root, p)
                self.assertEqual(f.read_text(), "changed")

    def test_partial_and_repeated_cleanup_is_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = self.plan()
            load.documents.create_files(root, p[:2])
            (root / p[0]["rider_id"] / p[0]["documents"][0]["filename"]).unlink()
            load.documents.remove_files(root, p)
            load.documents.remove_files(root, p)
            self.assertFalse(list(root.iterdir()))

    def test_missing_marker_preserves_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = self.plan()
            folder = root / p[0]["rider_id"]
            folder.mkdir()
            with self.assertRaises(ValueError):
                load.documents.remove_files(root, p)
            self.assertTrue(folder.exists())


if __name__ == "__main__":
    unittest.main()
