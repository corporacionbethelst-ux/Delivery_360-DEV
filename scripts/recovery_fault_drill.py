"""Reject corrupt backup copies without mutating the original or invoking Docker."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile

if __package__:
    from .recovery_bundle import read_bundle
else:
    from recovery_bundle import read_bundle

CASES = (
    "database_bytes_changed", "uploads_bytes_changed", "duplicate_manifest_key",
    "declared_size_changed", "database_symlink", "database_fifo",
    "truncated_archive_with_recomputed_hash",
)
ERROR = "Backup fault rehearsal rejected; private content omitted."


def exercise(path, *, temporary_parent=None):
    original = read_bundle(path)
    manifest = original.manifest
    outcomes = {}
    for case in CASES:
        with tempfile.TemporaryDirectory(prefix="delivery360-backup-fault-",
                                         dir=temporary_parent) as directory:
            target = Path(directory) / manifest["backup_id"]
            target.mkdir(mode=0o700)
            data = copy.deepcopy(manifest)
            payloads = {"database.dump": original.database, "uploads.tar.gz": original.uploads}
            if case == "database_bytes_changed":
                payloads["database.dump"] += b"\0"
            elif case == "uploads_bytes_changed":
                payloads["uploads.tar.gz"] += b"invalid"
            elif case == "declared_size_changed":
                data["files"]["database.dump"]["bytes"] = len(original.database) + 1
            elif case == "truncated_archive_with_recomputed_hash":
                raw = original.uploads[:max(1, len(original.uploads) // 2)]
                payloads["uploads.tar.gz"] = raw
                data["files"]["uploads.tar.gz"] = {
                    "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)
                }
            for name, raw in payloads.items():
                descriptor = os.open(target / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(raw)
            text = json.dumps(data)
            if case == "duplicate_manifest_key":
                text = '{"version": 1,' + text[1:]
            (target / "manifest.json").write_text(text)
            (target / "manifest.json").chmod(0o600)
            if case in ("database_symlink", "database_fifo"):
                (target / "database.dump").unlink()
                if case == "database_symlink":
                    other = Path(directory) / "outside.dump"
                    other.write_bytes(original.database)
                    other.chmod(0o600)
                    (target / "database.dump").symlink_to(other)
                else:
                    os.mkfifo(target / "database.dump", mode=0o600)
            try:
                read_bundle(target)
            except ValueError:
                outcomes[case] = "rejected"
            else:
                raise ValueError(ERROR)
    after = read_bundle(path)
    if (after.manifest_sha256 != original.manifest_sha256
            or after.database != original.database or after.uploads != original.uploads):
        raise ValueError(ERROR)
    return dict(
        schema=1, scope="local_backup_copy_fault_rehearsal", cases=outcomes,
        manifest_sha256=original.manifest_sha256,
        source_bytes_unchanged=True, docker_invoked=False,
        corrupt_copies_only=True, production_recovery_verified=False, changes_readiness=False,
    )
