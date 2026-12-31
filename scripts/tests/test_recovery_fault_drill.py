"""Fault rehearsals mutate only newly created disposable copies."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import recovery_fault_drill as tool
from scripts.tests.test_recovery_bundle_snapshot import make_bundle


class RecoveryFaultDrillTests(unittest.TestCase):
    def test_all_faults_rejected_original_unchanged_and_no_subprocess(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _ = make_bundle(directory)
            before = {p.name: p.read_bytes() for p in path.iterdir()}
            with patch("subprocess.run", side_effect=AssertionError("No Docker allowed")):
                report = tool.exercise(path, temporary_parent=directory)
            self.assertEqual(set(report["cases"]), set(tool.CASES))
            self.assertEqual(set(report["cases"].values()), {"rejected"})
            self.assertEqual({p.name: p.read_bytes() for p in path.iterdir()}, before)
            self.assertIs(report["source_bytes_unchanged"], True)
            self.assertIs(report["production_recovery_verified"], False)
            self.assertEqual(list(Path(directory).glob("delivery360-backup-fault-*")), [])
            self.assertNotIn("synthetic private data", json.dumps(report))

    def test_missing_rejection_is_a_failure_with_original_still_preserved(self):
        from scripts.recovery_bundle import read_bundle
        with tempfile.TemporaryDirectory() as directory:
            path, _ = make_bundle(directory)
            before = (path / "database.dump").read_bytes()
            bundle = read_bundle(path)
            with patch.object(tool, "read_bundle", return_value=bundle), self.assertRaises(ValueError):
                tool.exercise(path, temporary_parent=directory)
            self.assertEqual((path / "database.dump").read_bytes(), before)

    def test_invalid_source_is_rejected_without_creating_copies(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _ = make_bundle(directory)
            (path / "database.dump").write_bytes(b"bad")
            with self.assertRaises(ValueError):
                tool.exercise(path, temporary_parent=directory)
            self.assertEqual(list(Path(directory).glob("delivery360-backup-fault-*")), [])
