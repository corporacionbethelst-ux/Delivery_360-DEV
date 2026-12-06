"""Build reuse must preserve release gates, fresh production apt and image checks."""

from pathlib import Path
import unittest

import yaml


class ReleaseBuildCacheTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[2]
        self.root = root
        self.jobs = yaml.load(
            (root / ".github/workflows/ci-cd.yml").read_text(), Loader=yaml.BaseLoader
        )["jobs"]

    def build(self, component):
        job = self.jobs["build-" + component]
        steps = [s for s in job["steps"] if s.get("id") == "build"]
        self.assertEqual(len(steps), 1)
        return job, steps[0]

    def test_component_caches_are_distinct_and_optional_to_export(self):
        scopes = set()
        for component in ["backend", "frontend"]:
            _, step = self.build(component)
            options = step["with"]
            scope = "delivery360-" + component + "-runtime-v1"
            self.assertEqual(options["cache-from"], "type=gha,version=2,scope=" + scope)
            self.assertEqual(
                options["cache-to"],
                "type=gha,version=2,scope=" + scope + ",mode=max,ignore-error=true",
            )
            scopes.add(scope)
            self.assertNotIn("continue-on-error", step)
        self.assertEqual(len(scopes), 2)

    def test_base_images_are_pulled_and_backend_production_is_always_rebuilt(self):
        for component in ["backend", "frontend"]:
            _, step = self.build(component)
            self.assertEqual(step["with"]["pull"], "true")
            self.assertNotIn("no-cache", step["with"])
        _, backend = self.build("backend")
        self.assertEqual(backend["with"]["no-cache-filters"], "production")
        dockerfile = (self.root / "backend/Dockerfile").read_text()
        production = dockerfile.split(" AS production\n", 1)[1]
        self.assertIn("apt-get update", production)
        self.assertIn("apt-get install", production)

    def test_cache_does_not_bypass_release_gates_or_change_build_contract(self):
        for component in ["backend", "frontend"]:
            job, step = self.build(component)
            self.assertEqual(job["needs"], "release-readiness")
            self.assertEqual(job["if"], "github.event_name == 'push'")
            self.assertEqual(job["permissions"], {"contents": "read", "packages": "write"})
            self.assertNotIn("continue-on-error", job)
            self.assertEqual(step["with"]["platforms"], "linux/amd64,linux/arm64")
            self.assertEqual(step["with"]["push"], "true")
            self.assertEqual(step["with"]["tags"], "${{ steps.image.outputs.image }}")
            self.assertEqual(job["outputs"]["digest"], "${{ steps.build.outputs.digest }}")
        release = self.jobs["release-images"]
        self.assertEqual(release["needs"], ["build-backend", "build-frontend"])
        self.assertEqual(release["permissions"], {"contents": "read", "packages": "read"})
        self.assertIn(
            "Verify the published backend inventories by immutable digest",
            [s.get("name") for s in release["steps"]],
        )

    def test_dependency_and_environment_context_boundaries_remain_excluded(self):
        for component in ["backend", "frontend"]:
            patterns = (self.root / component / ".dockerignore").read_text().splitlines()
            self.assertIn(".env*", patterns)
            self.assertIn(".git", patterns)
            _, step = self.build(component)
            self.assertNotIn("secrets", step["with"])
        backend = (self.root / "backend/Dockerfile").read_text()
        self.assertIn("--require-hashes", backend)
        self.assertIn("pip check", backend)
        frontend = (self.root / "frontend/Dockerfile").read_text()
        self.assertIn("npm ci --strict-ssl=true", frontend)


if __name__ == "__main__":
    unittest.main()
