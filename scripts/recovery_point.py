"""Conservative local backup age, not lost transactions or production RPO."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import math
from pathlib import Path
import time

ERROR = "Backup point review rejected; private content omitted."


def require(condition):
    if not condition:
        raise ValueError(ERROR)


def utc(value):
    require(type(value) is str)
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(stamp.tzinfo is not None and stamp.utcoffset().total_seconds() == 0)
    return stamp


def seconds(delta):
    return Decimal(delta.days * 86400 + delta.seconds) + Decimal(delta.microseconds) / 1000000


def objective(value):
    require(type(value) is int and 1 <= value <= 2592000)
    return value


def validate_capture(data):
    require(type(data) is dict and set(data) == {
        "schema", "scope", "started_at_utc", "completed_at_utc", "elapsed_seconds"
    })
    require(type(data["schema"]) is int and data["schema"] == 1)
    require(data["scope"] == "local_offline_backup_capture")
    start, end = utc(data["started_at_utc"]), utc(data["completed_at_utc"])
    elapsed = data["elapsed_seconds"]
    require(type(elapsed) in (int, float) and math.isfinite(elapsed) and elapsed >= 0)
    require(end >= start and abs(seconds(end - start) - Decimal(str(elapsed))) <= 1)
    return start, end


class CaptureClock:
    def __init__(self, *, clock=time.monotonic, now=lambda: datetime.now(timezone.utc)):
        self.clock, self.now = clock, now
        self.started_at = now().isoformat()
        self.started = self.read()
        self.finished = False

    def read(self):
        value = self.clock()
        require(type(value) in (int, float) and math.isfinite(value))
        return value

    def finish(self):
        require(not self.finished)
        self.finished = True
        elapsed = self.read() - self.started
        require(elapsed >= 0)
        data = dict(
            schema=1, scope="local_offline_backup_capture",
            started_at_utc=self.started_at, completed_at_utc=self.now().isoformat(),
            elapsed_seconds=round(elapsed, 6),
        )
        validate_capture(data)
        return data


def review_point(manifest, reference_utc, maximum_age_seconds=None):
    if maximum_age_seconds is not None:
        objective(maximum_age_seconds)
    require(type(manifest) is dict)
    reference = utc(reference_utc)
    result = dict(
        schema=1, scope="local_backup_point_review",
        reference_at_utc=reference.isoformat(), maximum_age_seconds=maximum_age_seconds,
        capture_available="capture_window" in manifest,
        age_upper_bound_seconds=None, local_age_objective_met=None,
        age_basis="start_of_offline_capture_not_file_mtime",
        transaction_loss_measured=False, backup_schedule_verified=False,
        offsite_copy_verified=False, authenticity_verified=False,
        production_rpo_verified=False, production_rto_verified=False, changes_readiness=False,
    )
    if result["capture_available"]:
        start, end = validate_capture(manifest["capture_window"])
        require(reference >= end)
        age = seconds(reference - start)
        result["age_upper_bound_seconds"] = str(age)
        if maximum_age_seconds is not None:
            result["local_age_objective_met"] = age <= maximum_age_seconds
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument("--reference-utc", required=True)
    parser.add_argument("--maximum-age-seconds", type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if __package__:
            from .recovery_bundle import read_bundle
            from .report_io import write_report
        else:
            from recovery_bundle import read_bundle
            from report_io import write_report
        bundle = read_bundle(args.backup)
        require(bundle.manifest_sha256 == args.expected_manifest_sha256)
        result = review_point(bundle.manifest, args.reference_utc, args.maximum_age_seconds)
        result["manifest_sha256"] = bundle.manifest_sha256
        result["backup_sha256"] = {k: v["sha256"] for k, v in bundle.manifest["files"].items()}
        write_report(args.output, result)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        parser.exit(1, ERROR + "\n")
    if args.maximum_age_seconds is not None and result["local_age_objective_met"] is not True:
        parser.exit(2, "Local backup age goal unverified or exceeded; review preserved.\n")
    print("Local backup age reviewed; transaction loss and production RPO remain unverified.")


if __name__ == "__main__":
    main()
