"""Immutable image selection, plan generation and fail-closed deployment checks."""

from copy import deepcopy
import json
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from scripts import release
from scripts.tests.tls_fixtures import tls_secret, write_test_ca
from scripts.tests.runtime_fixtures import runtime_secret
import yaml

REPOSITORY = "corporacionbethelst-ux/Delivery_360-DEV"
SHA = "a" * 40
BACKEND = "sha256:" + "b" * 64
FRONTEND = "sha256:" + "c" * 64


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="delivery360-release-trust-")
        self.addCleanup(directory.cleanup)
        trust = patch.dict(os.environ, {"SSL_CERT_FILE": write_test_ca(directory.name)})
        trust.start()
        self.addCleanup(trust.stop)

    def metadata(self):
        return release.image_manifest(REPOSITORY, SHA, BACKEND, FRONTEND)

    def run_record(self, **changes):
        return {
            "id": 1,
            "head_sha": SHA,
            "head_branch": "main",
            "event": "push",
            "path": ".github/workflows/ci-cd.yml",
            "head_repository": {"full_name": REPOSITORY},
            "status": "completed",
            "conclusion": "success",
            **changes,
        }

    def reader(self, overrides=None):
        data = {
            "namespace": {},
            "delivery360-runtime": runtime_secret(),
            "delivery360-tls": tls_secret(),
            "delivery360-uploads": {
                "status": {"phase": "Bound"},
                "spec": {"accessModes": ["ReadWriteMany"]},
            },
        }
        data.update(overrides or {})
        return lambda arguments: data[
            "namespace" if arguments[1] == "namespace" else arguments[2]
        ]

    def test_full_sha_and_lowercase_repository_make_consistent_tags(self):
        names = release.image_names(REPOSITORY, SHA)
        self.assertEqual(
            names["backend"],
            "ghcr.io/corporacionbethelst-ux/delivery_360-dev/backend:sha-" + SHA,
        )
        for repository in (
            "bad",
            "../repo",
            "owner/..",
            "owner/repo;touch",
            "owner/repo\n",
        ):
            with self.subTest(repository=repository), self.assertRaises(ValueError):
                release.image_names(repository, SHA)
        for sha in ("abc1234", "z" * 40, "a" * 40 + ";id", "a" * 40 + "\n"):
            with self.subTest(sha=sha), self.assertRaises(ValueError):
                release.image_names(REPOSITORY, sha)

    def test_artifact_requires_both_digests(self):
        for value in ("latest", "sha256:1234", "sha256:" + "z" * 64):
            with self.subTest(value=value), self.assertRaises(ValueError):
                release.image_manifest(REPOSITORY, SHA, value, FRONTEND)
        data = self.metadata()
        for changes in (
            {"revision": "d" * 40},
            {"repository": "foreign/repo"},
            {"api_base": "https://other.invalid"},
            {"extra": 1},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                release.validate_images({**data, **changes}, REPOSITORY, SHA)
        for reference in (
            "ghcr.io/foreign/repo/backend@" + BACKEND,
            "ghcr.io/corporacionbethelst-ux/delivery_360-dev/backend:latest",
        ):
            invalid = deepcopy(data)
            invalid["images"]["backend"] = reference
            with self.subTest(reference=reference), self.assertRaises(ValueError):
                release.validate_images(invalid, REPOSITORY, SHA)

    def test_rendered_resources_share_namespace_and_exact_digests(self):
        for environment, namespace, count in (
            ("staging", "delivery360-staging", 1),
            ("production", "delivery360", 2),
        ):
            with self.subTest(environment=environment):
                plan = release.render(
                    self.metadata(), REPOSITORY, SHA, environment, "app.delivery360.com"
                )
                self.assertEqual(len(plan["items"]), 5)
                self.assertTrue(
                    all(
                        item["metadata"]["namespace"] == namespace
                        for item in plan["items"]
                    )
                )
                for item in plan["items"]:
                    if item["kind"] == "Deployment":
                        self.assertEqual(item["spec"]["replicas"], count)
                        pod = item["spec"]["template"]["spec"]
                        self.assertFalse(pod["automountServiceAccountToken"])
                        self.assertTrue(pod["securityContext"]["runAsNonRoot"])
                        container = pod["containers"][0]
                        self.assertIn("@sha256:", container["image"])
                        self.assertFalse(
                            container["securityContext"]["allowPrivilegeEscalation"]
                        )
                backend = next(
                    item
                    for item in plan["items"]
                    if item["kind"] == "Deployment"
                    and item["metadata"]["name"] == "backend"
                )
                self.assertEqual(
                    backend["spec"]["template"]["spec"]["containers"][0][
                        "readinessProbe"
                    ]["httpGet"]["path"],
                    "/health/ready",
                )
                self.assertNotIn("__", json.dumps(plan))

    def test_render_rejects_host_and_environment_injection(self):
        for host in (
            "localhost",
            "127.0.0.1",
            "https://app.test",
            "app.test:443",
            "a.test/x",
            "a.test\nvalue",
            "*.test",
        ):
            with self.subTest(host=host), self.assertRaises(ValueError):
                release.render(self.metadata(), REPOSITORY, SHA, "staging", host)
        with self.assertRaises(ValueError):
            release.render(
                self.metadata(), REPOSITORY, SHA, "prod", "app.example.invalid"
            )

    def test_latest_ci_run_must_pass_and_come_from_the_expected_workflow(self):
        self.assertEqual(
            release.select_run(
                {"workflow_runs": [self.run_record()]}, REPOSITORY, SHA, "production"
            ),
            1,
        )
        for changes in (
            {"event": "pull_request"},
            {"head_sha": "d" * 40},
            {"path": "other.yml"},
            {"head_branch": "develop"},
            {"head_repository": {"full_name": "foreign/repo"}},
            {"conclusion": "failure"},
            {"conclusion": None, "status": "in_progress"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                release.select_run(
                    {"workflow_runs": [self.run_record(**changes)]},
                    REPOSITORY,
                    SHA,
                    "production",
                )
        with self.assertRaises(ValueError):
            release.select_run(
                {
                    "workflow_runs": [
                        self.run_record(),
                        self.run_record(id=2, conclusion="failure"),
                    ]
                },
                REPOSITORY,
                SHA,
                "staging",
            )
        self.assertEqual(
            release.select_run(
                {"workflow_runs": [self.run_record(head_branch="develop")]},
                REPOSITORY,
                SHA,
                "staging",
            ),
            1,
        )

    def test_preflight_checks_confirmation_context_secrets_and_persistent_storage(self):
        self.assertEqual(
            release.preflight(
                "production",
                "APPLY delivery360",
                "expected",
                self.reader(),
                lambda: "expected",
                expected_host="app.delivery360.com",
            ),
            "delivery360",
        )
        for confirmation, context in (
            ("APPLY delivery360-staging", "expected"),
            ("", "expected"),
            ("APPLY delivery360", "other"),
        ):
            with self.subTest(
                confirmation=confirmation, context=context
            ), self.assertRaises(ValueError):
                release.preflight(
                    "production",
                    confirmation,
                    "expected",
                    self.reader(),
                    lambda: context,
                    expected_host="app.delivery360.com",
                )
        for changes in (
            {"delivery360-runtime": {"data": {}}},
            {"delivery360-tls": {"type": "Opaque", "data": {}}},
            {"delivery360-uploads": {"status": {"phase": "Pending"}}},
            {
                "delivery360-uploads": {
                    "status": {"phase": "Bound"},
                    "spec": {"accessModes": ["ReadWriteOnce"]},
                }
            },
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                release.preflight(
                    "production",
                    "APPLY delivery360",
                    "expected",
                    self.reader(changes),
                    lambda: "expected",
                    expected_host="app.delivery360.com",
                )

    def test_staging_preflight_accepts_valid_tls_and_single_writer_storage(self):
        self.assertEqual(
            release.preflight(
                "staging",
                "APPLY delivery360-staging",
                "expected",
                self.reader({
                    "delivery360-uploads": {
                        "status": {"phase": "Bound"},
                        "spec": {"accessModes": ["ReadWriteOnce"]},
                    }
                }),
                lambda: "expected",
                expected_host="staging.delivery360.com",
            ),
            "delivery360-staging",
        )

    def test_invalid_target_host_fails_before_any_cluster_access(self):
        for environment, host in (
            ("staging", "https://app.delivery360.com"),
            ("production", "app.example.invalid"),
            ("production", None),
        ):
            reader = Mock()
            context = Mock()
            with self.subTest(host=host), self.assertRaises(ValueError):
                release.preflight(
                    environment,
                    "APPLY " + release.NAMESPACES[environment],
                    "expected",
                    reader,
                    context,
                    expected_host=host,
                )
            reader.assert_not_called()
            context.assert_not_called()

    def test_tls_failure_stops_preflight_before_storage_and_cannot_write(self):
        reader = Mock(side_effect=self.reader())
        with self.assertRaises(ValueError):
            release.preflight(
                "production", "APPLY delivery360", "expected",
                reader, lambda: "expected",
                expected_host="other.delivery360.com",
            )
        calls = [call.args[0] for call in reader.call_args_list]
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(arguments[0] == "get" for arguments in calls))
        self.assertFalse(any("pvc" in arguments for arguments in calls))

    def test_manual_apply_threads_the_reviewed_public_host_to_tls_preflight(self):
        deployment = yaml.load(
            (release.ROOT / ".github/workflows/deploy.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        apply = deployment["jobs"]["apply"]
        self.assertEqual(apply["env"]["PUBLIC_HOST"], "${{ inputs.public_host }}")
        step = next(
            item for item in apply["steps"]
            if "namespace=$(python scripts/release.py preflight" in item.get("run", "")
        )
        self.assertIn('--host "$PUBLIC_HOST"', step["run"])
        self.assertLess(
            step["run"].index("scripts/release.py preflight"),
            step["run"].index("kubectl apply --dry-run=server"),
        )
        self.assertLess(
            step["run"].index("kubectl apply --dry-run=server"),
            step["run"].index("kubectl apply -f"),
        )
        self.assertNotIn("continue-on-error", step)

    def test_registry_publication_waits_for_all_quality_and_security_checks(self):
        workflow = yaml.load(
            (release.ROOT / ".github/workflows/ci-cd.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        jobs = workflow["jobs"]
        for name in ("backend-security", "backend-container", "backend-arm64-runtime"):
            self.assertEqual(
                jobs[name]["strategy"]["matrix"]["providers"], ["false", "true"]
            )
            self.assertEqual(jobs[name]["strategy"]["fail-fast"], "false")
        self.assertEqual(
            set(jobs["release-readiness"]["needs"]),
            {
                "whatsapp-contract",
                "backend-test",
                "frontend-test",
                "frontend-security",
                "backend-security",
                "backend-container",
                "backend-arm64-runtime",
                "release-contract",
                "frontend-container",
                "local-functional-test",
                "security-scan",
                "business-capacity",
                "business-worker-capacity",
            },
        )
        for name in ("build-backend", "build-frontend"):
            self.assertEqual(jobs[name]["needs"], "release-readiness")
            self.assertEqual(jobs[name]["if"], "github.event_name == 'push'")
        deployment = yaml.load(
            (release.ROOT / ".github/workflows/deploy.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        self.assertEqual(set(deployment["on"]), {"workflow_dispatch"})
        self.assertEqual(
            deployment["on"]["workflow_dispatch"]["inputs"]["apply"]["default"], "false"
        )
        self.assertEqual(deployment["jobs"]["apply"]["needs"], "plan")

    def test_default_cluster_reads_pin_the_context_even_if_current_selection_changes(self):
        reader=self.reader()
        def contextual(arguments):
            self.assertEqual(arguments[:2],["--context","expected"])
            return reader(arguments[2:])
        with patch("scripts.release.kubectl_json",side_effect=contextual) as observed:
            result=release.preflight(
                "production","APPLY delivery360","expected",
                context_reader=lambda:"expected",expected_host="app.delivery360.com",
            )
        self.assertEqual(result,"delivery360")
        self.assertEqual(observed.call_count,4)
        self.assertTrue(all(c.args[0][2]=="get" for c in observed.call_args_list))

    def test_missing_kubectl_is_a_controlled_redacted_error(self):
        with patch("scripts.release.subprocess.run",side_effect=OSError("PRIVATE-MARKER")):
            with self.assertRaises(ValueError) as raised:
                release.preflight("production","APPLY delivery360","expected",
                                  expected_host="app.delivery360.com")
            self.assertNotIn("PRIVATE-MARKER",str(raised.exception))
            with self.assertRaises(ValueError) as raised:
                release.kubectl_json(["get","namespace","delivery360"])
            self.assertNotIn("PRIVATE-MARKER",str(raised.exception))

    def test_artifact_retry_is_bounded_and_keeps_byte_verification_required(self):
        workflow = yaml.load(
            (release.ROOT / ".github/workflows/ci-cd.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        steps = workflow["jobs"]["release-contract"]["steps"]
        initial = next(s for s in steps if s.get("id") == "download_release_examples")
        retry = next(
            s
            for s in steps
            if s.get("name") == "Retry the same reviewed plan artifact download once"
        )
        wait = next(
            s
            for s in steps
            if s.get("name") == "Allow the finalized artifact index to become visible"
        )
        comparison = next(
            s for s in steps if s.get("name") == "Verify artifact round-trip bytes"
        )
        self.assertEqual(initial["continue-on-error"], "true")
        self.assertNotIn("continue-on-error", retry)
        self.assertEqual(retry["uses"], initial["uses"])
        self.assertEqual(retry["with"], initial["with"])
        self.assertEqual(retry["if"], wait["if"])
        self.assertEqual(
            retry["if"],
            "${{ !cancelled() && steps.download_release_examples.outcome == 'failure' }}",
        )
        self.assertEqual(wait["run"], "sleep 2")
        self.assertNotIn("if", comparison)
        self.assertNotIn("continue-on-error", comparison)
        self.assertIn("read_bytes() !=", comparison["run"])
        self.assertLess(steps.index(initial), steps.index(wait))
        self.assertLess(steps.index(wait), steps.index(retry))
        self.assertLess(steps.index(retry), steps.index(comparison))

    def test_published_inventory_uses_read_only_registry_access(self):
        workflow = yaml.load(
            (release.ROOT / ".github/workflows/ci-cd.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        job = workflow["jobs"]["release-images"]
        self.assertEqual(job["permissions"], {"contents": "read", "packages": "read"})
        login = next(
            step
            for step in job["steps"]
            if step.get("uses", "").startswith("docker/login-action@")
        )
        self.assertEqual(login["with"]["registry"], "ghcr.io")
        self.assertEqual(login["with"]["password"], "${{ secrets.GITHUB_TOKEN }}")
        self.assertNotIn("continue-on-error", login)
        probe = next(
            step
            for step in job["steps"]
            if step.get("name")
            == "Verify the published backend inventories by immutable digest"
        )
        self.assertNotIn("continue-on-error", probe)
        self.assertIn(
            '"$backend" python runtime_lock.py --installed --profile providers', probe["run"]
        )
        self.assertIn("--network none --read-only", probe["run"])

    def test_published_backend_selects_the_locked_provider_profile(self):
        workflow = yaml.load(
            (release.ROOT / ".github/workflows/ci-cd.yml").read_text(),
            Loader=yaml.BaseLoader,
        )
        steps = workflow["jobs"]["build-backend"]["steps"]
        build = next(s for s in steps if s.get("id") == "build")
        self.assertIn("NOTIFICATION_PROVIDERS=true", build["with"]["build-args"])
        self.assertEqual(build["with"]["platforms"], "linux/amd64,linux/arm64")
        check = next(s for s in workflow["jobs"]["release-images"]["steps"]
                     if s.get("name") == "Verify published provider SDK contracts without network or credentials")
        self.assertNotIn("if", check)
        self.assertNotIn("continue-on-error", check)
        for value in (
            "--network none --read-only", "--cap-drop ALL",
            "--security-opt no-new-privileges", "--expected providers",
            "for arch in amd64 arm64", '"$backend"',
            "scripts/verify_provider_contract.py",
        ):
            self.assertIn(value, check["run"])
        self.assertIn('json.load(open(\'release-images.json\'))', check["run"])
        self.assertIn("-w /tmp", check["run"])

    def test_main_rules_require_the_aggregate_release_check(self):
        data = json.loads((release.ROOT / ".github/rulesets/main.json").read_text())
        rule = next(
            item for item in data["rules"] if item["type"] == "required_status_checks"
        )
        self.assertEqual(
            rule["parameters"]["required_status_checks"],
            [{"context": "release-readiness"}],
        )
        workflow = (release.ROOT / ".github/workflows/ci-cd.yml").read_text()
        self.assertIn("  release-readiness:", workflow)
        self.assertNotIn("deploy-production:", workflow)
        self.assertIn("npm audit --omit=dev --audit-level=moderate", workflow)
        self.assertIn("exit-code: '1'", workflow)


if __name__ == "__main__":
    unittest.main()
