"""Capture bounded GitHub publication evidence; never deploy or certify saved files."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import selectors
import subprocess
import tempfile
import time

if __package__:
    from .release import NAMESPACES, image_names, select_run
    from .release_evidence import verify
    from .rollback_plan import canonical
else:
    from release import NAMESPACES, image_names, select_run
    from release_evidence import verify
    from rollback_plan import canonical

MAX_BYTES = 1024 * 1024
MAX_STDERR_BYTES = 16 * 1024
MAX_PAGES = 5
COMMAND_TIMEOUT = 30


def command_bytes(arguments, limit=MAX_BYTES, timeout=COMMAND_TIMEOUT):
    """Drain both pipes with actual byte limits and a single monotonic deadline."""
    env = os.environ.copy()
    env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", NO_COLOR="1")
    process = subprocess.Popen(
        arguments, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env
    )
    output = [bytearray(), bytearray()]
    limits = [limit, MAX_STDERR_BYTES]
    deadline = time.monotonic() + timeout
    selector = selectors.DefaultSelector()
    try:
        selector.register(process.stdout, selectors.EVENT_READ, 0)
        selector.register(process.stderr, selectors.EVENT_READ, 1)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("GitHub command timed out")
            events = selector.select(remaining)
            if not events:
                raise ValueError("GitHub command timed out")
            for key, _ in events:
                index = key.data
                chunk = os.read(
                    key.fd, min(65536, limits[index] - len(output[index]) + 1)
                )
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                output[index].extend(chunk)
                if len(output[index]) > limits[index]:
                    raise ValueError("GitHub command output too large")
        remaining = deadline - time.monotonic()
        if remaining <= 0 or process.wait(timeout=remaining):
            raise ValueError("GitHub command failed")
        return bytes(output[0])
    finally:
        selector.close()
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        process.stdout.close()
        process.stderr.close()


def github(endpoint):
    return command_bytes(
        ["gh", "api", "--hostname", "github.com", "--method", "GET", endpoint]
    )


def decode(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError("Bounded bytes required")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON field")
            result[key] = value
        return result

    def invalid(value):
        raise ValueError("Non-finite JSON value")

    return json.loads(
        raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid
    )


def encode(value):
    body = (json.dumps(value, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if len(body) > MAX_BYTES:
        raise ValueError("Combined metadata too large")
    return body


def pages(reader, endpoint, field):
    result = []
    expected = None
    for number in range(1, MAX_PAGES + 1):
        data = decode(reader(endpoint + "&page=" + str(number)))
        if (
            not isinstance(data, dict)
            or type(data.get("total_count")) is not int
            or not 0 <= data["total_count"] <= MAX_PAGES * 100
            or not isinstance(data.get(field), list)
            or len(data[field]) > 100
        ):
            raise ValueError("Invalid API page")
        if expected is None:
            expected = data["total_count"]
        if data["total_count"] != expected:
            raise ValueError("API page count changed")
        result.extend(data[field])
        if len(result) == expected:
            return result
        if len(result) > expected or not data[field]:
            raise ValueError("Incomplete API pages")
    raise ValueError("API page limit exceeded")


def binding(run):
    if not isinstance(run, dict):
        raise ValueError("Workflow object required")
    return {
        key: run.get(key)
        for key in (
            "id",
            "run_attempt",
            "head_sha",
            "event",
            "path",
            "head_branch",
            "status",
            "conclusion",
            "head_repository",
        )
    }


def capture(
    *, repository, revision, run_id, environment, output, reader=None, archive=None
):
    image_names(repository, revision)
    if type(run_id) is not int or run_id <= 0 or environment not in NAMESPACES:
        raise ValueError("Publication identity required")
    output = Path(output)
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError("New output directory required")
    supplied = archive is not None
    supplied_bytes = None
    if supplied:
        archive = Path(archive)
        if archive.is_symlink() or not archive.is_file():
            raise ValueError("Regular supplied archive required")
        with archive.open("rb") as source:
            supplied_bytes = source.read(MAX_BYTES + 1)
        if len(supplied_bytes) > MAX_BYTES:
            raise ValueError("Bounded supplied archive required")
    transport = "gh-api" if reader is None else "injected-test-reader"
    reader = github if reader is None else reader
    root = "repos/" + repository + "/actions/"
    run_endpoint = root + "runs/" + str(run_id)
    raw_run = reader(run_endpoint)
    run = decode(raw_run)
    if (
        not isinstance(run, dict)
        or type(run.get("id")) is not int
        or run["id"] != run_id
        or type(run.get("run_attempt")) is not int
        or run["run_attempt"] <= 0
        or select_run({"workflow_runs": [run]}, repository, revision, environment)
        != run_id
    ):
        raise ValueError("Workflow run mismatch")
    jobs = pages(reader, run_endpoint + "/jobs?filter=all&per_page=100", "jobs")
    artifacts = pages(
        reader,
        run_endpoint + "/artifacts?name=release-images&per_page=100",
        "artifacts",
    )
    if any(
        not isinstance(row, dict) or row.get("name") != "release-images"
        for row in artifacts
    ):
        raise ValueError("Unexpected artifact page")
    active = [row for row in artifacts if row.get("expired") is False]
    if len(active) != 1 or type(active[0].get("id")) is not int or active[0]["id"] <= 0:
        raise ValueError("Unique current release artifact required")
    artifact = active[0]
    raw_archive = (
        supplied_bytes
        if supplied
        else reader(root + "artifacts/" + str(artifact["id"]) + "/zip")
    )
    if not isinstance(raw_archive, bytes) or len(raw_archive) > MAX_BYTES:
        raise ValueError("Bounded archive required")
    final_run = decode(reader(run_endpoint))
    if canonical(binding(run)) != canonical(binding(final_run)):
        raise ValueError("Workflow changed during capture")
    bodies = {
        "run.json": raw_run,
        "jobs.json": encode(dict(total_count=len(jobs), jobs=jobs)),
        "artifact.json": encode(artifact),
        "archive.zip": raw_archive,
    }
    with tempfile.TemporaryDirectory(
        prefix=".delivery360-capture-", dir=output.parent
    ) as temporary:
        archive = Path(temporary) / "archive.zip"
        archive.write_bytes(raw_archive)
        _, evidence = verify(
            run,
            dict(total_count=len(jobs), jobs=jobs),
            artifact,
            archive,
            repository=repository,
            revision=revision,
            environment=environment,
        )
    report = dict(
        schema=1,
        kind="Delivery360PublicationCapture",
        repository=repository.lower(),
        revision=revision,
        workflow_run=run_id,
        run_attempt=evidence["run_attempt"],
        latest_jobs=evidence["latest_jobs"],
        historical_jobs=evidence["historical_jobs"],
        artifact_id=artifact["id"],
        artifact_digest=artifact["digest"],
        transport=transport,
        archive_source="supplied-file" if supplied else "api-response",
        network_metadata_capture=transport == "gh-api",
        network_archive_capture=transport == "gh-api" and not supplied,
        network_capture=transport == "gh-api" and not supplied,
        saved_files_authenticity_certified=False,
        live_registry_verified=False,
        cache_exports_verified=False,
        application_deployed=False,
        database_reverted=False,
        files={name: hashlib.sha256(body).hexdigest() for name, body in bodies.items()},
    )
    # Validation completes first. Existing directories/files are never overwritten.
    # On a disk failure, an incomplete new directory may remain without capture.json.
    output.mkdir(mode=0o700)
    for name, body in bodies.items():
        with (output / name).open("xb") as destination:
            destination.write(body)
    with (output / "capture.json").open("xb") as destination:
        destination.write(encode(report))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--run-id", required=True, type=int)
    parser.add_argument("--environment", required=True, choices=sorted(NAMESPACES))
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--archive",
        help="Explicit original ZIP when direct binary download is unavailable",
    )
    args = parser.parse_args(argv)
    try:
        capture(**vars(args))
    except Exception:
        raise SystemExit("Publication evidence capture failed") from None
    print("Publication evidence captured; no deployment or data rollback performed")


if __name__ == "__main__":
    main()
