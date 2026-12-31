"""Bounded, descriptor-based validation of local backup bytes before restore."""
from dataclasses import dataclass
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tarfile
import zlib

if __package__:
    from .report_io import duplicate_pairs, finite_float, reject_constant
    from .recovery_point import validate_capture
else:
    from report_io import duplicate_pairs, finite_float, reject_constant
    from recovery_point import validate_capture

LIMIT = 256 * 1024 * 1024
MANIFEST_LIMIT = 2 * 1024 * 1024
ERROR = "Backup validation rejected; private content omitted."
FILES = ("manifest.json", "database.dump", "uploads.tar.gz")


@dataclass(frozen=True)
class Bundle:
    manifest: dict
    database: bytes
    uploads: bytes
    manifest_sha256: str


def require(condition):
    if not condition:
        raise ValueError(ERROR)


def sha(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def archive_manifest(data):
    try:
        require(type(data) is bytes and len(data) <= LIMIT)
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            expanded = stream.read(LIMIT + 1)
        require(len(expanded) <= LIMIT)
        result = {}
        total = 0
        with tarfile.open(fileobj=io.BytesIO(expanded), mode="r:") as archive:
            for member in archive:
                path = PurePosixPath(member.name)
                require(not path.is_absolute() and ".." not in path.parts)
                require("\\" not in member.name and not any(ord(c) < 32 for c in member.name))
                require(member.isdir() or member.isfile())
                require(not member.issparse() and not member.issym() and not member.islnk())
                name = str(path)
                require(name not in result and len(result) < 10000)
                require(not member.mode & 0o7000 and member.uid == member.gid == 10001)
                require(0 <= member.size <= 32 * 1024 * 1024)
                require(not member.isdir() or member.size == 0)
                total += member.size
                require(total <= LIMIT)
                digest = None
                if member.isfile():
                    source = archive.extractfile(member)
                    require(source is not None)
                    with source:
                        raw = source.read(member.size + 1)
                    require(len(raw) == member.size)
                    digest = hashlib.sha256(raw).hexdigest()
                result[name] = dict(
                    kind="file" if member.isfile() else "directory",
                    mode=member.mode, uid=member.uid, gid=member.gid,
                    size=member.size, sha256=digest,
                )
        for name, item in result.items():
            if name == ".":
                require(item["kind"] == "directory")
            for parent in PurePosixPath(name).parents:
                require(str(parent) not in result or result[str(parent)]["kind"] == "directory")
        return result
    except (OSError, ValueError, EOFError, tarfile.TarError, zlib.error, OverflowError):
        raise ValueError(ERROR) from None


def directory_fd(path):
    """Walk each component without following directory symlinks."""
    path = Path(path).absolute()
    require(".." not in path.parts)
    descriptor = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, info.st_nlink)


def bounded_file(directory, name, limit):
    descriptor = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW,
                         dir_fd=directory)
    try:
        before = os.fstat(descriptor)
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1)
        require(0 <= before.st_size <= limit)
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(limit + 1)
        require(len(raw) == before.st_size and len(raw) <= limit)
        require(identity(before) == identity(os.fstat(descriptor)))
        return raw, identity(before)
    finally:
        os.close(descriptor)


def validate_manifest(manifest, backup_id):
    require(type(manifest) is dict)
    require({"version", "backup_id", "source_instance", "files", "uploads",
             "migration_head", "tables", "consistency"} <= set(manifest))
    require(manifest["consistency"] == "offline_local_lab_checked_before_and_after")
    require(type(manifest.get("version")) is int and manifest["version"] == 1)
    require(manifest.get("backup_id") == backup_id)
    require(type(manifest.get("source_instance")) is str
            and re.fullmatch(r"[a-f0-9]{16}", manifest["source_instance"]) is not None)
    require(type(manifest.get("files")) is dict
            and set(manifest["files"]) == set(FILES[1:]))
    for entry in manifest["files"].values():
        require(type(entry) is dict and sha(entry.get("sha256")))
        require(set(entry) <= {"sha256", "bytes"})
        if "bytes" in entry:
            require(type(entry["bytes"]) is int and 0 <= entry["bytes"] <= LIMIT)
    require(type(manifest.get("uploads")) is dict)
    for entry in manifest["uploads"].values():
        require(type(entry) is dict and set(entry) == {"kind", "mode", "uid", "gid", "size", "sha256"})
        require(entry["kind"] in ("file", "directory"))
        for field in ("mode", "uid", "gid", "size"):
            require(type(entry[field]) is int)
        require(sha(entry["sha256"]) if entry["kind"] == "file" else entry["sha256"] is None)
    if "migration_head" in manifest:
        require(type(manifest["migration_head"]) is str
                and re.fullmatch(r"[a-zA-Z0-9_]+", manifest["migration_head"]) is not None)
    if "tables" in manifest:
        require(type(manifest["tables"]) is dict and 0 < len(manifest["tables"]) <= 100000)
        for name, item in manifest["tables"].items():
            require(re.fullmatch(r"[a-z_0-9]+", name) is not None)
            require(type(item) is dict and set(item) == {"rows", "sha256"})
            require(type(item["rows"]) is int and 0 <= item["rows"] <= 1000000000 and sha(item["sha256"]))
    if "capture_window" in manifest:
        validate_capture(manifest["capture_window"])


def read_bundle(path):
    """Return the exact validated bytes, so restore never reopens their paths."""
    descriptor = None
    try:
        path = Path(path)
        require(re.fullmatch(r"[a-f0-9]{12}", path.name) is not None)
        descriptor = directory_fd(path)
        before = identity(os.fstat(descriptor))
        data, identities = {}, {}
        for name in FILES:
            data[name], identities[name] = bounded_file(
                descriptor, name, MANIFEST_LIMIT if name == FILES[0] else LIMIT
            )
        manifest = json.loads(
            data[FILES[0]].decode("utf-8"), object_pairs_hook=duplicate_pairs,
            parse_float=finite_float, parse_constant=reject_constant,
        )
        validate_manifest(manifest, path.name)
        for name in FILES[1:]:
            entry = manifest["files"][name]
            require(hashlib.sha256(data[name]).hexdigest() == entry["sha256"])
            require("bytes" not in entry or entry["bytes"] == len(data[name]))
        require(data["database.dump"].startswith(b"PGDMP"))
        require(archive_manifest(data["uploads.tar.gz"]) == manifest["uploads"])
        for name in FILES:
            require(identity(os.stat(name, dir_fd=descriptor, follow_symlinks=False)) == identities[name])
        require(identity(os.fstat(descriptor)) == before)
        return Bundle(manifest, data["database.dump"], data["uploads.tar.gz"],
                      "sha256:" + hashlib.sha256(data["manifest.json"]).hexdigest())
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        raise ValueError(ERROR) from None
    finally:
        if descriptor is not None:
            os.close(descriptor)


def load_bundle(path):
    """Keep version-1 callers compatible, including backups without timestamps."""
    return read_bundle(path).manifest
