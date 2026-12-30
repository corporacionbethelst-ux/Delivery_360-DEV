"""Read-only comparison of observed deployments with the reviewed plan.

A rollout observation is not a transaction, readiness certificate or acceptance.
"""
import argparse
import hashlib
from pathlib import Path
import re

if __package__:
    from .deployment_review import read_document, write_new
    from .release import NAMESPACES, image_names
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.deployment_review import read_document, write_new
    from scripts.release import NAMESPACES, image_names

ERROR = "Deployment observation rejected; check context, revision, rollout and reviewed images."


def _compare(plan, observed, repository, revision, environment):
    names = image_names(repository, revision)
    if environment not in NAMESPACES or not isinstance(plan, dict) or not isinstance(observed, dict):
        raise ValueError(ERROR)
    expected = [item for item in plan.get("items", []) if item.get("kind") == "Deployment"]
    actual = observed.get("items")
    if len(expected) != 2 or not isinstance(actual, list) or len(actual) != 2:
        raise ValueError(ERROR)
    records = {}
    for item in actual:
        if not isinstance(item, dict) or item.get("kind") != "Deployment":
            raise ValueError(ERROR)
        metadata = item.get("metadata", {})
        name = metadata.get("name")
        if name not in names or name in records or metadata.get("namespace") != NAMESPACES[environment]:
            raise ValueError(ERROR)
        records[name] = item
    result = {}
    for target in expected:
        name = target["metadata"]["name"]
        if name not in records:
            raise ValueError(ERROR)
        item = records[name]
        metadata, spec, status = item["metadata"], item.get("spec", {}), item.get("status", {})
        wanted = target["spec"]
        desired = wanted.get("replicas")
        generation = metadata.get("generation")
        observed_generation = status.get("observedGeneration")
        if type(desired) is not int or desired != (2 if environment == "production" else 1):
            raise ValueError(ERROR)
        if type(generation) is not int or generation < 1 or type(observed_generation) is not int or observed_generation < generation:
            raise ValueError(ERROR)
        for key in ("replicas", "updatedReplicas", "readyReplicas", "availableReplicas"):
            if type(status.get(key)) is not int or status[key] != desired:
                raise ValueError(ERROR)
        unavailable = status.get("unavailableReplicas", 0)
        if type(unavailable) is not int or unavailable != 0 or type(spec.get("replicas")) is not int or spec["replicas"] != desired:
            raise ValueError(ERROR)
        for resource in (metadata, spec.get("template", {}).get("metadata", {}), target["metadata"], wanted["template"]["metadata"]):
            if resource.get("annotations", {}).get("delivery360.com/revision") != revision:
                raise ValueError(ERROR)
        pod = spec.get("template", {}).get("spec", {})
        wanted_pod = wanted["template"]["spec"]
        if pod.get("automountServiceAccountToken") is not False or pod.get("securityContext") != wanted_pod["securityContext"]:
            raise ValueError(ERROR)
        containers = pod.get("containers")
        if not isinstance(containers, list) or len(containers) != 1:
            raise ValueError(ERROR)
        container, desired_container = containers[0], wanted_pod["containers"][0]
        image = desired_container["image"]
        prefix = re.escape(names[name].split(":sha-")[0]) + r"@sha256:[0-9a-f]{64}"
        if not re.fullmatch(prefix, image) or container.get("name") != name or container.get("image") != image:
            raise ValueError(ERROR)
        if container.get("securityContext") != desired_container["securityContext"]:
            raise ValueError(ERROR)
        for key in ("env", "envFrom"):
            if container.get(key, []) != desired_container.get(key, []):
                raise ValueError(ERROR)
        result[name] = {"image": image, "replicas": desired, "generation": generation}
    if set(result) != set(names):
        raise ValueError(ERROR)
    return {
        "schema": 1, "scope": "deployment_rollout_observation",
        "repository": repository.lower(), "revision": revision,
        "environment": environment, "namespace": NAMESPACES[environment],
        "deployments": result, "production_accepted": False,
    }


def compare(plan, observed, repository, revision, environment):
    try:
        return _compare(plan, observed, repository, revision, environment)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        raise ValueError(ERROR) from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "observed", "repository", "revision", "plan-sha256", "output"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--environment", choices=NAMESPACES, required=True)
    args = parser.parse_args()
    try:
        plan, raw = read_document(args.plan)
        if not re.fullmatch(r"[0-9a-f]{64}", args.plan_sha256) or hashlib.sha256(raw).hexdigest() != args.plan_sha256:
            raise ValueError(ERROR)
        observed, _ = read_document(args.observed)
        result = compare(plan, observed, args.repository, args.revision, args.environment)
        write_new(args.output, result)
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError, AttributeError):
        parser.exit(1, ERROR + "\n")
    print("Reviewed deployment images and rollout observed; production acceptance remains pending.")


if __name__ == "__main__":
    main()
