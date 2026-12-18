"""Saved publication evidence must be complete, consistent and bounded, not trusted blindly."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import release_evidence as evidence
from scripts.release import image_manifest

REPO = "corporacionbethelst-ux/Delivery_360-DEV"
SHA = "a" * 40


def package(root, revision=SHA, run_id=100, backend="b", frontend="c"):
    images = image_manifest(
        REPO, revision, "sha256:" + backend * 64, "sha256:" + frontend * 64
    )
    path = Path(root) / (str(run_id) + ".zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("release-images.json", json.dumps(images))
    run = dict(
        id=run_id,
        run_attempt=1,
        head_sha=revision,
        event="push",
        path=".github/workflows/ci-cd.yml",
        head_branch="main",
        status="completed",
        conclusion="success",
        head_repository=dict(full_name=REPO),
    )
    jobs = dict(
        total_count=17,
        jobs=[
            dict(
                id=run_id * 100 + i,
                run_id=run_id,
                run_attempt=1,
                head_sha=revision,
                name=name,
                status="completed",
                conclusion="success",
                steps=(
                    [
                        dict(name=step, status="completed", conclusion="success")
                        for step in sorted(evidence.PUBLICATION_STEPS)
                    ]
                    if name == "release-images"
                    else []
                ),
            )
            for i, name in enumerate(sorted(evidence.REQUIRED_JOBS), 1)
        ],
    )
    artifact = dict(
        id=run_id + 1000,
        name="release-images",
        expired=False,
        workflow_run=dict(id=run_id, head_sha=revision),
        digest="sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    return dict(run=run, jobs=jobs, artifact=artifact, archive=path)


def verify(value, environment="production", revision=SHA):
    return evidence.verify(
        **value, repository=REPO, revision=revision, environment=environment
    )


class ReleaseEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.value = package(self.root)

    def test_complete_publication_returns_allowlisted_consistency_without_authenticity(
        self,
    ):
        images, report = verify(self.value)
        self.assertEqual(images["revision"], SHA)
        self.assertEqual(report["latest_jobs"], 17)
        self.assertIs(report["publication_evidence_consistent"], True)
        for key in [
            "external_source_authenticity_verified",
            "live_registry_verified",
            "cache_exports_verified",
        ]:
            self.assertIs(report[key], False)
        self.assertNotIn("archive", report)

    def test_verified_archive_bytes_are_parsed_even_if_file_changes_after_hash(self):
        original = zipfile.ZipFile
        expected = image_manifest(REPO, SHA, "sha256:" + "b" * 64, "sha256:" + "c" * 64)
        changed = image_manifest(REPO, SHA, "sha256:" + "d" * 64, "sha256:" + "e" * 64)

        def swap(source, *args, **kwargs):
            with original(self.value["archive"], "w") as archive:
                archive.writestr("release-images.json", json.dumps(changed))
            self.assertFalse(isinstance(source, (str, Path)))
            return original(source, *args, **kwargs)

        with patch.object(evidence.zipfile, "ZipFile", side_effect=swap):
            images, _ = verify(self.value)
        self.assertEqual(images, expected)

    def test_input_objects_remain_unchanged(self):
        before = deepcopy(self.value)
        verify(self.value)
        self.assertEqual(before, self.value)

    def test_document_hashes_are_recomputed_and_private_fields_not_reflected(self):
        self.value["run"]["private"] = "SECRET"
        _, report = verify(self.value)
        raw = json.dumps(
            self.value["run"], sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
        self.assertEqual(report["run_document_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertNotIn("SECRET", json.dumps(report))

    def test_wrong_commit_repo_event_workflow_branch_or_state_rejected(self):
        changes = [
            ("head_sha", "f" * 40),
            ("event", "pull_request"),
            ("path", "other.yml"),
            ("head_branch", "develop"),
            ("status", "in_progress"),
            ("conclusion", "failure"),
            ("head_repository", {"full_name": "someone/else"}),
            ("head_repository", {"full_name": None}),
        ]
        for key, value in changes:
            with self.subTest(key=key):
                data = deepcopy(self.value)
                data["run"][key] = value
                with self.assertRaises(ValueError):
                    verify(data)

    def test_staging_allows_develop_but_unknown_environment_fails(self):
        self.value["run"]["head_branch"] = "develop"
        verify(self.value, environment="staging")
        with self.assertRaises(ValueError):
            verify(self.value, environment="unknown")

    def test_boolean_nonpositive_and_noninteger_run_identifiers_rejected(self):
        for key in ["id", "run_attempt"]:
            for value in [True, 0, -1, 1.0, "1"]:
                with self.subTest(key=key, value=value):
                    data = deepcopy(self.value)
                    data["run"][key] = value
                    with self.assertRaises(ValueError):
                        verify(data)

    def test_partial_job_page_is_rejected(self):
        self.value["jobs"]["total_count"] = 18
        with self.assertRaises(ValueError):
            verify(self.value)

    def test_missing_unexpected_and_skipped_jobs_rejected(self):
        for variant in ["missing", "unknown", "skipped"]:
            data = deepcopy(self.value)
            if variant == "missing":
                data["jobs"]["jobs"].pop()
                data["jobs"]["total_count"] -= 1
            elif variant == "unknown":
                data["jobs"]["jobs"][0]["name"] = "deploy-production"
            else:
                data["jobs"]["jobs"][0]["conclusion"] = "skipped"
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                verify(data)

    def test_latest_failed_attempt_cannot_be_hidden_by_successful_older_one(self):
        data = deepcopy(self.value)
        data["run"]["run_attempt"] = 2
        row = deepcopy(data["jobs"]["jobs"][0])
        row.update(id=9999, run_attempt=2, conclusion="failure")
        data["jobs"]["jobs"].append(row)
        data["jobs"]["total_count"] += 1
        with self.assertRaises(ValueError):
            verify(data)

    def test_successful_retry_keeps_other_successes_and_records_history(self):
        data = deepcopy(self.value)
        data["run"]["run_attempt"] = 2
        row = deepcopy(data["jobs"]["jobs"][0])
        data["jobs"]["jobs"][0]["conclusion"] = "failure"
        row.update(id=9999, run_attempt=2)
        data["jobs"]["jobs"].append(row)
        data["jobs"]["total_count"] += 1
        _, report = verify(data)
        self.assertEqual(report["historical_jobs"], 1)
        self.assertEqual(report["run_attempt"], 2)

    def test_stale_attempt_page_duplicate_job_id_and_future_attempt_rejected(self):
        for variant in ["stale", "duplicate", "future"]:
            data = deepcopy(self.value)
            if variant == "stale":
                data["run"]["run_attempt"] = 2
            elif variant == "duplicate":
                data["jobs"]["jobs"][1]["id"] = data["jobs"]["jobs"][0]["id"]
            else:
                data["jobs"]["jobs"][0]["run_attempt"] = 2
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                verify(data)

    def test_job_wrong_run_or_commit_and_boolean_ids_rejected(self):
        for key, value in [
            ("run_id", 101),
            ("run_id", True),
            ("head_sha", "f" * 40),
            ("id", True),
            ("run_attempt", True),
        ]:
            data = deepcopy(self.value)
            data["jobs"]["jobs"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                verify(data)

    def test_missing_duplicate_failed_or_unfinished_publication_step_rejected(self):
        for variant in ["missing", "duplicate", "failure", "pending"]:
            data = deepcopy(self.value)
            row = next(j for j in data["jobs"]["jobs"] if j["name"] == "release-images")
            if variant == "missing":
                row["steps"].pop()
            elif variant == "duplicate":
                row["steps"].append(deepcopy(row["steps"][0]))
            elif variant == "failure":
                row["steps"][0]["conclusion"] = "failure"
            else:
                row["steps"][0]["status"] = "in_progress"
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                verify(data)

    def test_artifact_wrong_name_expiry_run_or_revision_rejected(self):
        for key, value in [
            ("name", "other"),
            ("expired", True),
            ("expired", 0),
            ("workflow_run", dict(id=101, head_sha=SHA)),
            ("workflow_run", dict(id=100, head_sha="f" * 40)),
            ("id", True),
        ]:
            data = deepcopy(self.value)
            data["artifact"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                verify(data)

    def test_digest_wrong_malformed_or_tampered_archive_rejected(self):
        for digest in ["sha256:" + "0" * 64, "sha512:" + "0" * 64, None]:
            data = deepcopy(self.value)
            data["artifact"]["digest"] = digest
            with self.subTest(digest=digest), self.assertRaises(ValueError):
                verify(data)
        self.value["archive"].write_bytes(
            self.value["archive"].read_bytes() + b"tampered"
        )
        with self.assertRaises(ValueError):
            verify(self.value)

    def rewrite(self, entries):
        with zipfile.ZipFile(
            self.value["archive"], "w", zipfile.ZIP_DEFLATED
        ) as archive:
            for name, body in entries:
                archive.writestr(name, body)
        self.value["artifact"]["digest"] = (
            "sha256:" + hashlib.sha256(self.value["archive"].read_bytes()).hexdigest()
        )

    def test_zip_extra_duplicate_absolute_parent_and_backslash_entries_rejected(self):
        body = json.dumps(
            image_manifest(REPO, SHA, "sha256:" + "b" * 64, "sha256:" + "c" * 64)
        )
        for entries in [
            [("release-images.json", body), ("extra", b"x")],
            [("/release-images.json", body)],
            [("../release-images.json", body)],
            [("x\\release-images.json", body)],
        ]:
            self.rewrite(entries)
            with self.subTest(entries=entries[:1]), self.assertRaises(ValueError):
                verify(self.value)

    def test_compressed_oversize_manifest_rejected(self):
        self.rewrite(
            [("release-images.json", b"x" * (evidence.MAX_MANIFEST_BYTES + 1))]
        )
        with self.assertRaises(ValueError):
            verify(self.value)

    def test_archive_file_size_limit_and_symlink_are_rejected(self):
        self.value["archive"].write_bytes(b"x" * (evidence.MAX_ARCHIVE_BYTES + 1))
        with self.assertRaises(ValueError):
            verify(self.value)
        original = self.value["archive"]
        link = self.root / "link.zip"
        link.symlink_to(original)
        self.value["archive"] = link
        with self.assertRaises(ValueError):
            verify(self.value)

    def test_symlink_zip_entry_rejected(self):
        info = zipfile.ZipInfo("release-images.json")
        info.create_system = 3
        info.external_attr = 0o120777 << 16
        self.rewrite([(info, "target")])
        with self.assertRaises(ValueError):
            verify(self.value)

    def test_non_zip_and_invalid_utf8_or_duplicate_manifest_fields_rejected(self):
        self.value["archive"].write_bytes(b"notzip")
        self.value["artifact"]["digest"] = (
            "sha256:" + hashlib.sha256(b"notzip").hexdigest()
        )
        with self.assertRaises((ValueError, zipfile.BadZipFile)):
            verify(self.value)
        for body in [b"\xff", b'{"schema":1,"schema":1}', b"invalid"]:
            self.rewrite([("release-images.json", body)])
            with self.subTest(body=body), self.assertRaises((ValueError, UnicodeError)):
                verify(self.value)

    def test_manifest_schema_boolean_wrong_repo_revision_or_tag_rejected(self):
        for change in [
            dict(schema=True),
            dict(repository="other/repo"),
            dict(revision="d" * 40),
            dict(images=dict(backend="backend:latest", frontend="frontend:latest")),
        ]:
            data = image_manifest(REPO, SHA, "sha256:" + "b" * 64, "sha256:" + "c" * 64)
            data.update(change)
            self.rewrite([("release-images.json", json.dumps(data))])
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify(self.value)


if __name__ == "__main__":
    unittest.main()
