"""Reject stale locks, mutable requirements and drift in actual image inventories."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from backend import runtime_lock as lock
from scripts.verify_image_inventory import verify as verify_image


class RuntimeLockTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        shutil.copytree(lock.ROOT / "locks", self.root / "locks")
        for name in ("requirements.txt", "requirements-notifications.txt"):
            shutil.copyfile(lock.ROOT / name, self.root / name)

    def manifest(self):
        return json.loads((self.root / "locks/manifest.json").read_text())

    def save(self, data):
        (self.root / "locks/manifest.json").write_text(json.dumps(data))

    def installed(self, profile="base"):
        return dict(self.manifest()["profiles"][profile]["packages"])

    def image(self, profile="base"):
        return lock.inventory(
            profile,
            root=self.root,
            installed=self.installed(profile),
            target="linux-x86_64",
            python="3.11",
        )

    def test_reviewed_profiles_are_complete_and_share_base_versions(self):
        data = lock.verify(self.root)
        self.assertEqual(len(data["profiles"]["base"]["packages"]), 73)
        self.assertEqual(len(data["profiles"]["providers"]["packages"]), 105)

    def test_windows_line_endings_preserve_the_same_logical_lock(self):
        for path in self.root.rglob("*.txt"):
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(lock.verify(self.root), self.manifest())

    def test_mutable_or_unhashed_requirements_are_rejected(self):
        for text in (
            "",
            "example>=1",
            "example==1",
            "--index-url https://example.invalid",
            "example==1 --hash=md5:abcd",
            "example @ https://example.invalid/a.whl",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                lock.lock_packages(text)

    def test_duplicate_packages_cannot_hide_a_second_version(self):
        digest = " --hash=sha256:" + "a" * 64
        with self.assertRaises(ValueError):
            lock.lock_packages(
                "Example.Name==1" + digest + "\nexample-name==2" + digest
            )

    def test_changed_input_requires_regeneration(self):
        with (self.root / "requirements.txt").open("a") as output:
            output.write("\nnew-package==1\n")
        with self.assertRaises(ValueError):
            lock.verify(self.root)

    def test_changed_lock_bytes_fail_digest_validation(self):
        with (self.root / "locks/base.txt").open("a") as output:
            output.write("\n# changed\n")
        with self.assertRaises(ValueError):
            lock.verify(self.root)

    def test_manifest_inventory_cannot_disagree_with_hashed_requirements(self):
        data = self.manifest()
        data["profiles"]["base"]["packages"]["fastapi"] = "0.0.0"
        self.save(data)
        with self.assertRaises(ValueError):
            lock.verify(self.root)

    def test_constraints_must_match_even_when_their_hash_is_updated(self):
        path = self.root / "locks/base.constraints.txt"
        path.write_text(path.read_text().replace("fastapi==0.162.2", "fastapi==0.0.0"))
        data = self.manifest()
        data["profiles"]["base"]["constraints_sha256"] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        self.save(data)
        with self.assertRaises(ValueError):
            lock.verify(self.root)

    def test_provider_profile_cannot_replace_a_base_dependency(self):
        data = self.manifest()
        record = data["profiles"]["providers"]
        for field, digest in (
            ("lock", "sha256"),
            ("constraints", "constraints_sha256"),
        ):
            path = self.root / record[field]
            path.write_text(
                path.read_text().replace("fastapi==0.162.2", "fastapi==0.162.3")
            )
            record[digest] = hashlib.sha256(path.read_bytes()).hexdigest()
        record["packages"]["fastapi"] = "0.162.3"
        self.save(data)
        with self.assertRaises(ValueError):
            lock.verify(self.root)

    def test_profile_paths_cannot_escape_the_reviewed_directory(self):
        data = self.manifest()
        data["profiles"]["base"]["lock"] = "../private.txt"
        self.save(data)
        with self.assertRaises(ValueError):
            lock.verify(self.root)

    def test_actual_inventory_matches_and_separates_bootstrap_tools(self):
        installed = self.installed()
        installed["pip"] = "26.3"
        result = lock.inventory(
            "base",
            root=self.root,
            installed=installed,
            target="linux-aarch64",
            python="3.11",
        )
        self.assertEqual(result["bootstrap"], {"pip": "26.3"})
        self.assertEqual(result["packages"], self.installed())

    def test_missing_extra_or_changed_installed_packages_fail(self):
        for change in ("missing", "extra", "version"):
            installed = self.installed()
            if change == "missing":
                del installed["fastapi"]
            elif change == "extra":
                installed["pytest"] = "8.3.2"
            else:
                installed["opentelemetry-api"] = "1.46.0"
            with self.subTest(change=change), self.assertRaises(ValueError):
                lock.inventory(
                    "base",
                    root=self.root,
                    installed=installed,
                    target="linux-x86_64",
                    python="3.11",
                )

    def test_unsupported_runtime_does_not_receive_a_verified_inventory(self):
        for target, python in (("win32-AMD64", "3.11"), ("linux-x86_64", "3.12")):
            with self.subTest(target=target), self.assertRaises(ValueError):
                lock.inventory(
                    "base",
                    root=self.root,
                    installed=self.installed(),
                    target=target,
                    python=python,
                )

    def test_captured_image_inventory_matches_the_audited_profile(self):
        result = verify_image(self.image(), "base", self.root)
        self.assertTrue(result["lock_verified"])
        self.assertEqual(result["packages"], 73)

    def test_requested_image_architecture_is_enforced(self):
        with self.assertRaises(ValueError):
            verify_image(
                self.image(), "base", self.root, expected_platform="linux-aarch64"
            )

    def test_image_drift_and_wrong_profile_are_rejected(self):
        for change in ("profile", "packages", "digest", "bootstrap", "extra_field"):
            data = deepcopy(self.image())
            if change == "profile":
                data["profile"] = "providers"
            elif change == "packages":
                data["packages"]["fastapi"] = "0.0.0"
            elif change == "digest":
                data["lock_sha256"] = "0" * 64
            elif change == "bootstrap":
                data["bootstrap"]["unreviewed"] = "1"
            else:
                data["payload"] = "never-print-this"
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_image(data, "base", self.root)


if __name__ == "__main__":
    unittest.main()
