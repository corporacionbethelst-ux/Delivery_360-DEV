"""Review an existing fifty-rider lab report against explicit local objectives, offline."""

import argparse
import json
import math
import os
from pathlib import Path
import re

if __package__:
    from . import local_rider_mixed as mixed
    from .report_io import read_report, write_report, duplicate_pairs
else:
    import local_rider_mixed as mixed
    from report_io import read_report, write_report, duplicate_pairs


def require(condition):
    if not condition:
        raise ValueError("Capacity report or local objectives rejected")


def integer(value, low, high):
    require(type(value) is int and low <= value <= high)
    return value


def finite(value):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0)
    return value


def review(
    data, expected_image, minimum_duration, maximum_p95, *, duration_limit_seconds=300
):
    require(
        isinstance(expected_image, str)
        and re.fullmatch(r"sha256:[a-f0-9]{64}", expected_image)
    )
    integer(duration_limit_seconds, 300, 3600)
    integer(minimum_duration, 30, 3600)
    integer(maximum_p95, 1, 60000)
    require(
        type(data) is dict
        and type(data.get("version")) is int
        and data.get("version") == 1
        and data.get("scope") == "local_fifty_rider_gps_and_owned_reads"
    )
    require(data.get("api_image_id") == expected_image and data.get("passed") is True)
    require(
        data.get("production_capacity_verified") is False
        and data.get("business_slo_verified") is False
    )
    for key in [
        "documents_removed",
        "fixtures_removed",
        "original_data_unchanged",
        "original_uploads_unchanged",
    ]:
        require(data.get(key) is True)
    require(
        type(data["protected_snapshots"]["before"]) is dict
        and bool(data["protected_snapshots"]["before"])
    )
    require(sorted(data["protected_snapshots"]["before"]) == data["protected_tables"])
    require(
        data["protected_snapshots"]["before"] == data["protected_snapshots"]["after"]
    )
    require(
        type(data["uploads"]["before"]) is dict
        and data["uploads"]["before"].get("documents", {}).get("kind") == "directory"
    )
    require(data["uploads"]["before"] == data["uploads"]["after"])
    require(
        data["document_eligibility"]
        == dict(approved_documents=200, physical_files=200, eligible_riders=50)
    )
    for key in ["approved_documents", "physical_files", "eligible_riders"]:
        integer(data["document_eligibility"][key], 1, 100000)
    for key in ["completed_rounds", "expected_rounds"]:
        integer(data[key], 1, 10000)
    foreign = data["foreign_order_checks"]
    integer(foreign["requests"], 1, 100000)
    require(
        type(foreign["statuses"]) is list
        and all(type(status) is int for status in foreign["statuses"])
    )
    workload = data["workload"]
    duration = integer(workload["duration_seconds"], 30, duration_limit_seconds)
    interval = integer(workload["interval_seconds"], 15, 30)
    require(
        duration % interval == 0
        and type(workload["riders"]) is int
        and workload["riders"] == 50
    )
    require(
        workload["endpoints"] == list(mixed.ENDPOINTS)
        and workload["gps_writes"] is True
        and workload["representative_production_data"] is False
    )
    for key in ["expected_rounds", "expected_requests"]:
        integer(workload[key], 1, 1000000)
    expected = duration // interval + 1
    rounds = data["rounds"]
    require(
        type(rounds) is list
        and len(rounds) == expected
        and data["completed_rounds"] == data["expected_rounds"] == expected
    )
    require(
        workload["expected_requests"] == 150 * expected
        and workload["expected_rounds"] == expected
    )
    require(
        data["foreign_order_checks"]
        == dict(requests=50, statuses=[403] * 50, all_denied=True)
        and data["foreign_order_checks"]["all_denied"] is True
    )
    require(data["measurement_error"] is None)
    maximums = dict.fromkeys(mixed.ENDPOINTS, 0)
    previous = None
    for index, row in enumerate(rounds):
        require(type(row["index"]) is int and row["index"] == index)
        start = finite(row["started_offset_seconds"])
        end = finite(row["completed_offset_seconds"])
        require(
            end >= start
            and end - start <= interval
            and (index != 0 or start < interval)
        )
        if previous is not None:
            require(start + 0.000002 >= previous + interval)
        previous = start
        samples = row["samples"]
        require(type(samples) is list and len(samples) == 150)
        identities = []
        for sample in samples:
            require(
                type(sample) is dict
                and set(sample)
                == {"endpoint", "slot", "status", "error", "milliseconds"}
            )
            require(sample["endpoint"] in mixed.ENDPOINTS)
            integer(sample["slot"], 0, 49)
            require(
                type(sample["status"]) is int
                and sample["status"] == 200
                and sample["error"] is None
            )
            finite(sample["milliseconds"])
            identities.append((sample["slot"], sample["endpoint"]))
        require(
            set(identities)
            == {(slot, endpoint) for slot in range(50) for endpoint in mixed.ENDPOINTS}
        )
        for endpoint in mixed.ENDPOINTS:
            values = sorted(
                s["milliseconds"] for s in samples if s["endpoint"] == endpoint
            )
            maximums[endpoint] = max(
                maximums[endpoint], values[math.ceil(len(values) * 0.95) - 1]
            )
    elapsed = finite(data["measured_elapsed_seconds"])
    require(
        duration <= elapsed < duration + interval
        and elapsed + 0.000002 >= rounds[-1]["completed_offset_seconds"]
    )
    violations = []
    if duration < minimum_duration:
        violations.append("duration_shorter_than_local_goal")
    violations.extend(
        "p95_exceeded:" + key for key, value in maximums.items() if value > maximum_p95
    )
    return dict(
        schema=1,
        scope="local_capacity_objective_review",
        api_image_id=expected_image,
        observed_riders=50,
        observed_rounds=expected,
        observed_requests=150 * expected,
        observed_duration_seconds=duration,
        observed_elapsed_seconds=elapsed,
        max_round_p95_ms=maximums,
        minimum_duration_seconds=minimum_duration,
        maximum_p95_ms=maximum_p95,
        local_objectives_met=not violations,
        violations=violations,
        authenticity_verified=False,
        business_slo_verified=False,
        production_capacity_verified=False,
        changes_readiness=False,
    )


def pairs(items):
    return duplicate_pairs(items)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("--expected-image", required=True)
    p.add_argument("--minimum-duration-seconds", type=int, required=True)
    p.add_argument("--maximum-p95-ms", type=int, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--expected-report-sha256")
    a = p.parse_args()
    try:
        data, digest = read_report(a.report, expected_digest=a.expected_report_sha256)
        result = review(
            data, a.expected_image, a.minimum_duration_seconds, a.maximum_p95_ms
        )
        if a.expected_report_sha256 is not None:
            result["input_sha256"] = digest
        write_report(a.output, result)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        raise SystemExit(
            "Capacity review rejected; private payload omitted. Use the original complete lab report and a new output file."
        ) from None
    if not result["local_objectives_met"]:
        raise SystemExit(
            "Local objectives not met; review preserved. Production remains unverified."
        )
    print(
        "Explicit local objectives met; production capacity and business SLO remain unverified."
    )


if __name__ == "__main__":
    main()
