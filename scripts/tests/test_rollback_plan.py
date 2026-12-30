"""Rollback planning preserves current configuration and never performs deployment IO."""

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import release, rollback_plan as rollback

REPO = "corporacionbethelst-ux/Delivery_360-DEV"
CURRENT = release.image_manifest(
    REPO, "a" * 40, "sha256:" + "b" * 64, "sha256:" + "c" * 64
)
PREVIOUS = release.image_manifest(
    REPO, "d" * 40, "sha256:" + "e" * 64, "sha256:" + "f" * 64
)


def plan(environment="staging", host="staging.example.invalid"):
    return release.render(CURRENT, REPO, CURRENT["revision"], environment, host)


def prepare(
    current=None,
    previous=None,
    active=None,
    environment="staging",
    host="staging.example.invalid",
):
    return rollback.prepare(
        CURRENT if current is None else current,
        PREVIOUS if previous is None else previous,
        plan(environment, host) if active is None else active,
        repository=REPO,
        environment=environment,
        host=host,
    )


def workload(data, name):
    return next(
        row
        for row in data["items"]
        if row["kind"] == "Deployment" and row["metadata"]["name"] == name
    )


def restore_revision_metadata(data, revision):
    for item in data["items"]:
        item["metadata"]["annotations"]["delivery360.com/revision"] = revision
        if item["kind"] == "Deployment":
            item["spec"]["template"]["metadata"]["annotations"]["delivery360.com/revision"] = revision
    return data


