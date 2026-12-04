"""Reject mutable, unreviewed and mismatched workflow dependencies."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from scripts import check_workflow_actions as actions


class WorkflowActionTests(unittest.TestCase):
    def test_repository_workflows_use_only_reviewed_pins(self):
        result = actions.validate(actions.ROOT)
        self.assertEqual(result["workflows"], 2)
        self.assertEqual(result["actions"], 13)
        self.assertGreater(result["references"], result["actions"])

    def fixture(self, root, reference=None, record=None):
        action = "example/action"
        sha = "a" * 40
        metadata = {
            "revision": sha,
            "version": "v6.0.0",
            "runtime": "node24",
            "source": f"https://github.com/{action}/blob/{sha}/action.yml",
        }
        metadata.update(record or {})
        directory = root / ".github/workflows"
        directory.mkdir(parents=True, exist_ok=True)
        (directory.parent / "actions-lock.json").write_text(json.dumps({
            "schema_version": 1, "minimum_runner": "2.329.0",
            "actions": {action: metadata},
        }))
        (directory / "test.yml").write_text(
            "on: push\njobs:\n  test:\n    steps:\n"
            f"      - uses: {reference or action + '@' + sha}\n"
        )

    def test_approved_revision_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            self.assertEqual(actions.validate(root)["references"], 1)

    def test_mutable_or_unreviewed_references_fail(self):
        for reference in (
            "example/action@v6", "example/action@main",
            "example/action@" + "b" * 40,
            "foreign/action@" + "a" * 40,
            "./unreviewed-action", "docker://image:latest",
        ):
            with self.subTest(reference=reference), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root, reference=reference)
                with self.assertRaises(ValueError):
                    actions.validate(root)

    def test_unreviewed_metadata_fails(self):
        for record in (
            {"revision": "v6"}, {"revision": "a" * 39},
            {"runtime": "node20"}, {"runtime": "docker"},
            {"source": "https://github.com/foreign/action/blob/" + "a" * 40 + "/action.yml"},
            {"version": ""},
        ):
            with self.subTest(record=record), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.fixture(root, record=record)
                with self.assertRaises(ValueError):
                    actions.validate(root)

    def test_unused_approval_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            path = root / ".github/actions-lock.json"
            data = json.loads(path.read_text())
            extra = deepcopy(data["actions"]["example/action"])
            extra["source"] = extra["source"].replace("example/action", "other/action")
            data["actions"]["other/action"] = extra
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                actions.validate(root)

    def test_reusable_workflows_cannot_bypass_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            (root / ".github/workflows/reuse.yml").write_text(
                "on: push\njobs:\n  reuse:\n    uses: foreign/repo/.github/workflows/test.yml@main\n"
            )
            with self.assertRaises(ValueError):
                actions.validate(root)


if __name__ == "__main__":
    unittest.main()
