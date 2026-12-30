"""Bind an offline deployment plan to immutable release inputs and exact bytes.

No cluster/network access, credentials, apply or acceptance decisions.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

if __package__:
    from .release import NAMESPACES, render, validate_images
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.release import NAMESPACES, render, validate_images

MAX_BYTES = 2 * 1024 * 1024
ERROR = "Deployment review rejected; check immutable inputs and a new review path."


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(ERROR)
        result[key] = value
    return result


def read_document(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError(ERROR)
    value = json.loads(
        raw.decode("utf-8"), object_pairs_hook=_pairs,
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(ERROR)),
    )
    return value, raw


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def review(plan, raw, images, repository, revision, environment, host, publication_run):
    if type(publication_run) is not int or publication_run <= 0:
        raise ValueError(ERROR)
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
        raise ValueError(ERROR)
    # Require the parsed object to describe those exact bytes, including types.
    parsed = json.loads(
        raw.decode("utf-8"), object_pairs_hook=_pairs,
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(ERROR)),
    )
    if canonical(parsed) != canonical(plan):
        raise ValueError(ERROR)
    if not isinstance(images, dict) or type(images.get("schema")) is not int:
        raise ValueError(ERROR)
    validate_images(images, repository, revision)
    expected = render(images, repository, revision, environment, host)
    if canonical(plan) != canonical(expected):
        raise ValueError(ERROR)
    return {
        "schema": 1,
        "scope": "deployment_plan_review",
        "repository": repository.lower(),
        "revision": revision,
        "environment": environment,
        "namespace": NAMESPACES[environment],
        "host": host,
        "publication_run_id": publication_run,
        "plan_sha256": hashlib.sha256(raw).hexdigest(),
        "images": dict(images["images"]),
        "cluster_checked": False,
        "production_accepted": False,
    }


def verify(record, plan, raw, images, repository, revision, environment, host,
           publication_run, expected_sha256):
    if not isinstance(expected_sha256, str) or not re.fullmatch(
        r"[0-9a-f]{64}", expected_sha256
    ):
        raise ValueError(ERROR)
    expected = review(plan, raw, images, repository, revision, environment, host,
                      publication_run)
    if expected["plan_sha256"] != expected_sha256 or canonical(record) != canonical(expected):
        raise ValueError(ERROR)
    return expected


def write_new(path, record):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(json.dumps(record, indent=2, ensure_ascii=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "verify"))
    for name in ("repository", "revision", "host", "plan", "images", "review"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--environment", choices=NAMESPACES, required=True)
    parser.add_argument("--publication-run", type=int, required=True)
    parser.add_argument("--expected-plan-sha256")
    args = parser.parse_args()
    try:
        plan, raw = read_document(args.plan)
        images, _ = read_document(args.images)
        values = (plan, raw, images, args.repository, args.revision,
                  args.environment, args.host, args.publication_run)
        if args.command == "prepare":
            result = review(*values)
            write_new(args.review, result)
        else:
            record, _ = read_document(args.review)
            result = verify(record, *values, args.expected_plan_sha256)
        print(result["plan_sha256"])
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError):
        parser.exit(1, ERROR + "\n")


if __name__ == "__main__":
    main()
