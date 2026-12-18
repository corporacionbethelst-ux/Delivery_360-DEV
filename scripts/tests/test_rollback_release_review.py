"""Git ancestry and saved publication consistency cannot substitute for deployment approval."""

from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import rollback_release_review as check
from scripts.release import render
from scripts.tests.test_release_evidence import REPO, package


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def fixture(root):
    root = Path(root)
    repo = root / "history"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Local evidence test")
    git(repo, "config", "user.email", "ci@example.invalid")
    (repo / "version.txt").write_text("previous")
    git(repo, "add", "version.txt")
    git(repo, "commit", "-m", "previous")
    previous = git(repo, "rev-parse", "HEAD")
    (repo / "version.txt").write_text("current")
    git(repo, "add", "version.txt")
    git(repo, "commit", "-m", "current")
    current = git(repo, "rev-parse", "HEAD")
    old = package(root, previous, run_id=100, backend="b", frontend="c")
    new = package(root, current, run_id=200, backend="d", frontend="e")
    return repo, new, old


def images(value):
    from scripts.release_evidence import manifest_from_zip

    return manifest_from_zip(value["archive"], value["artifact"]["digest"])


def arguments(root, repo, current, previous):
    root = Path(root)
    data = images(current)
    plan = root / "current-plan.json"
    plan.write_text(
        json.dumps(
            render(data, REPO, data["revision"], "staging", "staging.example.invalid")
        )
    )
    args = [
        "--repository",
        REPO,
        "--current-revision",
        data["revision"],
        "--target-revision",
        images(previous)["revision"],
        "--git-directory",
        str(repo),
        "--environment",
        "staging",
        "--host",
        "staging.example.invalid",
        "--current-plan",
        str(plan),
        "--output",
        str(root / "review.json"),
    ]
    for prefix, value in [("current", current), ("target", previous)]:
        for name in ["run", "jobs", "artifact"]:
            path = root / (prefix + "-" + name + ".json")
            path.write_text(json.dumps(value[name]))
            args += ["--" + prefix + "-" + name, str(path)]
        args += ["--" + prefix + "-archive", str(value["archive"])]
    return args


class RollbackReleaseReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo, self.current, self.previous = fixture(self.root)

    def review(self, current=None, previous=None):
        current = self.current if current is None else current
        previous = self.previous if previous is None else previous
        data = images(current)
        return check.review(
            current,
            previous,
            render(data, REPO, data["revision"], "staging", "staging.example.invalid"),
            repository=REPO,
            current_revision=data["revision"],
            target_revision=images(previous)["revision"],
            environment="staging",
            host="staging.example.invalid",
            git_directory=self.repo,
        )

    def test_valid_pair_binds_history_and_both_publications_without_overclaim(self):
        result = self.review()
        self.assertTrue(result["local_history"]["target_is_ancestor"])
        self.assertFalse(result["local_history"]["repository_mutated"])
        for version in ["current", "target"]:
            self.assertTrue(
                result["saved_publication_evidence"][version][
                    "publication_evidence_consistent"
                ]
            )
            self.assertFalse(
                result["saved_publication_evidence"][version][
                    "external_source_authenticity_verified"
                ]
            )
        for name in [
            "publication_verified",
            "database_compatibility_verified",
            "application_deployed",
            "database_reverted",
        ]:
            self.assertIs(result[name], False)

    def test_real_git_history_and_worktree_are_unchanged(self):
        before = [
            git(self.repo, "rev-parse", "HEAD"),
            git(self.repo, "status", "--porcelain=v1"),
            (self.repo / "version.txt").read_bytes(),
        ]
        self.review()
        self.assertEqual(
            before,
            [
                git(self.repo, "rev-parse", "HEAD"),
                git(self.repo, "status", "--porcelain=v1"),
                (self.repo / "version.txt").read_bytes(),
            ],
        )

    def test_reversed_history_is_rejected(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.review(current=self.previous, previous=self.current)

    def test_distinct_unrelated_commit_is_rejected(self):
        tree = git(self.repo, "rev-parse", "HEAD^{tree}")
        unrelated = git(self.repo, "commit-tree", tree, "-m", "unrelated root")
        previous = package(self.root, unrelated, run_id=300)
        with self.assertRaises(subprocess.CalledProcessError):
            self.review(previous=previous)

    def test_missing_noncommit_same_or_malformed_git_revisions_are_rejected(self):
        previous = images(self.previous)["revision"]
        current = images(self.current)["revision"]
        with self.assertRaises(ValueError):
            check.verify_history(self.repo, current, current)
        for value in ["--help", "bad", None]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                check.verify_history(self.repo, value, current)
        with self.assertRaises(subprocess.CalledProcessError):
            check.verify_history(self.repo, "f" * 40, current)
        tree = git(self.repo, "rev-parse", "HEAD^{tree}")
        with self.assertRaises(ValueError):
            check.verify_history(self.repo, tree, current)

    def test_git_environment_overrides_cannot_redirect_the_history_check(self):
        overrides = dict(
            GIT_DIR="/SECRET",
            GIT_WORK_TREE="/SECRET",
            GIT_INDEX_FILE="/SECRET",
            GIT_OBJECT_DIRECTORY="/SECRET",
            GIT_ALTERNATE_OBJECT_DIRECTORIES="/SECRET",
            GIT_COMMON_DIR="/SECRET",
        )
        with patch.dict(os.environ, overrides):
            self.review()
        self.assertNotIn("SECRET", json.dumps(self.review()))

    def test_git_commands_disable_lazy_fetch_optional_locks_and_replacements(self):
        current = images(self.current)["revision"]
        previous = images(self.previous)["revision"]
        responses = ["true\n", "", "commit\n", "commit\n", ""]

        def response(*args, **kwargs):
            command = args[0]
            self.assertEqual(
                command[:3], ["git", "--no-optional-locks", "--no-replace-objects"]
            )
            self.assertEqual(kwargs["timeout"], 10)
            self.assertEqual(kwargs["env"]["GIT_NO_LAZY_FETCH"], "1")
            self.assertEqual(kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")
            return subprocess.CompletedProcess(command, 0, responses.pop(0), "")

        with patch.object(check.subprocess, "run", side_effect=response) as runner:
            check.verify_history(self.repo, previous, current)
        self.assertEqual(runner.call_count, 5)

    def test_promisor_configuration_is_rejected_before_object_lookup(self):
        git(self.repo, "config", "remote.origin.promisor", "true")
        with self.assertRaises(ValueError):
            self.review()

    def test_failed_publication_is_rejected_before_any_git_command(self):
        bad = deepcopy(self.current)
        bad["run"]["conclusion"] = "failure"
        with patch.object(check.subprocess, "run") as runner, self.assertRaises(
            ValueError
        ):
            self.review(current=bad)
        runner.assert_not_called()

    def test_cli_complete_report_has_no_private_input_or_git_path(self):
        self.current["run"]["private"] = "SECRET"
        args = arguments(self.root, self.repo, self.current, self.previous)
        with redirect_stdout(io.StringIO()) as output:
            check.main(args)
        result = json.loads((self.root / "review.json").read_text())
        self.assertNotIn("SECRET", json.dumps(result))
        self.assertNotIn(str(self.repo), json.dumps(result))
        self.assertNotIn("SECRET", output.getvalue())

    def test_cli_output_and_inputs_are_never_overwritten(self):
        args = arguments(self.root, self.repo, self.current, self.previous)
        path = self.root / "review.json"
        path.write_text("preserve")
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            check.main(args)
        self.assertEqual(path.read_text(), "preserve")
        index = args.index("--output") + 1
        source = self.root / "current-run.json"
        before = source.read_bytes()
        args[index] = str(source)
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            check.main(args)
        self.assertEqual(source.read_bytes(), before)

    def test_cli_failures_emit_no_partial_report_or_private_details(self):
        args = arguments(self.root, self.repo, self.current, self.previous)
        (self.root / "target-jobs.json").write_text('{"private":"SECRET"}')
        with redirect_stdout(io.StringIO()) as output, self.assertRaises(
            SystemExit
        ) as error:
            check.main(args)
        self.assertEqual(str(error.exception), "Rollback evidence review failed")
        self.assertEqual(output.getvalue(), "")
        self.assertFalse((self.root / "review.json").exists())

    def test_cli_git_timeout_is_private_and_never_retried(self):
        args = arguments(self.root, self.repo, self.current, self.previous)
        with patch.object(
            check.subprocess, "run", side_effect=subprocess.TimeoutExpired("SECRET", 10)
        ) as runner, redirect_stdout(io.StringIO()) as output, self.assertRaises(
            SystemExit
        ) as error:
            check.main(args)
        self.assertEqual(runner.call_count, 1)
        self.assertEqual(str(error.exception), "Rollback evidence review failed")
        self.assertEqual(output.getvalue(), "")
        self.assertFalse((self.root / "review.json").exists())

    def test_cli_duplicate_json_and_symlink_input_are_rejected(self):
        args = arguments(self.root, self.repo, self.current, self.previous)
        path = self.root / "current-run.json"
        path.write_text('{"id":1,"id":1}')
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            check.main(args)
        path.unlink()
        path.symlink_to(self.root / "target-run.json")
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            check.main(args)
        self.assertFalse((self.root / "review.json").exists())


if __name__ == "__main__":
    unittest.main()
