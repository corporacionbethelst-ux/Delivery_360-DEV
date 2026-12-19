"""A stored checksum packet proves consistency, never external authenticity."""

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import captured_release_review as checked
from scripts.capture_release_evidence import capture
from scripts.release import render
from scripts.tests.test_capture_release_evidence import Reader
from scripts.tests.test_release_evidence import REPO
from scripts.tests.test_rollback_release_review import fixture, images


class CapturedReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo, self.current, self.target = fixture(self.root)
        self.paths = {}
        for label, package in [("current", self.current), ("target", self.target)]:
            directory = self.root / label
            capture(
                repository=REPO,
                revision=images(package)["revision"],
                run_id=package["run"]["id"],
                environment="production",
                output=directory,
                reader=Reader(package),
            )
            self.paths[label] = directory
        self.revision = images(self.current)["revision"]
        self.previous = images(self.target)["revision"]
        self.output = self.root / "output.json"

    def check(self, **changes):
        kwargs = dict(repository=REPO, revision=self.revision, environment="production")
        kwargs.update(changes)
        return checked.check_packet(self.paths["current"], **kwargs)

    def prepare(self, **changes):
        data = images(self.current)
        kwargs = dict(
            repository=REPO,
            current_revision=self.revision,
            target_revision=self.previous,
            environment="staging",
            host="staging.example.invalid",
            git_directory=self.repo,
        )
        kwargs.update(changes)
        return checked.prepare_review(
            self.paths["current"],
            self.paths["target"],
            render(data, REPO, self.revision, "staging", "staging.example.invalid"),
            **kwargs
        )

    def manifest(self):
        return json.loads((self.paths["current"] / "capture.json").read_text())

    def save_manifest(self, value):
        (self.paths["current"] / "capture.json").write_text(json.dumps(value))

    def update_file(self, name, value):
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        (self.paths["current"] / name).write_bytes(raw)
        manifest = self.manifest()
        manifest["files"][name] = hashlib.sha256(raw).hexdigest()
        self.save_manifest(manifest)

    def arguments(self):
        return [
            "check",
            "--packet",
            str(self.paths["current"]),
            "--repository",
            REPO,
            "--revision",
            self.revision,
            "--environment",
            "production",
            "--output",
            str(self.output),
        ]

    def test_valid_packet_has_allowlisted_hashes_and_no_authenticity_claim(self):
        result = self.check()
        self.assertTrue(result["packet_files_consistent"])
        self.assertTrue(result["publication_evidence_consistent"])
        self.assertEqual(set(result["files_sha256"]), checked.FILES)
        self.assertEqual(
            result["capture_manifest_sha256"],
            hashlib.sha256(
                (self.paths["current"] / "capture.json").read_bytes()
            ).hexdigest(),
        )
        for name in [
            "saved_files_authenticity_certified",
            "live_registry_verified",
            "cache_exports_verified",
            "application_deployed",
            "database_reverted",
        ]:
            self.assertIs(result[name], False)

    def test_packet_review_preserves_old_checks_and_real_git_history(self):
        result = self.prepare()
        self.assertTrue(result["local_history"]["target_is_ancestor"])
        self.assertEqual(set(result["captured_packets"]), {"current", "target"})
        self.assertFalse(result["publication_verified"])
        self.assertFalse(result["database_compatibility_verified"])
        self.assertFalse(result["application_deployed"])

    def test_all_four_files_are_bound_to_original_checksums(self):
        for name in sorted(checked.FILES):
            path = self.paths["current"] / name
            original = path.read_bytes()
            path.write_bytes(original + b"altered")
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.check()
            path.write_bytes(original)

    def test_missing_file_or_completion_manifest_is_rejected(self):
        for name in sorted(checked.FILES | {"capture.json"}):
            path = self.paths["current"] / name
            original = path.read_bytes()
            path.unlink()
            with self.assertRaises(ValueError):
                self.check()
            path.write_bytes(original)

    def test_extra_file_and_directory_are_rejected(self):
        extra = self.paths["current"] / "unexpected"
        extra.write_text("private")
        with self.assertRaises(ValueError):
            self.check()
        extra.unlink()
        extra.mkdir()
        with self.assertRaises(ValueError):
            self.check()

    def test_symlink_packet_directory_is_rejected(self):
        link = self.root / "link"
        link.symlink_to(self.paths["current"], target_is_directory=True)
        with self.assertRaises(ValueError):
            checked.check_packet(
                link, repository=REPO, revision=self.revision, environment="production"
            )

    def test_symlink_packet_files_are_rejected(self):
        for name in sorted(checked.FILES | {"capture.json"}):
            path = self.paths["current"] / name
            raw = path.read_bytes()
            original = self.root / (name + ".original")
            original.write_bytes(raw)
            path.unlink()
            path.symlink_to(original)
            with self.assertRaises(ValueError):
                self.check()
            path.unlink()
            path.write_bytes(raw)

    def test_packet_directory_must_exist(self):
        for path in [self.root / "missing", self.root / "100.zip"]:
            with self.assertRaises(ValueError):
                checked.check_packet(
                    path,
                    repository=REPO,
                    revision=self.revision,
                    environment="production",
                )

    def test_every_file_has_a_real_read_limit(self):
        path = self.paths["current"] / "run.json"
        path.write_bytes(b"x" * (checked.MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            self.check()

    def test_capture_json_is_bounded_and_strict(self):
        path = self.paths["current"] / "capture.json"
        for raw in [
            b"x" * (checked.MAX_BYTES + 1),
            b"\xff",
            b"[]",
            b'{"schema":1,"schema":1}',
            b'{"private":NaN}',
        ]:
            path.write_bytes(raw)
            with self.assertRaises(Exception):
                self.check()

    def test_manifest_file_whitelist_rejects_traversal_and_missing_hashes(self):
        original = self.manifest()
        for change in [{"../private": "a" * 64}, {"run.json": "a" * 64}, []]:
            value = deepcopy(original)
            value["files"] = change
            self.save_manifest(value)
            with self.assertRaises(ValueError):
                self.check()

    def test_changed_summary_identity_is_rejected(self):
        original = self.manifest()
        for key, value in [
            ("revision", "a" * 40),
            ("workflow_run", 3),
            ("run_attempt", 2),
            ("artifact_id", 2),
            ("artifact_digest", "sha256:" + "0" * 64),
            ("repository", "other/repo"),
            ("historical_jobs", 1),
        ]:
            altered = {**original, key: value}
            self.save_manifest(altered)
            with self.assertRaises(ValueError):
                self.check()

    def test_boolean_and_float_summary_numbers_are_rejected(self):
        original = self.manifest()
        for key, value in [
            ("schema", True),
            ("schema", 1.0),
            ("run_attempt", True),
            ("latest_jobs", 17.0),
            ("historical_jobs", False),
        ]:
            self.save_manifest({**original, key: value})
            with self.assertRaises(ValueError):
                self.check()

    def test_summary_extra_fields_are_rejected_instead_of_reflected(self):
        value = self.manifest()
        value["private_note"] = "private-token"
        self.save_manifest(value)
        with self.assertRaises(ValueError):
            self.check()

    def test_unknown_transport_or_inconsistent_network_claims_are_rejected(self):
        original = self.manifest()
        for changes in [
            dict(transport="other"),
            dict(transport=[]),
            dict(archive_source="other"),
            dict(network_capture=True),
            dict(network_metadata_capture=True),
            dict(network_archive_capture=True),
        ]:
            self.save_manifest({**original, **changes})
            with self.assertRaises(Exception):
                self.check()

    def test_coherent_declared_transport_does_not_certify_edited_files(self):
        value = self.manifest()
        value.update(
            transport="gh-api",
            archive_source="supplied-file",
            network_metadata_capture=True,
            network_archive_capture=False,
            network_capture=False,
        )
        self.save_manifest(value)
        result = self.check()
        self.assertEqual(result["transport"], "gh-api")
        self.assertFalse(result["saved_files_authenticity_certified"])
        self.assertFalse(result["live_registry_verified"])

    def test_certificate_registry_cache_or_deployment_claims_are_rejected(self):
        original = self.manifest()
        for key in [
            "saved_files_authenticity_certified",
            "live_registry_verified",
            "cache_exports_verified",
            "application_deployed",
            "database_reverted",
        ]:
            self.save_manifest({**original, key: True})
            with self.assertRaises(ValueError):
                self.check()

    def test_repaired_file_hash_cannot_hide_failed_jobs(self):
        jobs = json.loads((self.paths["current"] / "jobs.json").read_text())
        jobs["jobs"][0]["conclusion"] = "failure"
        self.update_file("jobs.json", jobs)
        with self.assertRaises(ValueError):
            self.check()

    def test_repaired_file_hash_cannot_hide_wrong_run_or_commit(self):
        run = json.loads((self.paths["current"] / "run.json").read_text())
        run["head_sha"] = "a" * 40
        self.update_file("run.json", run)
        with self.assertRaises(ValueError):
            self.check()

    def test_repaired_zip_checksum_cannot_hide_invalid_manifest(self):
        self.update_file("archive.zip", b"invalid ZIP")
        with self.assertRaises(ValueError):
            self.check()

    def test_private_run_fields_are_not_copied_into_output(self):
        run = json.loads((self.paths["current"] / "run.json").read_text())
        run["private_note"] = "private-token"
        self.update_file("run.json", run)
        self.assertNotIn("private-token", json.dumps(self.check()))

    def test_inputs_are_unchanged_after_check_and_review(self):
        before = {
            str(f): f.read_bytes() for d in self.paths.values() for f in d.iterdir()
        }
        self.check()
        self.prepare()
        self.assertEqual(before, {name: Path(name).read_bytes() for name in before})

    def test_check_uses_the_bytes_hashed_even_if_input_changes_later(self):
        original = checked.verify

        def verify(**kwargs):
            (self.paths["current"] / "archive.zip").write_bytes(b"changed after read")
            return original(**kwargs)

        with patch.object(checked, "verify", side_effect=verify):
            result = self.check()
        self.assertTrue(result["packet_files_consistent"])

    def test_review_does_not_reopen_packet_after_verification(self):
        original = checked.review

        def reviewed(*args, **kwargs):
            for directory in self.paths.values():
                (directory / "archive.zip").write_bytes(b"changed after read")
            return original(*args, **kwargs)

        with patch.object(checked, "review", side_effect=reviewed):
            result = self.prepare()
        self.assertTrue(result["local_history"]["target_is_ancestor"])

    def test_invalid_target_stops_before_any_git_history_operation(self):
        (self.paths["target"] / "jobs.json").write_bytes(b"invalid")
        with patch.object(checked, "review") as old:
            with self.assertRaises(ValueError):
                self.prepare()
        old.assert_not_called()

    def test_wrong_identity_and_environment_are_rejected(self):
        for changes in [
            dict(repository="other/repo"),
            dict(revision="a" * 40),
            dict(environment="unknown"),
        ]:
            with self.assertRaises(Exception):
                self.check(**changes)

    def test_reversed_history_is_still_rejected(self):
        with self.assertRaises(Exception):
            checked.prepare_review(
                self.paths["target"],
                self.paths["current"],
                render(
                    images(self.target),
                    REPO,
                    self.previous,
                    "staging",
                    "staging.example.invalid",
                ),
                repository=REPO,
                current_revision=self.previous,
                target_revision=self.revision,
                environment="staging",
                host="staging.example.invalid",
                git_directory=self.repo,
            )

    def test_cli_check_has_new_output_and_no_private_details(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            checked.main(self.arguments())
        self.assertTrue(json.loads(self.output.read_text())["packet_files_consistent"])
        self.assertNotIn(str(self.root), stdout.getvalue())

    def test_cli_review_retains_old_configuration_and_false_flags(self):
        plan = self.root / "active.json"
        plan.write_text(
            json.dumps(
                render(
                    images(self.current),
                    REPO,
                    self.revision,
                    "staging",
                    "staging.example.invalid",
                )
            )
        )
        args = [
            "review",
            "--repository",
            REPO,
            "--environment",
            "staging",
            "--current-packet",
            str(self.paths["current"]),
            "--target-packet",
            str(self.paths["target"]),
            "--current-revision",
            self.revision,
            "--target-revision",
            self.previous,
            "--git-directory",
            str(self.repo),
            "--host",
            "staging.example.invalid",
            "--current-plan",
            str(plan),
            "--output",
            str(self.output),
        ]
        with redirect_stdout(io.StringIO()):
            checked.main(args)
        result = json.loads(self.output.read_text())
        self.assertFalse(result["publication_verified"])
        self.assertTrue(
            result["captured_packets"]["current"]["packet_files_consistent"]
        )
        inside = self.paths["target"] / "review.json"
        with self.assertRaises(SystemExit):
            checked.main(args[:-1] + [str(inside)])
        self.assertFalse(inside.exists())
        self.output.unlink()
        plan.write_text('{"schema":1,"schema":1}')
        with self.assertRaises(SystemExit):
            checked.main(args)
        self.assertFalse(self.output.exists())

    def test_cli_never_overwrites_existing_output(self):
        self.output.write_text("original")
        with self.assertRaises(SystemExit):
            checked.main(self.arguments())
        self.assertEqual(self.output.read_text(), "original")
        inside = self.paths["current"] / "check.json"
        with self.assertRaises(SystemExit):
            checked.main(self.arguments()[:-1] + [str(inside)])
        self.assertFalse(inside.exists())

    def test_cli_invalid_packet_has_fixed_private_error_and_no_output(self):
        (self.paths["current"] / "capture.json").write_text("private-token")
        with self.assertRaises(SystemExit) as error, redirect_stdout(io.StringIO()):
            checked.main(self.arguments())
        self.assertEqual(str(error.exception), "Captured release verification failed")
        self.assertFalse(self.output.exists())

    def test_cli_dangling_symlink_output_is_rejected(self):
        self.output.symlink_to(self.root / "missing")
        with self.assertRaises(SystemExit):
            checked.main(self.arguments())
        self.assertTrue(self.output.is_symlink())


if __name__ == "__main__":
    unittest.main()
