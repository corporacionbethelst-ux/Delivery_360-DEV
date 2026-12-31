"""Supplemental memory observations; no capacity forecast or production approval."""
import argparse
from fractions import Fraction
from pathlib import Path
import re

if __package__:
    from . import capacity_resources as resources, report_io
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts import capacity_resources as resources, report_io

ERROR = "Capacity memory review rejected; private details omitted."


def review(data, revision, image, *, window, memory_reference_percent=80):
    if type(memory_reference_percent) is not int or not 1 <= memory_reference_percent <= 99:
        raise ValueError(ERROR)
    if not isinstance(image, str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError(ERROR)
    original = resources.review(data, revision, image, window=window)
    samples = data["samples"]
    if any(type(value) is not int for sample in samples for value in sample["database"].values()):
        raise ValueError(ERROR)
    for previous, current in zip(samples, samples[1:]):
        if any(current["database"][k] < previous["database"][k] for k in resources.COUNTERS):
            raise ValueError(ERROR)
        if current["driver"]["cpu_seconds"] < previous["driver"]["cpu_seconds"]:
            raise ValueError(ERROR)
    result = {}
    for service in resources.SERVICES:
        rows = [sample["containers"][service] for sample in samples]
        for field in ("memory_bytes","memory_limit_bytes"):
            if any(type(row[field]) is not int for row in rows):
                raise ValueError(ERROR)
        limits = {row["memory_limit_bytes"] for row in rows}
        valid = [row for row in rows if row["memory_limit_bytes"] > 0]
        unknown = len(valid) != len(rows)
        worst = max(valid, key=lambda row: Fraction(row["memory_bytes"],row["memory_limit_bytes"])) if valid else None
        exceeded = any(
            100*row["memory_bytes"] >= memory_reference_percent*row["memory_limit_bytes"]
            for row in valid
        )
        state = "review_threshold_exceeded" if exceeded else (
            "unknown" if unknown or len(limits) != 1 else "below_advisory_threshold"
        )
        result[service] = {
            "cpu_peak_percent_one_core_equals_100":max(row["cpu_percent"] for row in rows),
            "cpu_headroom_verified":False,
            "memory_peak_bytes":max(row["memory_bytes"] for row in rows),
            "memory_last_minus_first_bytes":rows[-1]["memory_bytes"]-rows[0]["memory_bytes"],
            "memory_reported_limit_stable":len(limits)==1,
            "memory_reported_limit_unknown":unknown,
            "memory_worst_percent":round(100*worst["memory_bytes"]/worst["memory_limit_bytes"],3) if worst else None,
            "memory_state":state,
        }
    return {
        "schema":1, "scope":"local_capacity_memory_advisory",
        "source_revision":revision, "api_image_id":image,
        "window":window, "samples":len(samples),
        "observed_seconds":original["observed_seconds"],
        "first_offset_seconds":samples[0]["elapsed_seconds"],
        "observed_span_seconds":samples[-1]["elapsed_seconds"]-samples[0]["elapsed_seconds"],
        "memory_reference_percent":memory_reference_percent,
        "threshold_basis":"engineering_advisory_not_business_approval",
        "memory_limit_basis":"docker_reported_cgroup_or_host_limit",
        "containers":result,
        "maximum_observed_database_connections":original["maximum_database_connections"],
        "database_capacity_verified":False, "memory_growth_proves_leak":False,
        "includes_profiler_overhead":True, "authenticity_verified":False,
        "production_capacity_verified":False, "changes_readiness":False,
    }


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("--expected-revision",required=True)
    parser.add_argument("--expected-image",required=True)
    parser.add_argument("--expected-report-sha256")
    parser.add_argument("--window",required=True,choices=(
        "driver_startup_through_cleanup","driver_startup_through_measurement",
    ))
    parser.add_argument("--memory-reference-percent",type=int,default=80)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    try:
        data,digest=report_io.read_report(args.file,expected_digest=args.expected_report_sha256)
        result=review(data,args.expected_revision,args.expected_image,window=args.window,
                      memory_reference_percent=args.memory_reference_percent)
        result["source_sha256"]=digest
        report_io.write_report(args.output,result)
    except (OSError,ValueError,KeyError,TypeError,OverflowError,RecursionError):
        parser.exit(1,ERROR+"\n")
    print("Memory observations reviewed; hardware margin and production acceptance remain pending.")


if __name__=="__main__":
    main()
