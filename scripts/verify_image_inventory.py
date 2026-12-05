"""Compare a captured runtime image inventory with the reviewed package lock."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import runtime_lock


def verify(data, profile, root=runtime_lock.ROOT, expected_platform=None):
    if not isinstance(data, dict) or set(data) != {
        "schema",
        "profile",
        "python",
        "platform",
        "lock_sha256",
        "packages",
        "bootstrap",
    }:
        raise ValueError("Invalid image inventory schema")
    if data["schema"] != 1 or data["profile"] != profile:
        raise ValueError("Image inventory profile mismatch")
    lock = runtime_lock.verify(root)
    expected = lock["profiles"][profile]
    if (
        data["lock_sha256"] != expected["sha256"]
        or data["packages"] != expected["packages"]
    ):
        raise ValueError("Image inventory differs from the audited runtime lock")
    if data["platform"] not in lock["platforms"] or data["python"] != lock["python"]:
        raise ValueError("Unsupported image runtime platform")
    if expected_platform is not None and data["platform"] != expected_platform:
        raise ValueError("Image architecture does not match the requested platform")
    if (
        not isinstance(data["bootstrap"], dict)
        or set(data["bootstrap"]) - runtime_lock.BOOTSTRAP
    ):
        raise ValueError("Unexpected image bootstrap packages")
    return {
        "profile": profile,
        "packages": len(data["packages"]),
        "platform": data["platform"],
        "lock_verified": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile", choices=sorted(runtime_lock.PROFILES), required=True
    )
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--platform", choices=("linux-x86_64", "linux-aarch64"))
    args = parser.parse_args()
    print(
        json.dumps(
            verify(
                json.loads(args.inventory.read_text()),
                args.profile,
                expected_platform=args.platform,
            ),
            sort_keys=True,
        )
    )
