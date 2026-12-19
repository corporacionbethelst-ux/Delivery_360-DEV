"""Check saved capture bytes and prepare offline reviews without authenticating files."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

if __package__:
    from .capture_release_evidence import MAX_BYTES, decode
    from .release import NAMESPACES, image_names
    from .release_evidence import verify
    from .rollback_plan import canonical, load_json
    from .rollback_release_review import review
else:
    from capture_release_evidence import MAX_BYTES, decode
    from release import NAMESPACES, image_names
    from release_evidence import verify
    from rollback_plan import canonical, load_json
    from rollback_release_review import review

FILES = {"run.json", "jobs.json", "artifact.json", "archive.zip"}


def read_regular(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Regular packet file required")
    with path.open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Packet file too large")
    return raw


def snapshot(directory, *, repository, revision, environment):
    image_names(repository, revision)
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Regular packet directory required")
    if {p.name for p in directory.iterdir()} != FILES | {"capture.json"}:
        raise ValueError("Complete five-file packet required")
    manifest_raw = read_regular(directory / "capture.json")
    manifest = decode(manifest_raw)
    if not isinstance(manifest, dict):
        raise ValueError("Capture object required")
    transport = manifest.get("transport")
    archive_source = manifest.get("archive_source")
    if (
        not isinstance(transport, str)
        or transport not in {"gh-api", "injected-test-reader"}
        or not isinstance(archive_source, str)
        or archive_source not in {"api-response", "supplied-file"}
        or not isinstance(manifest.get("files"), dict)
        or set(manifest["files"]) != FILES
    ):
        raise ValueError("Capture format mismatch")
    bodies = {name: read_regular(directory / name) for name in sorted(FILES)}
    hashes = {name: hashlib.sha256(raw).hexdigest() for name, raw in bodies.items()}
    if manifest["files"] != hashes:
        raise ValueError("Capture file hash mismatch")
    package = {
        field: decode(bodies[field + ".json"]) for field in ["run", "jobs", "artifact"]
    }
    with tempfile.TemporaryDirectory(prefix="delivery360-packet-") as temporary:
        archive = Path(temporary) / "archive.zip"
        archive.write_bytes(bodies["archive.zip"])
        _, evidence = verify(
            **package,
            archive=archive,
            repository=repository,
            revision=revision,
            environment=environment
        )
    expected = dict(
        schema=1,
        kind="Delivery360PublicationCapture",
        repository=repository.lower(),
        revision=revision,
        workflow_run=evidence["workflow_run"],
        run_attempt=evidence["run_attempt"],
        latest_jobs=evidence["latest_jobs"],
        historical_jobs=evidence["historical_jobs"],
        artifact_id=evidence["artifact_id"],
        artifact_digest=evidence["artifact_digest"],
        transport=transport,
        archive_source=archive_source,
        network_metadata_capture=transport == "gh-api",
        network_archive_capture=transport == "gh-api"
        and archive_source == "api-response",
        network_capture=transport == "gh-api" and archive_source == "api-response",
        saved_files_authenticity_certified=False,
        live_registry_verified=False,
        cache_exports_verified=False,
        application_deployed=False,
        database_reverted=False,
        files=hashes,
    )
    if canonical(manifest) != canonical(expected):
        raise ValueError("Capture summary mismatch")
    summary = dict(
        schema=1,
        revision=revision,
        workflow_run=evidence["workflow_run"],
        artifact_id=evidence["artifact_id"],
        artifact_digest=evidence["artifact_digest"],
        transport=transport,
        archive_source=archive_source,
        capture_manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
        files_sha256=hashes,
        packet_files_consistent=True,
        publication_evidence_consistent=True,
        saved_files_authenticity_certified=False,
        live_registry_verified=False,
        cache_exports_verified=False,
        application_deployed=False,
        database_reverted=False,
    )
    return package, bodies["archive.zip"], summary


def check_packet(directory, **identity):
    return snapshot(directory, **identity)[2]


def prepare_review(
    current_packet,
    target_packet,
    active_plan,
    *,
    repository,
    current_revision,
    target_revision,
    environment,
    host,
    git_directory
):
    current, current_archive, current_summary = snapshot(
        current_packet,
        repository=repository,
        revision=current_revision,
        environment=environment,
    )
    target, target_archive, target_summary = snapshot(
        target_packet,
        repository=repository,
        revision=target_revision,
        environment=environment,
    )
    with tempfile.TemporaryDirectory(
        prefix="delivery360-captured-review-"
    ) as temporary:
        for label, package, raw in [
            ("current", current, current_archive),
            ("target", target, target_archive),
        ]:
            path = Path(temporary) / (label + ".zip")
            path.write_bytes(raw)
            package["archive"] = path
        result = review(
            current,
            target,
            active_plan,
            repository=repository,
            current_revision=current_revision,
            target_revision=target_revision,
            environment=environment,
            host=host,
            git_directory=git_directory,
        )
    result["captured_packets"] = dict(current=current_summary, target=target_summary)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check")
    check.add_argument("--packet", required=True)
    check.add_argument("--revision", required=True)
    prepare = commands.add_parser("review")
    for name in [
        "current-packet",
        "target-packet",
        "current-revision",
        "target-revision",
        "git-directory",
        "current-plan",
        "host",
    ]:
        prepare.add_argument("--" + name, required=True)
    for command in [check, prepare]:
        command.add_argument("--repository", required=True)
        command.add_argument("--environment", required=True, choices=sorted(NAMESPACES))
        command.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        packets = (
            [args.packet]
            if args.command == "check"
            else [args.current_packet, args.target_packet]
        )
        if any(
            Path(args.output).resolve().is_relative_to(Path(packet).resolve())
            for packet in packets
        ):
            raise ValueError("Output must remain outside input packets")
        identity = dict(repository=args.repository, environment=args.environment)
        if args.command == "check":
            result = check_packet(args.packet, revision=args.revision, **identity)
        else:
            result = prepare_review(
                args.current_packet,
                args.target_packet,
                load_json(args.current_plan),
                current_revision=args.current_revision,
                target_revision=args.target_revision,
                host=args.host,
                git_directory=args.git_directory,
                **identity
            )
        with Path(args.output).open("x", encoding="utf-8") as destination:
            destination.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    except Exception:
        raise SystemExit("Captured release verification failed") from None
    print("Saved capture verified; no deployment or data rollback performed")


if __name__ == "__main__":
    main()
