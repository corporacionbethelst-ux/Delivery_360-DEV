"""Review an offline SDK image contract without activating or contacting providers."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.check_notification_runtime import BASE_CHECKS, PROVIDER_CHECKS


def verify(data, expected, platform):
    if not isinstance(data, dict) or set(data) != {
        "schema", "runtime", "offline_contract", "external_delivery_verified",
        "network_calls", "checks", "python", "platform",
    }:
        raise ValueError("Invalid offline provider contract")
    checks = BASE_CHECKS if expected == "base" else PROVIDER_CHECKS
    if (
        expected not in ("base", "providers")
        or platform not in ("linux-x86_64", "linux-aarch64")
        or type(data["schema"]) is not int or data["schema"] != 1
        or data["runtime"] != expected or data["offline_contract"] != "passed"
        or data["external_delivery_verified"] is not False
        or type(data["network_calls"]) is not int or data["network_calls"] != 0
        or data["python"] != "3.11" or data["platform"] != platform
        or not isinstance(data["checks"], list) or data["checks"] != list(checks)
    ):
        raise ValueError("Offline provider contract mismatch")
    return {
        "runtime": expected, "platform": platform, "checks": len(checks),
        "offline_contract": "passed", "external_delivery_verified": False,
    }


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate contract field")
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", choices=("base", "providers"), required=True)
    parser.add_argument("--platform", choices=("linux-x86_64", "linux-aarch64"), required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.report.stat().st_size > 32768:
            raise ValueError("Oversized report")
        result = verify(json.loads(args.report.read_text(encoding="utf-8"), object_pairs_hook=_object), args.expected, args.platform)
    except Exception:
        print("Offline provider contract review failed; private details omitted.", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
