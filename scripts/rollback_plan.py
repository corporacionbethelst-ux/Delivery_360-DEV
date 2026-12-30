"""Prepare an offline image rollback review; never contact a cluster or migrate data."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

if __package__:
    from .release import NAMESPACES, render, validate_images
else:
    from release import NAMESPACES, render, validate_images

MAX_INPUT_BYTES = 1024 * 1024


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def load_json(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Regular JSON file required")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON field")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError("Non-finite JSON value")

    with path.open("rb") as source:
        raw = source.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("Input too large")
    return json.loads(
        raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid_constant
    )


def without_revision_metadata(plan):
    """Recognize only the exact historical template before revision annotations."""
    result = deepcopy(plan)
    for item in result["items"]:
        locations = [item["metadata"]]
        if item["kind"] == "Deployment":
            locations.append(item["spec"]["template"]["metadata"])
        for metadata in locations:
            annotations = metadata.get("annotations", {})
            annotations.pop("delivery360.com/revision", None)
            if not annotations:
                metadata.pop("annotations", None)
    return result


def prepare(current, previous, active_plan, *, repository, environment, host):
    """Keep current configuration; replace images and their bound revision metadata."""
    for images in [current, previous]:
        if not isinstance(images, dict) or type(images.get("schema")) is not int:
            raise ValueError("Invalid image metadata")
        validate_images(images, repository, images.get("revision"))
    if current["revision"] == previous["revision"]:
        raise ValueError("Different release revisions required")
    expected = render(current, repository, current["revision"], environment, host)
    # Canonical serialization also distinguishes bool from int and int from float.
    legacy = False
    if canonical(active_plan) != canonical(expected):
        historical = without_revision_metadata(expected)
        if canonical(active_plan) != canonical(historical):
            raise ValueError("Current plan differs from the approved configuration")
        expected = historical
        legacy = True
    result = deepcopy(expected)
    changes = []
    for item in result["items"]:
        if not legacy:
            item["metadata"]["annotations"]["delivery360.com/revision"] = previous["revision"]
        if item["kind"] != "Deployment":
            continue
        if not legacy:
            item["spec"]["template"]["metadata"]["annotations"][
                "delivery360.com/revision"
            ] = previous["revision"]
        name = item["metadata"]["name"]
        containers = item["spec"]["template"]["spec"]["containers"]
        if name not in {"backend", "frontend"} or len(containers) != 1:
            raise ValueError("Unexpected workload topology")
        container = containers[0]
        if container["name"] != name or container["image"] != current["images"][name]:
            raise ValueError("Current workload image mismatch")
        target = previous["images"][name]
        if container["image"] != target:
            changes.append(
                dict(
                    workload=name,
                    container=name,
                    current=container["image"],
                    target=target,
                )
            )
        container["image"] = target
    if not changes:
        raise ValueError("No image change to review")
    # Binding to the known template rules out sidecars and hidden resource edits.
    target = render(previous, repository, previous["revision"], environment, host)
    if legacy:
        target = without_revision_metadata(target)
    if canonical(result) != canonical(target):
        raise ValueError("Unexpected rollback mutation")
    return dict(
        schema=1,
        kind="Delivery360RollbackReview",
        repository=repository.lower(),
        environment=environment,
        namespace=NAMESPACES[environment],
        host=host,
        current_revision=current["revision"],
        target_revision=previous["revision"],
        current_plan_sha256=hashlib.sha256(canonical(expected).encode()).hexdigest(),
        rollback_plan_sha256=hashlib.sha256(canonical(result).encode()).hexdigest(),
        image_changes=changes,
        publication_verified=False,
        database_compatibility_verified=False,
        application_deployed=False,
        database_reverted=False,
        required_checks=[
            "published_digests_and_ci",
            "database_and_document_compatibility",
            "backup_restore_and_recovery_objectives",
            "staging_acceptance",
            "context_secrets_tls_storage_preflight",
            "post_change_readiness_and_business_acceptance",
        ],
        plan=result,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current-images", required=True)
    parser.add_argument("--previous-images", required=True)
    parser.add_argument("--current-plan", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--environment", choices=sorted(NAMESPACES), required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        result = prepare(
            load_json(args.current_images),
            load_json(args.previous_images),
            load_json(args.current_plan),
            repository=args.repository,
            environment=args.environment,
            host=args.host,
        )
        output = json.dumps(result, indent=2, allow_nan=False) + "\n"
        # Validation completes first. Exclusive creation preserves existing files.
        with Path(args.output).open("x", encoding="utf-8") as destination:
            destination.write(output)
    except Exception:
        raise SystemExit("Rollback plan generation failed") from None
    print("Offline rollback review generated; no deployment or data rollback performed")


if __name__ == "__main__":
    main()
