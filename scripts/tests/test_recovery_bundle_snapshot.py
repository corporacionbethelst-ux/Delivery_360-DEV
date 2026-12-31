"""Filesystem and archive boundaries of the bytes consumed by real restores."""
import copy
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from scripts import recovery, recovery_bundle as tool
from scripts.tests.test_recovery import tar_bytes


def make_bundle(parent):
    path = Path(parent) / "backups" / ("a" * 12)
    path.mkdir(parents=True)
    files = {"database.dump": b"PGDMP synthetic private data", "uploads.tar.gz": tar_bytes()}
    for name, raw in files.items():
        (path / name).write_bytes(raw)
    manifest = dict(
        version=1, backup_id=path.name, source_instance="1" * 16,
        migration_head="local_head", consistency="offline_local_lab_checked_before_and_after",
        tables={"users": {"rows": 1, "sha256": "a" * 64}},
        files={n: {"sha256": hashlib.sha256(v).hexdigest(), "bytes": len(v)} for n, v in files.items()},
        uploads=tool.archive_manifest(files["uploads.tar.gz"]),
    )
    save(path, manifest)
    return path, manifest


def save(path, data):
    (path / "manifest.json").write_text(json.dumps(data))


class RecoveryBundleSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path, self.manifest = make_bundle(self.temp.name)

    def rejected(self):
        with self.assertRaises(ValueError) as error:
            tool.read_bundle(self.path)
        self.assertEqual(str(error.exception), tool.ERROR)

    def test_snapshot_keeps_exact_bytes_after_original_files_change(self):
        result = tool.read_bundle(self.path)
        original = result.database, result.uploads, copy.deepcopy(result.manifest)
        (self.path / "database.dump").write_bytes(b"changed")
        (self.path / "uploads.tar.gz").write_bytes(b"changed")
        self.assertEqual((result.database, result.uploads, result.manifest), original)

    def test_legacy_version_one_without_byte_counts_is_compatible(self):
        for entry in self.manifest["files"].values():
            entry.pop("bytes")
        save(self.path, self.manifest)
        self.assertEqual(tool.load_bundle(self.path), self.manifest)

    def test_duplicate_json_key_is_rejected(self):
        raw = (self.path / "manifest.json").read_text()
        (self.path / "manifest.json").write_text('{"version":1,' + raw[1:])
        self.rejected()

    def test_boolean_version_is_not_schema_one(self):
        self.manifest["version"] = True
        save(self.path, self.manifest)
        self.rejected()

    def test_missing_or_extra_payload_metadata_is_rejected(self):
        for change in ("missing", "extra"):
            data = copy.deepcopy(self.manifest)
            if change == "missing":
                data["files"].pop("database.dump")
            else:
                data["files"]["other.dump"] = data["files"]["database.dump"]
            save(self.path, data)
            self.rejected()

    def test_declared_size_and_boolean_size_are_checked(self):
        for size in (True, len(b"PGDMP synthetic private data") + 1):
            data = copy.deepcopy(self.manifest)
            data["files"]["database.dump"]["bytes"] = size
            save(self.path, data)
            self.rejected()

    def test_hash_consistent_non_postgresql_payload_is_rejected(self):
        raw = b"not a PostgreSQL custom archive"
        (self.path / "database.dump").write_bytes(raw)
        self.manifest["files"]["database.dump"] = dict(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
        save(self.path, self.manifest)
        self.rejected()

    def test_hard_link_payload_is_rejected(self):
        os.link(self.path / "database.dump", Path(self.temp.name) / "linked.dump")
        self.rejected()

    def test_fifo_is_rejected_without_waiting_for_a_writer(self):
        (self.path / "database.dump").unlink()
        os.mkfifo(self.path / "database.dump")
        self.rejected()

    def test_payload_symlink_is_rejected(self):
        target = Path(self.temp.name) / "other.dump"
        (self.path / "database.dump").rename(target)
        (self.path / "database.dump").symlink_to(target)
        self.rejected()

    def test_backup_directory_symlink_is_rejected(self):
        actual = self.path.with_name("actual")
        self.path.rename(actual)
        self.path.symlink_to(actual, target_is_directory=True)
        self.rejected()

    def test_ancestor_directory_symlink_is_rejected(self):
        alias = Path(self.temp.name) / "alias"
        alias.symlink_to(self.path.parent, target_is_directory=True)
        with self.assertRaises(ValueError):
            tool.read_bundle(alias / self.path.name)

    def test_sparse_oversized_file_is_rejected_before_reading(self):
        with (self.path / "database.dump").open("wb") as stream:
            stream.truncate(tool.LIMIT + 1)
        self.rejected()

    def test_file_changed_between_snapshot_reads_is_rejected(self):
        real = tool.bounded_file
        def changed(directory, name, limit):
            result = real(directory, name, limit)
            if name == "database.dump":
                (self.path / name).write_bytes(result[0] + b"changed")
            return result
        with patch.object(tool, "bounded_file", side_effect=changed):
            self.rejected()

    def test_directory_changed_during_snapshot_is_rejected(self):
        real = tool.bounded_file
        def changed(directory, name, limit):
            result = real(directory, name, limit)
            if name == "database.dump":
                (self.path / "unexpected").write_bytes(b"new")
            return result
        with patch.object(tool, "bounded_file", side_effect=changed):
            self.rejected()

    def test_expanded_archive_bound_applies_before_tar_parsing(self):
        raw = gzip.compress(b"\0" * 10000)
        with patch.object(tool, "LIMIT", 1000), self.assertRaises(ValueError):
            tool.archive_manifest(raw)

    def test_file_ancestor_cannot_be_extracted_as_directory(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as archive:
            for name in ("folder", "folder/item"):
                member = tarfile.TarInfo(name)
                member.uid = member.gid = 10001
                archive.addfile(member)
        with self.assertRaises(ValueError):
            tool.archive_manifest(stream.getvalue())

    def test_boolean_document_size_is_not_an_integer(self):
        self.manifest["uploads"]["documents/test.pdf"]["size"] = True
        save(self.path, self.manifest)
        self.rejected()

    def test_invalid_capture_is_rejected_before_any_restore_docker_call(self):
        self.manifest["capture_window"] = {"private": "must not leak"}
        save(self.path, self.manifest)
        restore = object.__new__(recovery.Recovery)
        restore.root = Path(self.temp.name)
        restore.source = {"instance": "1" * 16}
        restore.run = MagicMock()
        with self.assertRaises(ValueError) as error:
            restore.restore(self.path.name, api_image="local")
        restore.run.assert_not_called()
        self.assertNotIn("must not leak", str(error.exception))

    def test_malformed_manifest_types_do_not_expose_payload(self):
        for value in ([], None, {"version": "private"}):
            save(self.path, value)
            self.rejected()

    def test_unknown_nonfinite_number_is_rejected(self):
        raw = (self.path / "manifest.json").read_text()
        (self.path / "manifest.json").write_text('{"untrusted":NaN,' + raw[1:])
        self.rejected()

    def test_independent_manifest_mismatch_precedes_any_docker_call(self):
        restore = object.__new__(recovery.Recovery)
        restore.root = Path(self.temp.name)
        restore.source = {"instance": "1" * 16}
        restore.run = MagicMock()
        with self.assertRaises(ValueError):
            restore.restore(self.path.name, api_image="local",
                            expected_manifest_sha256="sha256:" + "0" * 64)
        restore.run.assert_not_called()

    def test_invalid_independent_digest_precedes_any_docker_call(self):
        restore = object.__new__(recovery.Recovery)
        restore.root = Path(self.temp.name)
        restore.source = {"instance": "1" * 16}
        restore.run = MagicMock()
        for value in (True, "private", "0" * 64):
            with self.assertRaises(ValueError):
                restore.restore(self.path.name, api_image="local", expected_manifest_sha256=value)
        restore.run.assert_not_called()

    def test_missing_restore_catalog_is_rejected_before_any_docker_call(self):
        for key in ("tables", "migration_head", "consistency"):
            data = copy.deepcopy(self.manifest)
            data.pop(key)
            save(self.path, data)
            restore = object.__new__(recovery.Recovery)
            restore.root = Path(self.temp.name)
            restore.source = {"instance": "1" * 16}
            restore.run = MagicMock()
            with self.assertRaises(ValueError):
                restore.restore(self.path.name, api_image="local")
            restore.run.assert_not_called()

    def test_unrecognized_consistency_contract_is_rejected(self):
        self.manifest["consistency"] = "online_copy_not_verified"
        save(self.path, self.manifest)
        self.rejected()
