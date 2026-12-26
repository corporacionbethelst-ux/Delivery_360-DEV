"""Continuous capacity, honest scope, exact percentiles and private bundles."""

import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts import business_capacity as business
from scripts.tests import test_local_rider_mixed as old

IMAGE = "sha256:" + "a" * 64
REVISION = "b" * 40


class BusinessCapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = old.MixedTests().exercise()[0]
        cls.reference, cls.digest = business.read_profile()
        d = copy.deepcopy(cls.original)
        duration = cls.reference["minimum_duration_seconds"]
        count = duration // 15 + 1
        template = d["rounds"][0]
        d["rounds"] = []
        for index in range(count):
            row = copy.deepcopy(template)
            row.update(
                index=index,
                started_offset_seconds=index * 15,
                completed_offset_seconds=index * 15 + 0.2,
                configured_workers=50,
                observed_peak_rider_cycles=50,
            )
            for s in row["samples"]:
                s["milliseconds"] = 10
            d["rounds"].append(row)
        d.update(
            expected_rounds=count,
            completed_rounds=count,
            measured_elapsed_seconds=duration + 0.2,
        )
        d["workload"].update(
            duration_seconds=duration,
            expected_rounds=count,
            expected_requests=count * 150,
        )
        d["session_maintenance"] = [
            dict(
                round_index=index,
                samples=[
                    dict(
                        endpoint=endpoint,
                        slot=slot,
                        status=200,
                        error=None,
                        milliseconds=10,
                    )
                    for slot in business.maintenance_slots(index)
                    for endpoint in ["session_refresh", "session_identity"]
                ],
            )
            for index in business.maintenance_indices(count)
        ]
        d["laboratory_preparation"] = dict(
            documents_directory_ready=True, existed_before=True
        )
        cls.report = d

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.directory = self.root / "bundle"

    def bundle(self, data=None):
        business.write_bundle(
            self.directory, data or self.report, self.reference, self.digest, REVISION
        )

    def read(self):
        return business.read_bundle(
            self.directory, self.reference, self.digest, REVISION
        )

    def result(self, data=None):
        return business.review(data or self.report, self.reference, IMAGE)

    def test_full_duration_and_original_unchanged_without_production_claim(self):
        before = copy.deepcopy(self.report)
        r = self.result()
        self.assertTrue(r["reference_met"])
        self.assertEqual(self.report, before)
        self.assertEqual(r["observed_riders"], 50)
        self.assertEqual(
            r["observed_duration_seconds"], self.reference["minimum_duration_seconds"]
        )
        for k in [
            "reference_is_production_slo",
            "representative_business_mix",
            "business_slo_verified",
            "production_capacity_verified",
            "authenticity_verified",
            "changes_readiness",
        ]:
            self.assertIs(r[k], False)

    def test_exact_boundary_and_per_endpoint_failure_are_recomputed(self):
        d = copy.deepcopy(self.report)
        for row in d["rounds"]:
            for s in row["samples"]:
                s["milliseconds"] = 1000 if s["endpoint"] == "heartbeat" else 1
        self.assertTrue(self.result(d)["reference_met"])
        for row in d["rounds"]:
            for s in row["samples"]:
                if s["endpoint"] == "heartbeat":
                    s["milliseconds"] = 1000.001
        r = self.result(d)
        self.assertFalse(r["reference_met"])
        self.assertEqual(r["violations"], ["p95_exceeded:heartbeat"])

    def test_single_tail_does_not_silently_change_whole_run_percentile(self):
        d = copy.deepcopy(self.report)
        d["rounds"][0]["samples"][0]["milliseconds"] = 1500
        r = self.result(d)
        self.assertTrue(r["reference_met"])
        self.assertEqual(r["endpoint_p95_ms"]["heartbeat"], 10)

    def test_summary_cannot_hide_slow_samples(self):
        d = copy.deepcopy(self.report)
        for row in d["rounds"]:
            for s in row["samples"]:
                s["milliseconds"] = 1001
        d["summary"] = {"p95": 1}
        self.assertFalse(self.result(d)["reference_met"])

    def test_duplicate_slots_missing_round_failed_request_and_bad_cadence_rejected(
        self,
    ):
        for kind in ["duplicate", "round", "request", "cadence", "duration"]:
            d = copy.deepcopy(self.report)
            if kind == "duplicate":
                d["rounds"][0]["samples"][0] = d["rounds"][0]["samples"][1]
            if kind == "round":
                d["rounds"].pop()
            if kind == "request":
                d["rounds"][0]["samples"][0]["status"] = 429
            if kind == "cadence":
                d["rounds"][1]["started_offset_seconds"] = 0
            if kind == "duration":
                d["measured_elapsed_seconds"] = 1
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.result(d)

    def test_wrong_image_and_failed_preservation_never_pass(self):
        with self.assertRaises(ValueError):
            business.review(self.report, self.reference, "sha256:" + "c" * 64)
        for key in [
            "documents_removed",
            "fixtures_removed",
            "original_data_unchanged",
            "original_uploads_unchanged",
        ]:
            d = copy.deepcopy(self.report)
            d[key] = False
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.result(d)

    def test_fake_worker_metadata_rejected(self):
        for key, value in [
            ("configured_workers", 49),
            ("observed_peak_rider_cycles", True),
            ("observed_peak_rider_cycles", 51),
        ]:
            d = copy.deepcopy(self.report)
            d["rounds"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.result(d)

    def test_legacy_bounds_stay300_unless_explicitly_extended(self):
        with self.assertRaises(ValueError):
            business.capacity_review.review(self.report, IMAGE, 120, 2000)
        self.assertTrue(
            business.capacity_review.review(self.original, IMAGE, 30, 60000)[
                "local_objectives_met"
            ]
        )
        with self.assertRaises(ValueError):
            business.mixed.paced.validate_options(1800, 15, None)
        business.mixed.paced.validate_options(
            1800, 15, None, duration_limit_seconds=3600
        )

    def test_reference_scope_types_bounds_and_confirmation_are_strict(self):
        for key, value in [
            ("riders", True),
            ("riders", 51),
            ("maximum_p95_ms", 2000),
            ("minimum_duration_seconds", 899),
            ("minimum_duration_seconds", 3601),
            ("representative_business_mix", True),
            ("duration_source", "assumed_approved"),
            ("gps_interval_seconds", 5),
        ]:
            p = copy.deepcopy(self.reference)
            p[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                business.profile(p)

    def test_private_roundtrip_and_digest_of_actual_bytes(self):
        self.bundle()
        d, digest = self.read()
        self.assertEqual(d, self.report)
        self.assertEqual(
            digest,
            "sha256:"
            + hashlib.sha256(
                (self.directory / "manifest.json").read_bytes()
            ).hexdigest(),
        )
        self.assertEqual(self.directory.stat().st_mode & 0o777, 0o700)
        self.assertTrue(
            all(f.stat().st_mode & 0o777 == 0o600 for f in self.directory.iterdir())
        )
        self.assertEqual(
            len(list(self.directory.iterdir())),
            len(self.report["rounds"]) + len(self.report["session_maintenance"]) + 1,
        )

    def test_existing_evidence_is_not_overwritten(self):
        self.bundle()
        raw = (self.directory / "manifest.json").read_bytes()
        with self.assertRaises(ValueError):
            self.bundle()
        self.assertEqual((self.directory / "manifest.json").read_bytes(), raw)

    def test_tampered_round_extra_file_and_symlink_fail_closed(self):
        self.bundle()
        f = self.directory / "round-0000.json"
        raw = f.read_bytes()
        f.write_bytes(raw + b" ")
        with self.assertRaises(ValueError):
            self.read()
        f.write_bytes(raw)
        extra = self.directory / "extra"
        extra.write_text("private")
        with self.assertRaises(ValueError):
            self.read()
        extra.unlink()
        outside = self.root / "outside"
        outside.write_bytes(raw)
        f.unlink()
        f.symlink_to(outside)
        with self.assertRaises(OSError):
            self.read()
        self.assertEqual(outside.read_bytes(), raw)

    def test_traversal_duplicate_round_revision_profile_and_size_mismatch_rejected(
        self,
    ):
        self.bundle()
        f = self.directory / "manifest.json"
        original = json.loads(f.read_text())
        for kind in ["path", "duplicate", "revision", "profile", "digest", "size"]:
            m = copy.deepcopy(original)
            if kind == "path":
                m["rounds"][0]["file"] = "../outside"
            if kind == "duplicate":
                m["rounds"][1] = m["rounds"][0]
            if kind == "revision":
                m["source_revision"] = "c" * 40
            if kind == "profile":
                m["profile"]["maximum_p95_ms"] = 999
            if kind == "digest":
                m["profile_sha256"] = "sha256:" + "d" * 64
            if kind == "size":
                m["rounds"][0]["bytes"] = True
            f.write_text(json.dumps(m))
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.read()

    def test_duplicate_json_keys_are_rejected(self):
        self.bundle()
        (self.directory / "manifest.json").write_text('{"schema":1,"schema":1}')
        with self.assertRaises(ValueError):
            self.read()

    def test_partial_measurement_is_retained_but_not_accepted(self):
        d = copy.deepcopy(self.report)
        d.update(passed=False, rounds=d["rounds"][:1])
        self.bundle(d)
        self.assertTrue((self.directory / "manifest.json").exists())
        with self.assertRaises(ValueError):
            self.read()

    def test_nonfinite_or_oversized_data_cannot_create_evidence(self):
        d = copy.deepcopy(self.report)
        d["rounds"][0]["samples"][0]["milliseconds"] = float("nan")
        with self.assertRaises(ValueError):
            self.bundle(d)
        self.assertFalse(self.directory.exists())
        with self.assertRaises(ValueError):
            self.result(d)
        with patch.object(business, "TOTAL_LIMIT", 100), self.assertRaises(ValueError):
            self.bundle()
        self.assertFalse(self.directory.exists())

    def test_samples_and_public_review_exclude_private_fields(self):
        self.bundle()
        d, _ = self.read()
        self.assertTrue(
            all(
                set(s) == {"endpoint", "slot", "status", "error", "milliseconds"}
                for r in d["rounds"]
                for s in r["samples"]
            )
        )
        r = self.result(d)
        self.assertNotIn("protected_snapshots", r)
        self.assertNotIn("uploads", r)


if __name__ == "__main__":
    unittest.main()


class SessionMaintenanceTests(unittest.TestCase):
    def test_renewals_cover_each_identity_once_per_ten_minute_cycle(self):
        indices = business.maintenance_indices(121)
        self.assertEqual(len(indices), 51)
        for start in [4, 44, 84]:
            self.assertEqual(
                [
                    slot
                    for index in indices
                    if start <= index < start + 17
                    for slot in business.maintenance_slots(index)
                ],
                list(range(50)),
            )
        self.assertTrue(
            all(len(business.maintenance_slots(index)) <= 3 for index in indices)
        )

    def test_renewal_corruption_or_failure_cannot_pass(self):
        ref, digest = business.read_profile()
        base = BusinessCapacityTests.report
        for kind in ["missing", "index", "status", "duplicate", "nan"]:
            d = copy.deepcopy(base)
            if kind == "missing":
                d["session_maintenance"].pop()
            if kind == "index":
                d["session_maintenance"][0]["round_index"] = 0
            if kind == "status":
                d["session_maintenance"][0]["samples"][0]["status"] = 429
            if kind == "duplicate":
                d["session_maintenance"][0]["samples"][0] = d["session_maintenance"][0][
                    "samples"
                ][1]
            if kind == "nan":
                d["session_maintenance"][0]["samples"][0]["milliseconds"] = float("nan")
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                business.review(d, ref, IMAGE)


class RealSessionHookTests(unittest.TestCase):
    def exercise(self, invalid=None):
        from types import SimpleNamespace
        from scripts.tests.test_local_rider_capacity import sessions
        from unittest.mock import Mock

        users = sessions()
        clients = []
        records = []
        calls = []
        for value in users:

            def identity(path, item=value):
                return 200, {"id": item["user_id"], "role": "REPARTIDOR"}, None

            clients.append(
                SimpleNamespace(
                    base="http://127.0.0.1:8088",
                    session=value,
                    token="old",
                    request=identity,
                )
            )
        pairs = [
            dict(slot=i, user_id=s["user_id"], refresh_token="refresh:" + str(i))
            for i, s in enumerate(users)
        ]

        class Response:
            status = 200

            def __init__(self, raw):
                self.raw = raw

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self, maximum):
                return self.raw

        def opened(request, timeout):
            payload = json.loads(request.data)
            slot = int(payload["refresh_token"].split(":")[1])
            calls.append(slot)
            if invalid == "transport":
                raise OSError("PRIVATE-DETAIL")
            body = dict(
                user_id=users[slot]["user_id"],
                role="GERENTE" if invalid == "role" else "REPARTIDOR",
                access_token="access:" + str(slot),
                refresh_token="refresh:" + str(slot),
            )
            return Response(json.dumps(body).encode())

        opener = Mock()
        opener.open.side_effect = opened
        with patch.object(
            business.mixed.cap,
            "fixture_command",
            return_value={"refresh_sessions": pairs},
        ), patch.object(business, "build_opener", return_value=opener):
            hook = business.session_hook(records)(Mock(), users, "private-run")
            hook(clients, 0)
            self.assertFalse(calls)
            if invalid:
                with self.assertRaises((ValueError, OSError)):
                    hook(clients, 4)
            else:
                for index in range(1, 22):
                    hook(clients, index)
        return records, calls, clients

    def test_real_refresh_protocol_is_paced_and_maintains_owner_identity(self):
        records, calls, clients = self.exercise()
        self.assertEqual(calls, list(range(50)))
        self.assertEqual(len(records), 17)
        self.assertTrue(
            all(c.token == "access:" + str(i) for i, c in enumerate(clients))
        )
        self.assertNotIn("refresh:", json.dumps(records))
        self.assertNotIn("access:", json.dumps(records))

    def test_revoked_or_wrong_role_and_transport_failure_never_update_token(self):
        for mode in ["role", "transport"]:
            with self.subTest(mode=mode):
                records, calls, clients = self.exercise(mode)
                self.assertFalse(records)
                self.assertEqual(clients[0].token, "old")

    def test_session_initialization_failure_still_removes_owned_documents_and_rows(
        self,
    ):
        original = business.mixed.run

        def failed(*args):
            raise ValueError("PRIVATE-DETAIL")

        def wrapped(*args, **kwargs):
            return original(*args, **kwargs, session_hook=failed)

        with patch.object(business.mixed, "run", side_effect=wrapped):
            data, commands, _ = old.MixedTests().exercise()
        self.assertFalse(data["passed"])
        self.assertTrue(data["fixtures_removed"])
        self.assertTrue(data["documents_removed"])
        self.assertEqual(commands[-2:], ["docs:cleanup", "rows:cleanup"])
        self.assertNotIn("PRIVATE-DETAIL", json.dumps(data))


class CapacityWorkflowTests(unittest.TestCase):
    def test_reference_measurement_is_required_without_weakening_existing_jobs(self):
        import yaml

        workflow = yaml.load(
            (business.ROOT / ".github/workflows/ci-cd.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        job = workflow["jobs"]["business-capacity"]
        self.assertEqual(job["timeout-minutes"], "90")
        self.assertIn(
            "business-capacity", workflow["jobs"]["release-readiness"]["needs"]
        )
        commands = "\n".join(step.get("run", "") for step in job["steps"])
        self.assertIn("capacity_resources.py run", commands)
        self.assertIn("capacity_resources.py review", commands)
        self.assertIn("business_capacity.py review", commands)
        self.assertIn("--expected-image", commands)
        self.assertIn("--expected-revision", commands)
        self.assertNotIn("continue-on-error", str(job))
        self.assertNotIn("--require-reference", commands)
        self.assertIn("report['reference_met']", commands)
        self.assertIn("business-capacity-reference", str(job))


class FreshLaboratoryPreparationTests(unittest.TestCase):
    def test_fresh_volume_prepares_only_documents_before_measurement(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "sentinel").write_bytes(b"preserve")
            self.assertFalse(business.prepare_document_directory(root))
            self.assertEqual((root / "sentinel").read_bytes(), b"preserve")
            self.assertTrue((root / "documents").is_dir())
            self.assertEqual(list((root / "documents").iterdir()), [])
            self.assertEqual(
                set(p.name for p in root.iterdir()), {"sentinel", "documents"}
            )

    def test_existing_documents_and_contents_are_retained(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            documents = root / "documents"
            documents.mkdir()
            sentinel = documents / "existing.pdf"
            sentinel.write_bytes(b"keep-exact")
            self.assertTrue(business.prepare_document_directory(root))
            self.assertEqual(sentinel.read_bytes(), b"keep-exact")
            self.assertEqual(list(documents.iterdir()), [sentinel])

    def test_links_files_and_missing_volume_never_adopt_or_mutate_external_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outside = root / "outside"
            outside.mkdir()
            link = root / "link"
            link.symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                business.prepare_document_directory(link)
            self.assertFalse((outside / "documents").exists())
            uploads = root / "uploads"
            uploads.mkdir()
            (uploads / "documents").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                business.prepare_document_directory(uploads)
            self.assertFalse(list(outside.iterdir()))
            (uploads / "documents").unlink()
            (uploads / "documents").write_bytes(b"keep-file")
            with self.assertRaises(ValueError):
                business.prepare_document_directory(uploads)
            self.assertEqual((uploads / "documents").read_bytes(), b"keep-file")
            with self.assertRaises(ValueError):
                business.prepare_document_directory(root / "missing")

    def test_cli_prepares_volume_before_runner_snapshots_and_retains_private_result(
        self,
    ):
        from unittest.mock import Mock

        BusinessCapacityTests.setUpClass()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            events = []
            tool = Mock()
            report = copy.deepcopy(BusinessCapacityTests.report)
            report["session_maintenance"] = []

            def verify(value):
                events.append("verify")

            def prepare(value):
                events.append("prepare")
                return dict(documents_directory_ready=True, existed_before=False)

            def run(*args, **kwargs):
                events.append("measure")
                return report

            with patch(
                "sys.argv",
                [
                    "business_capacity",
                    "run",
                    "--output-dir",
                    str(root / "bundle"),
                    "--revision",
                    REVISION,
                ],
            ), patch.object(
                business.mixed.cap.bench.recovery, "Recovery", return_value=tool
            ), patch.object(
                business.mixed.cap.bench, "verify_target", side_effect=verify
            ), patch.object(
                business, "prepare_laboratory_documents", side_effect=prepare
            ), patch.object(
                business.mixed, "run", side_effect=run
            ):
                business.main()
            self.assertEqual(events, ["verify", "prepare", "measure"])
            manifest = json.loads((root / "bundle/manifest.json").read_text())
            self.assertEqual(
                manifest["report_header"]["laboratory_preparation"],
                dict(documents_directory_ready=True, existed_before=False),
            )
            self.assertNotIn("token", json.dumps(manifest))