class RollbackPlanTests(unittest.TestCase):
    def test_staging_changes_only_workload_images(self):
        before = plan()
        result = prepare(active=before)
        restored = deepcopy(result["plan"])
        for name in ["backend", "frontend"]:
            workload(restored, name)["spec"]["template"]["spec"]["containers"][0][
                "image"
            ] = CURRENT["images"][name]
        restore_revision_metadata(restored, CURRENT["revision"])
        self.assertEqual(restored, before)
        self.assertEqual(len(result["image_changes"]), 2)
        self.assertEqual(result["namespace"], "delivery360-staging")

    def test_production_preserves_replicas_secrets_tls_storage_and_probes(self):
        before = plan("production", "app.delivery360.com")
        result = prepare(
            active=before, environment="production", host="app.delivery360.com"
        )
        self.assertEqual(result["namespace"], "delivery360")
        for name in ["backend", "frontend"]:
            old = deepcopy(workload(before, name))
            new = deepcopy(workload(result["plan"], name))
            new["spec"]["template"]["spec"]["containers"][0]["image"] = old["spec"][
                "template"
            ]["spec"]["containers"][0]["image"]
            new["metadata"]["annotations"]["delivery360.com/revision"] = CURRENT["revision"]
            new["spec"]["template"]["metadata"]["annotations"]["delivery360.com/revision"] = CURRENT["revision"]
            self.assertEqual(old, new)
        self.assertEqual(
            [r for r in before["items"] if r["kind"] != "Deployment"],
            [r for r in restore_revision_metadata(deepcopy(result["plan"]), CURRENT["revision"])["items"] if r["kind"] != "Deployment"],
        )

    def test_rollback_updates_exact_revision_metadata_and_rejects_hidden_annotation_edits(self):
        result=prepare()
        for item in result["plan"]["items"]:
            self.assertEqual(item["metadata"]["annotations"]["delivery360.com/revision"],PREVIOUS["revision"])
            if item["kind"]=="Deployment":
                self.assertEqual(item["spec"]["template"]["metadata"]["annotations"]["delivery360.com/revision"],PREVIOUS["revision"])
        active=plan()
        active["items"][0]["metadata"]["annotations"]["unreviewed"]="PRIVATE-MARKER"
        with self.assertRaises(ValueError): prepare(active=active)

    def test_exact_historical_plans_still_support_image_only_rollback(self):
        legacy=rollback.without_revision_metadata(plan())
        result=prepare(active=legacy)
        restored=deepcopy(result["plan"])
        for name in ("backend","frontend"):
            workload(restored,name)["spec"]["template"]["spec"]["containers"][0]["image"]=CURRENT["images"][name]
        self.assertEqual(restored,legacy)
        self.assertTrue(all("delivery360.com/revision" not in row["metadata"].get("annotations",{}) for row in result["plan"]["items"]))
        self.assertEqual(result["plan"]["items"][-1]["metadata"]["annotations"],legacy["items"][-1]["metadata"]["annotations"])
        self.assertFalse(result["application_deployed"])

    def test_mixed_annotation_formats_cannot_bypass_strict_plan_comparison(self):
        partial=plan()
        del partial["items"][0]["metadata"]["annotations"]
        with self.assertRaises(ValueError): prepare(active=partial)
        legacy=rollback.without_revision_metadata(plan())
        legacy["items"][0]["metadata"]["annotations"]={"foreign":"PRIVATE-MARKER"}
        with self.assertRaises(ValueError): prepare(active=legacy)

    def test_input_objects_are_not_mutated(self):
        inputs = [deepcopy(CURRENT), deepcopy(PREVIOUS), plan()]
        before = deepcopy(inputs)
        prepare(*inputs)
        self.assertEqual(inputs, before)

    def test_current_and_target_hashes_are_recomputed_from_canonical_bytes(self):
        report = prepare()
        self.assertEqual(
            report["current_plan_sha256"],
            hashlib.sha256(rollback.canonical(plan()).encode()).hexdigest(),
        )
        self.assertEqual(
            report["rollback_plan_sha256"],
            hashlib.sha256(rollback.canonical(report["plan"]).encode()).hexdigest(),
        )

    def test_publication_compatibility_and_deployment_are_not_claimed(self):
        report = prepare()
        for key in [
            "publication_verified",
            "database_compatibility_verified",
            "application_deployed",
            "database_reverted",
        ]:
            self.assertIs(report[key], False)
        self.assertIn("published_digests_and_ci", report["required_checks"])
        self.assertIn("database_and_document_compatibility", report["required_checks"])
        self.assertIn("staging_acceptance", report["required_checks"])

    def test_one_component_can_reuse_its_digest(self):
        previous = deepcopy(PREVIOUS)
        previous["images"]["frontend"] = CURRENT["images"]["frontend"]
        self.assertEqual(
            [v["workload"] for v in prepare(previous=previous)["image_changes"]],
            ["backend"],
        )

    def test_identical_images_are_rejected_even_with_different_revision(self):
        previous = deepcopy(PREVIOUS)
        previous["images"] = deepcopy(CURRENT["images"])
        with self.assertRaises(ValueError):
            prepare(previous=previous)

    def test_same_revision_is_rejected_even_if_digests_differ(self):
        previous = deepcopy(PREVIOUS)
        previous["revision"] = CURRENT["revision"]
        with self.assertRaises(ValueError):
            prepare(previous=previous)

    def test_mutable_tags_and_other_registries_rejected(self):
        for value in [
            "ghcr.io/example/backend:latest",
            "docker.io/example/backend@sha256:" + "a" * 64,
            CURRENT["images"]["backend"].replace("sha256:", "sha512:"),
        ]:
            previous = deepcopy(PREVIOUS)
            previous["images"]["backend"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                prepare(previous=previous)

    def test_wrong_repository_and_bad_revision_rejected(self):
        for key, value in [
            ("repository", "someone/else"),
            ("revision", "short"),
            ("revision", None),
            ("api_base", "/other"),
        ]:
            previous = deepcopy(PREVIOUS)
            previous[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                prepare(previous=previous)

    def test_metadata_schema_extra_fields_and_missing_component_rejected(self):
        for previous in [
            {**PREVIOUS, "private": "SECRET"},
            {**PREVIOUS, "schema": True},
            {**PREVIOUS, "schema": 1.0},
            {**PREVIOUS, "images": {"backend": PREVIOUS["images"]["backend"]}},
            [],
        ]:
            with self.subTest(previous=previous), self.assertRaises(ValueError):
                prepare(previous=previous)

    def test_current_metadata_also_requires_immutable_valid_images(self):
        current = deepcopy(CURRENT)
        current["images"]["backend"] = "backend:latest"
        with self.assertRaises(ValueError):
            prepare(current=current)

    def test_namespace_or_host_changes_cannot_be_smuggled(self):
        for mutate in [
            lambda p: p["items"][0]["metadata"].update(namespace="other"),
            lambda p: p["items"].append(
                {"kind": "Secret", "data": {"private": "SECRET"}}
            ),
        ]:
            active = plan()
            mutate(active)
            with self.assertRaises(ValueError):
                prepare(active=active)

    def test_image_drift_is_rejected(self):
        active = plan()
        workload(active, "backend")["spec"]["template"]["spec"]["containers"][0][
            "image"
        ] = PREVIOUS["images"]["backend"]
        with self.assertRaises(ValueError):
            prepare(active=active)

    def test_sidecar_and_init_migration_injection_rejected(self):
        for key, value in [
            ("containers", [{"name": "sidecar", "image": "unknown"}]),
            ("initContainers", [{"name": "migrate", "image": "unknown"}]),
        ]:
            active = plan()
            spec = workload(active, "backend")["spec"]["template"]["spec"]
            if key == "containers":
                spec[key] += value
            else:
                spec[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                prepare(active=active)

    def test_security_and_environment_changes_rejected(self):
        for key, value in [
            ("securityContext", {"privileged": True}),
            ("env", [{"name": "SECRET_KEY", "value": "SECRET"}]),
        ]:
            active = plan()
            workload(active, "backend")["spec"]["template"]["spec"]["containers"][0][
                key
            ] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                prepare(active=active)

    def test_boolean_and_float_replica_coercion_are_rejected(self):
        for value in [True, 1.0]:
            active = plan()
            workload(active, "backend")["spec"]["replicas"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                prepare(active=active)

    def test_missing_or_duplicated_resources_rejected(self):
        for rows in [
            plan()["items"][:-1],
            plan()["items"] + [deepcopy(plan()["items"][0])],
        ]:
            active = plan()
            active["items"] = rows
            with self.subTest(size=len(rows)), self.assertRaises(ValueError):
                prepare(active=active)

    def test_unknown_environment_and_untrusted_host_rejected(self):
        for environment, host in [
            ("dev", "x.example.invalid"),
            ("production", "evil.example.invalid"),
            ("staging", "http://example.invalid"),
            ("staging", "example.invalid/path"),
        ]:
            with self.subTest(environment=environment, host=host), self.assertRaises(
                ValueError
            ):
                rollback.prepare(
                    CURRENT,
                    PREVIOUS,
                    plan(),
                    repository=REPO,
                    environment=environment,
                    host=host,
                )

    def test_plan_roundtrip_and_key_order_do_not_change_identity(self):
        active = json.loads(json.dumps(plan(), sort_keys=True))
        self.assertEqual(prepare(active=active), prepare())

    def test_loader_rejects_duplicates_nan_bad_utf8_and_oversize(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            for body in [
                b'{"schema":1,"schema":1}',
                b'{"x":{"a":1,"a":2}}',
                b'{"x":NaN}',
                b"\xff",
                b"x" * (rollback.MAX_INPUT_BYTES + 1),
            ]:
                path.write_bytes(body)
                with self.subTest(size=len(body)), self.assertRaises(
                    (ValueError, UnicodeError)
                ):
                    rollback.load_json(path)

    def test_loader_rejects_symlinks_directories_and_missing_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.json"
            source.write_text("{}")
            link = root / "link.json"
            link.symlink_to(source)
            for path in [link, root, root / "missing"]:
                with self.subTest(path=path.name), self.assertRaises(ValueError):
                    rollback.load_json(path)

    def cli_fixture(self, root):
        files = {
            "current-images": CURRENT,
            "previous-images": PREVIOUS,
            "current-plan": plan(),
        }
        args = []
        for key, value in files.items():
            path = root / (key + ".json")
            path.write_text(json.dumps(value))
            args += ["--" + key, str(path)]
        return args + [
            "--repository",
            REPO,
            "--environment",
            "staging",
            "--host",
            "staging.example.invalid",
            "--output",
            str(root / "result.json"),
        ]

    def test_cli_writes_complete_review_without_subprocess_or_network(self):
        with tempfile.TemporaryDirectory() as folder, patch(
            "subprocess.run", side_effect=AssertionError("No cluster access")
        ), patch(
            "urllib.request.urlopen", side_effect=AssertionError("No network")
        ), redirect_stdout(
            io.StringIO()
        ) as output:
            root = Path(folder)
            args = self.cli_fixture(root)
            rollback.main(args)
            self.assertEqual(json.loads((root / "result.json").read_text()), prepare())
            self.assertNotIn("SECRET", output.getvalue())

    def test_cli_existing_output_and_inputs_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            root = Path(folder)
            args = self.cli_fixture(root)
            dest = root / "result.json"
            dest.write_text("preserve")
            with self.assertRaises(SystemExit):
                rollback.main(args)
            self.assertEqual(dest.read_text(), "preserve")
            source = root / "current-images.json"
            before = source.read_bytes()
            args[-1] = str(source)
            with self.assertRaises(SystemExit):
                rollback.main(args)
            self.assertEqual(source.read_bytes(), before)

    def test_cli_rejects_output_symlink_without_mutating_target(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            root = Path(folder)
            args = self.cli_fixture(root)
            target = root / "target"
            target.write_text("preserve")
            (root / "result.json").symlink_to(target)
            with self.assertRaises(SystemExit):
                rollback.main(args)
            self.assertEqual(target.read_text(), "preserve")

    def test_cli_invalid_input_leaves_no_partial_review_or_private_output(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(
            io.StringIO()
        ) as output:
            root = Path(folder)
            args = self.cli_fixture(root)
            (root / "current-plan.json").write_text('{"private":"SECRET"}')
            with self.assertRaises(SystemExit) as error:
                rollback.main(args)
            self.assertEqual(str(error.exception), "Rollback plan generation failed")
            self.assertFalse((root / "result.json").exists())
            self.assertEqual(output.getvalue(), "")

    def test_cli_missing_input_does_not_echo_path_or_exception(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(
            io.StringIO()
        ) as output:
            root = Path(folder)
            args = self.cli_fixture(root)
            args[1] = str(root / "SECRET")
            with self.assertRaises(SystemExit) as error:
                rollback.main(args)
            self.assertEqual(str(error.exception), "Rollback plan generation failed")
            self.assertFalse((root / "result.json").exists())
            self.assertEqual(output.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
