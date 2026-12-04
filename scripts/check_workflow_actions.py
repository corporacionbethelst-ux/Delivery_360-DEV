"""Validate reviewed, immutable workflow actions without a network dependency."""

import json
from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[1]
ACTION = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_./-]+)?")
REVISION = re.compile(r"[0-9a-f]{40}")


def validate(root: Path) -> dict:
    lock = json.loads((root / ".github/actions-lock.json").read_text())
    if lock.get("schema_version") != 1 or lock.get("minimum_runner") != "2.329.0":
        raise ValueError("Unsupported action lock or runner requirement")
    approved = lock.get("actions")
    if not isinstance(approved, dict) or not approved:
        raise ValueError("Action lock is empty")
    for action, record in approved.items():
        if not ACTION.fullmatch(action) or ".." in action.split("/"):
            raise ValueError("Invalid action identity")
        revision = record.get("revision", "")
        if not REVISION.fullmatch(revision):
            raise ValueError(f"Action is not pinned: {action}")
        if record.get("runtime") not in {"node24", "composite"}:
            raise ValueError(f"Unreviewed runtime: {action}")
        # The owner/repository pair and optional action directory are independent.
        owner, repository, *subpath = action.split("/", 2)
        prefix = f"https://github.com/{owner}/{repository}/blob/{revision}/"
        expected = prefix + (subpath[0] + "/" if subpath else "")
        if record.get("source") not in {expected + "action.yml", expected + "action.yaml"}:
            raise ValueError(f"Metadata source does not match the pin: {action}")
        if not record.get("version"):
            raise ValueError(f"Missing reviewed version: {action}")
    seen = set()
    references = 0
    workflows = sorted((root / ".github/workflows").glob("*.y*ml"))
    if not workflows:
        raise ValueError("No workflows found")
    for path in workflows:
        workflow = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        for job in workflow["jobs"].values():
            targets = [job] if "uses" in job else job.get("steps", [])
            for step in targets:
                if "uses" not in step:
                    continue
                action, separator, revision = step["uses"].partition("@")
                if not separator or action not in approved:
                    raise ValueError(f"Unreviewed action in {path.name}: {action}")
                if revision != approved[action]["revision"]:
                    raise ValueError(f"Action differs from reviewed pin: {action}")
                seen.add(action)
                references += 1
    if seen != set(approved):
        raise ValueError("Action lock contains unused entries")
    return {"workflows": len(workflows), "actions": len(seen), "references": references}


if __name__ == "__main__":
    print(json.dumps(validate(ROOT), sort_keys=True))
