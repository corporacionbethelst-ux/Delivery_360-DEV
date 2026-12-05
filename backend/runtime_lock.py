"""Validate hashed runtime locks and compare the installed image inventory."""

import argparse
import hashlib
from importlib import metadata
import json
from pathlib import Path
import platform
import re
import sys

ROOT = Path(__file__).resolve().parent
PROFILES = {"base", "providers"}
BOOTSTRAP = {"pip", "setuptools", "wheel"}


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def text_digest(path):
    """Hash UTF-8 text with LF newlines, including Windows Git checkouts."""
    return hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def lock_packages(text):
    packages = {}
    for line in text.replace("\\\n", " ").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9.!+_-]+)", fields[0])
        if not match or len(fields) < 2:
            raise ValueError("Every runtime requirement must have a version and hashes")
        if any(not re.fullmatch(r"--hash=sha256:[0-9a-f]{64}", f) for f in fields[1:]):
            raise ValueError("Unsupported lock directive or hash")
        name = canonical(match[1])
        if name in packages:
            raise ValueError("Duplicate runtime requirement")
        packages[name] = match[2]
    if not packages:
        raise ValueError("Empty runtime lock")
    return packages


def verify(root=ROOT):
    data = json.loads((root / "locks/manifest.json").read_text())
    if (
        data.get("schema") != 1
        or data.get("python") != "3.11"
        or data.get("text_encoding") != "utf-8-lf"
    ):
        raise ValueError("Unsupported runtime lock schema or Python")
    if set(data.get("platforms", [])) != {"linux-x86_64", "linux-aarch64"}:
        raise ValueError("Unsupported runtime platforms")
    expected_inputs = {"requirements.txt", "requirements-notifications.txt"}
    if (
        set(data.get("inputs", {})) != expected_inputs
        or set(data.get("profiles", {})) != PROFILES
    ):
        raise ValueError("Incomplete runtime lock manifest")
    for name, digest in data["inputs"].items():
        if text_digest(root / name) != digest:
            raise ValueError("Runtime input changed without regenerating locks")
    for name, record in data["profiles"].items():
        if (
            record.get("lock") != f"locks/{name}.txt"
            or record.get("constraints") != f"locks/{name}.constraints.txt"
        ):
            raise ValueError("Unexpected runtime lock path")
        path = root / record["lock"]
        constraints = root / record["constraints"]
        if text_digest(path) != record["sha256"]:
            raise ValueError("Runtime lock digest mismatch")
        if text_digest(constraints) != record["constraints_sha256"]:
            raise ValueError("Runtime constraints digest mismatch")
        packages = lock_packages(path.read_text())
        if packages != record["packages"]:
            raise ValueError("Runtime inventory differs from hashed requirements")
        expected = "".join(
            f"{key}=={value}\n" for key, value in sorted(packages.items())
        )
        if constraints.read_text() != expected:
            raise ValueError("Runtime constraints differ from lock")
    base = data["profiles"]["base"]["packages"]
    providers = data["profiles"]["providers"]["packages"]
    if any(providers.get(name) != version for name, version in base.items()):
        raise ValueError("Provider profile changes the base runtime")
    return data


def inventory(profile, *, root=ROOT, installed=None, target=None, python=None):
    if profile not in PROFILES:
        raise ValueError("Unknown runtime profile")
    data = verify(root)
    target = target or f"{sys.platform}-{platform.machine()}"
    python = python or f"{sys.version_info.major}.{sys.version_info.minor}"
    if target not in data["platforms"] or python != data["python"]:
        raise ValueError("Installed inventory requires supported Linux/Python runtime")
    if installed is None:
        installed = {}
        for dist in metadata.distributions():
            name = canonical(dist.metadata["Name"])
            if name in installed:
                raise ValueError("Duplicate installed distribution")
            installed[name] = dist.version
    installed = {canonical(name): version for name, version in installed.items()}
    expected = data["profiles"][profile]["packages"]
    runtime = {
        name: version for name, version in installed.items() if name not in BOOTSTRAP
    }
    if runtime != expected:
        raise ValueError("Installed runtime differs from locked package inventory")
    return {
        "schema": 1,
        "profile": profile,
        "python": python,
        "platform": target,
        "lock_sha256": data["profiles"][profile]["sha256"],
        "packages": runtime,
        "bootstrap": {
            name: version for name, version in installed.items() if name in BOOTSTRAP
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=sorted(PROFILES))
    parser.add_argument("--installed", action="store_true")
    args = parser.parse_args()
    if args.installed:
        if not args.profile:
            parser.error("--profile is required with --installed")
        result = inventory(args.profile)
    else:
        result = {"schema": 1, "verified_profiles": sorted(verify()["profiles"])}
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
