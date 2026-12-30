"""Immutable plans reject substituted resources, metadata and changed bytes."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import deployment_review as gate
from scripts import release

REPOSITORY = "corporacionbethelst-ux/Delivery_360-DEV"
REVISION = "a" * 40
HOST = "app.delivery360.com"


def fixture(environment="production"):
    images = release.image_manifest(REPOSITORY, REVISION, "sha256:" + "b"*64, "sha256:" + "c"*64)
    plan = release.render(images, REPOSITORY, REVISION, environment, HOST)
    raw = (json.dumps(plan, indent=2) + "\n").encode()
    return images, plan, raw


class DeploymentReviewTests(unittest.TestCase):
    def values(self, environment="production"):
        images, plan, raw = fixture(environment)
        return plan, raw, images, REPOSITORY, REVISION, environment, HOST, 123

    def test_two_environments_bind_exact_bytes_without_acceptance_or_cluster_access(self):
        for environment in ("staging", "production"):
            with self.subTest(environment=environment):
                args = self.values(environment)
                before = deepcopy(args)
                record = gate.review(*args)
                self.assertEqual(record["plan_sha256"], hashlib.sha256(args[1]).hexdigest())
                self.assertFalse(record["cluster_checked"])
                self.assertFalse(record["production_accepted"])
                self.assertEqual(gate.verify(record, *args, record["plan_sha256"]), record)
                self.assertEqual(args, before)

    def test_schema_valid_but_unreviewed_changes_are_rejected(self):
        for kind in ("image", "namespace", "host", "privilege", "secret", "extra", "removed", "bool"):
            args = list(self.values())
            plan = args[0]
            if kind == "image": plan["items"][0]["spec"]["template"]["spec"]["containers"][0]["image"] = "foreign/image:latest"
            elif kind == "namespace": plan["items"][0]["metadata"]["namespace"] = "kube-system"
            elif kind == "host": plan["items"][-1]["spec"]["rules"][0]["host"] = "other.invalid"
            elif kind == "privilege": plan["items"][0]["spec"]["template"]["spec"]["containers"][0]["securityContext"]["privileged"] = True
            elif kind == "secret": plan["items"][0]["spec"]["template"]["spec"]["containers"][0]["env"].append({"name":"PRIVATE_MARKER","value":"PRIVATE-MARKER"})
            elif kind == "extra": plan["items"].append({"kind":"Secret","data":{"key":"PRIVATE-MARKER"}})
            elif kind == "removed": plan["items"].pop()
            else: plan["items"][0]["spec"]["replicas"] = True
            args[1] = json.dumps(plan).encode()
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                gate.review(*args)

    def test_parsed_object_cannot_disagree_with_hashed_bytes(self):
        args = list(self.values())
        args[1] = b'{"PRIVATE-MARKER":true}'
        with self.assertRaises(ValueError): gate.review(*args)

    def test_modified_serialization_requires_the_original_external_digest(self):
        args = self.values()
        record = gate.review(*args)
        changed = list(args)
        changed[1] = json.dumps(args[0], separators=(",", ":")).encode()
        replacement = gate.review(*changed)
        with self.assertRaises(ValueError):
            gate.verify(replacement, *changed, record["plan_sha256"])
        self.assertNotEqual(record["plan_sha256"], replacement["plan_sha256"])

    def test_review_rejects_stale_identity_extra_fields_and_false_acceptance(self):
        args = self.values()
        record = gate.review(*args)
        changes = (
            {"revision":"d"*40}, {"publication_run_id":124},
            {"environment":"staging"}, {"production_accepted":True},
            {"cluster_checked":True}, {"schema":True}, {"extra":"PRIVATE-MARKER"},
            {"images":{}}, {"plan_sha256":"0"*64},
        )
        for change in changes:
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                gate.verify({**record, **change}, *args, record["plan_sha256"])

    def test_invalid_publication_ids_and_image_schema_are_rejected(self):
        for value in (0, -1, True, "123", None):
            args = list(self.values()); args[-1] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                gate.review(*args)
        args = list(self.values()); args[2]["schema"] = True
        with self.assertRaises(ValueError): gate.review(*args)

    def test_revision_annotations_reach_each_resource_and_pod_template(self):
        _, plan, _ = fixture()
        for item in plan["items"]:
            self.assertEqual(item["metadata"]["annotations"]["delivery360.com/revision"], REVISION)
            if item["kind"] == "Deployment":
                self.assertEqual(item["spec"]["template"]["metadata"]["annotations"]["delivery360.com/revision"], REVISION)

    def test_bounded_strict_json_rejects_duplicates_constants_and_invalid_text(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "input.json")
            for raw in (b'{"a":1,"a":2}', b'{"a":NaN}', b"\xff", b"", b" "*(gate.MAX_BYTES+1)):
                path.write_bytes(raw)
                with self.subTest(size=len(raw)), self.assertRaises((ValueError, UnicodeError)):
                    gate.read_document(path)

    def test_review_output_is_private_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "review.json")
            gate.write_new(path, gate.review(*self.values()))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            original = path.read_bytes()
            with self.assertRaises(FileExistsError): gate.write_new(path, {})
            self.assertEqual(path.read_bytes(), original)

    def test_cli_roundtrip_and_changed_plan_fail_from_another_directory_without_private_echo(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); args = self.values()
            (root/"plan.json").write_bytes(args[1])
            (root/"images.json").write_text(json.dumps(args[2]))
            command = [sys.executable, "-I", "-B", str(release.ROOT/"scripts/deployment_review.py")]
            options = ["--repository", REPOSITORY, "--revision", REVISION, "--environment", "production", "--host", HOST, "--publication-run", "123", "--plan", str(root/"plan.json"), "--images", str(root/"images.json"), "--review", str(root/"review.json")]
            prepared = subprocess.run(command+["prepare"]+options, cwd=root, capture_output=True, text=True, timeout=20)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            digest = prepared.stdout.strip()
            verified = subprocess.run(command+["verify"]+options+["--expected-plan-sha256",digest], cwd=root, capture_output=True, text=True, timeout=20)
            self.assertEqual(verified.returncode, 0, verified.stderr)
            (root/"plan.json").write_text('{"PRIVATE-MARKER":true}')
            failed = subprocess.run(command+["verify"]+options+["--expected-plan-sha256",digest], cwd=root, capture_output=True, text=True, timeout=20)
            self.assertEqual(failed.returncode, 1)
            self.assertNotIn("PRIVATE-MARKER", failed.stderr+failed.stdout)
            self.assertNotIn("Traceback", failed.stderr)


if __name__ == "__main__": unittest.main()
