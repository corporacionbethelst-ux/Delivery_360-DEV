"""Check consistency of saved publication evidence; never authenticate remote claims."""

import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import zipfile

if __package__:
    from .release import NAMESPACES, image_names, validate_images
    from .rollback_plan import canonical
else:
    from release import NAMESPACES, image_names, validate_images
    from rollback_plan import canonical

MAX_ARCHIVE_BYTES = 1024 * 1024
MAX_MANIFEST_BYTES = 32 * 1024
REQUIRED_JOBS = {
    "release-contract",
    "frontend-test",
    "frontend-security",
    "security-scan",
    "backend-test",
    "local-functional-test",
    "frontend-container",
    "backend-security (false)",
    "backend-security (true)",
    "backend-container (false)",
    "backend-container (true)",
    "backend-arm64-runtime (false)",
    "backend-arm64-runtime (true)",
    "release-readiness",
    "build-backend",
    "build-frontend",
    "release-images",
}
PUBLICATION_STEPS = {
    "Record both published digests for this exact commit",
    "Verify the published backend inventories by immutable digest",
}


def positive(value):
    return type(value) is int and value > 0


def manifest_from_zip(path, digest):
    path = Path(path)
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_size > MAX_ARCHIVE_BYTES
    ):
        raise ValueError("Bounded regular archive required")
    with path.open("rb") as source:
        raw = source.read(MAX_ARCHIVE_BYTES + 1)
    if (
        len(raw) > MAX_ARCHIVE_BYTES
        or "sha256:" + hashlib.sha256(raw).hexdigest() != digest
    ):
        raise ValueError("Artifact digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) != 1:
            raise ValueError("Single manifest archive required")
        item = entries[0]
        name = PurePosixPath(item.filename)
        if (
            name.is_absolute()
            or ".." in name.parts
            or "\\" in item.filename
            or name.name != "release-images.json"
            or item.is_dir()
            or item.flag_bits & 1
            or item.file_size > MAX_MANIFEST_BYTES
            or (item.external_attr >> 16) & 0o170000 == 0o120000
        ):
            raise ValueError("Unsafe manifest archive")
        with archive.open(item) as source:
            body = source.read(MAX_MANIFEST_BYTES + 1)
        if len(body) > MAX_MANIFEST_BYTES:
            raise ValueError("Manifest too large")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate manifest field")
            result[key] = value
        return result

    return json.loads(body.decode("utf-8"), object_pairs_hook=unique)


def verify(run, jobs, artifact, archive, *, repository, revision, environment):
    image_names(repository, revision)
    if environment not in NAMESPACES:
        raise ValueError("Unknown environment")
    if (
        not isinstance(run, dict)
        or not positive(run.get("id"))
        or not positive(run.get("run_attempt"))
        or run.get("head_sha") != revision
        or run.get("event") != "push"
        or run.get("path") != ".github/workflows/ci-cd.yml"
        or run.get("head_branch")
        not in ({"main"} if environment == "production" else {"main", "develop"})
        or run.get("status") != "completed"
        or run.get("conclusion") != "success"
        or not isinstance(run.get("head_repository"), dict)
        or not isinstance(run["head_repository"].get("full_name"), str)
        or run["head_repository"]["full_name"].lower() != repository.lower()
    ):
        raise ValueError("Publication workflow mismatch")
    if (
        not isinstance(jobs, dict)
        or type(jobs.get("total_count")) is not int
        or not isinstance(jobs.get("jobs"), list)
        or jobs["total_count"] != len(jobs["jobs"])
    ):
        raise ValueError("Complete job history required")
    latest, identities = {}, set()
    for row in jobs["jobs"]:
        if (
            not isinstance(row, dict)
            or not positive(row.get("id"))
            or row["id"] in identities
            or row.get("run_id") != run["id"]
            or type(row.get("run_id")) is not int
            or row.get("head_sha") != revision
            or row.get("name") not in REQUIRED_JOBS
            or not positive(row.get("run_attempt"))
            or row["run_attempt"] > run["run_attempt"]
        ):
            raise ValueError("Job provenance mismatch")
        identities.add(row["id"])
        previous = latest.get(row["name"])
        if previous is None or (row["run_attempt"], row["id"]) > (
            previous["run_attempt"],
            previous["id"],
        ):
            latest[row["name"]] = row
    if (
        set(latest) != REQUIRED_JOBS
        or max(row["run_attempt"] for row in latest.values()) != run["run_attempt"]
        or any(
            row.get("status") != "completed" or row.get("conclusion") != "success"
            for row in latest.values()
        )
    ):
        raise ValueError("Latest publication jobs have not passed")
    steps = latest["release-images"].get("steps")
    if not isinstance(steps, list):
        raise ValueError("Publication steps missing")
    for name in PUBLICATION_STEPS:
        rows = [
            step
            for step in steps
            if isinstance(step, dict) and step.get("name") == name
        ]
        if (
            len(rows) != 1
            or rows[0].get("status") != "completed"
            or rows[0].get("conclusion") != "success"
        ):
            raise ValueError("Publication step has not passed")
    if (
        not isinstance(artifact, dict)
        or not positive(artifact.get("id"))
        or artifact.get("name") != "release-images"
        or artifact.get("expired") is not False
        or not isinstance(artifact.get("workflow_run"), dict)
        or type(artifact["workflow_run"].get("id")) is not int
        or artifact["workflow_run"]["id"] != run["id"]
        or artifact["workflow_run"].get("head_sha") != revision
        or not isinstance(artifact.get("digest"), str)
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", artifact["digest"])
    ):
        raise ValueError("Release artifact provenance mismatch")
    images = manifest_from_zip(archive, artifact["digest"])
    if not isinstance(images, dict) or type(images.get("schema")) is not int:
        raise ValueError("Invalid image manifest")
    validate_images(images, repository, revision)
    evidence = dict(
        revision=revision,
        workflow_run=run["id"],
        run_attempt=run["run_attempt"],
        latest_jobs=len(latest),
        historical_jobs=len(jobs["jobs"]) - len(latest),
        artifact_id=artifact["id"],
        artifact_digest=artifact["digest"],
        run_document_sha256=hashlib.sha256(canonical(run).encode()).hexdigest(),
        jobs_document_sha256=hashlib.sha256(canonical(jobs).encode()).hexdigest(),
        artifact_document_sha256=hashlib.sha256(
            canonical(artifact).encode()
        ).hexdigest(),
        publication_evidence_consistent=True,
        external_source_authenticity_verified=False,
        live_registry_verified=False,
        cache_exports_verified=False,
    )
    return images, evidence
