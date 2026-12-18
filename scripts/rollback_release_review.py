"""Bind an offline rollback review to saved publication evidence and local Git history."""

import argparse
import json
import os
import re
from pathlib import Path
import subprocess

if __package__:
    from .release_evidence import verify
    from .rollback_plan import load_json, prepare
    from .release import NAMESPACES
else:
    from release_evidence import verify
    from rollback_plan import load_json, prepare
    from release import NAMESPACES


def verify_history(directory, previous, current):
    directory = Path(directory)
    if (
        not directory.is_dir()
        or previous == current
        or any(
            not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value)
            for value in [previous, current]
        )
    ):
        raise ValueError("Distinct commits and a local repository are required")
    env = os.environ.copy()
    for key in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
    ):
        env.pop(key, None)
    for key in list(env):
        if key == "GIT_CONFIG" or key.startswith("GIT_CONFIG_"):
            env.pop(key, None)
    env.update(GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")

    def git(*arguments, allow_missing=False):
        result = subprocess.run(
            [
                "git",
                "--no-optional-locks",
                "--no-replace-objects",
                "-C",
                str(directory),
                *arguments,
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=not allow_missing,
            env=env,
        )
        if allow_missing and result.returncode == 1:
            return ""
        if result.returncode:
            raise ValueError("Local Git check failed")
        return result.stdout.strip()

    if git("rev-parse", "--is-inside-work-tree") != "true":
        raise ValueError("Local worktree required")
    if git(
        "config",
        "--get-regexp",
        r"^(extensions\.partialclone|remote\..*\.promisor)$",
        allow_missing=True,
    ):
        raise ValueError("Fully local non-promisor repository required")
    for revision in [previous, current]:
        if git("cat-file", "-t", revision) != "commit":
            raise ValueError("Commit object required")
    git("merge-base", "--is-ancestor", previous, current)
    return dict(
        target_is_ancestor=True,
        current_revision=current,
        target_revision=previous,
        lazy_fetch_disabled=True,
        repository_mutated=False,
    )


def review(
    current_package,
    previous_package,
    active_plan,
    *,
    repository,
    current_revision,
    target_revision,
    environment,
    host,
    git_directory
):
    current, current_evidence = verify(
        **current_package,
        repository=repository,
        revision=current_revision,
        environment=environment
    )
    previous, previous_evidence = verify(
        **previous_package,
        repository=repository,
        revision=target_revision,
        environment=environment
    )
    history = verify_history(git_directory, target_revision, current_revision)
    result = prepare(
        current,
        previous,
        active_plan,
        repository=repository,
        environment=environment,
        host=host,
    )
    result["saved_publication_evidence"] = dict(
        current=current_evidence, target=previous_evidence
    )
    result["local_history"] = history
    # Evidence consistency is separate from authenticity, live registry and data compatibility.
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--current-revision", required=True)
    parser.add_argument("--target-revision", required=True)
    parser.add_argument("--git-directory", required=True)
    parser.add_argument("--environment", choices=sorted(NAMESPACES), required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--current-plan", required=True)
    parser.add_argument("--output", required=True)
    for prefix in ["current", "target"]:
        for field in ["run", "jobs", "artifact", "archive"]:
            parser.add_argument("--" + prefix + "-" + field, required=True)
    args = parser.parse_args(argv)
    try:

        def package(prefix):
            return {
                field: (
                    getattr(args, prefix + "_" + field)
                    if field == "archive"
                    else load_json(getattr(args, prefix + "_" + field))
                )
                for field in ["run", "jobs", "artifact", "archive"]
            }

        result = review(
            package("current"),
            package("target"),
            load_json(args.current_plan),
            repository=args.repository,
            current_revision=args.current_revision,
            target_revision=args.target_revision,
            environment=args.environment,
            host=args.host,
            git_directory=args.git_directory,
        )
        with Path(args.output).open("x", encoding="utf-8") as destination:
            destination.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    except Exception:
        raise SystemExit("Rollback evidence review failed") from None
    print("Offline evidence review generated; no deployment or data rollback performed")


if __name__ == "__main__":
    main()
