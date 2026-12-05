"""Bounded exploratory reads on the owned local lab; not a user capacity test."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time

if __package__:
    from . import local_read_benchmark as bench
else:
    import local_read_benchmark as bench


def validate_options(workers, max_p95_ms):
    if type(workers) is not int or not 2 <= workers <= 50:
        raise ValueError("Usa entre 2 y 50 lectores del laboratorio")
    bench.validate_options(3, 2, "operational-pages", max_p95_ms)


def stage(client, workers, count, names=None):
    names = list(bench.PAGE_PATHS) if names is None else list(names)
    active = peak = 0
    lock = threading.Lock()

    def sample(name):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            return client.sample(name)
        finally:
            with lock:
                active -= 1

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        samples = list(executor.map(sample, [names[i % len(names)] for i in range(count)]))
    elapsed = time.perf_counter() - start
    return {
        "configured_workers": workers,
        "observed_peak_client_calls": peak,
        **bench.summarize(samples, elapsed),
        "endpoints": {
            name: bench.summarize(
                [s for s in samples if s["endpoint"] == name], elapsed
            )
            for name in names
        },
        "samples": samples,
    }


def run(tool, workers=50, max_p95_ms=None):
    validate_options(workers, max_p95_ms)
    image = bench.verify_target(tool)
    client = bench.authenticated_client(tool)
    before = bench.snapshot(tool, "operational-pages")
    # At most 54 measured reads plus readiness/login/identity: under the lab's
    # existing 60/minute bound after waiting for a fresh request window.
    count = ((workers + 2) // 3) * 3
    stages = [stage(client, 1, 3), stage(client, workers, count)]
    after = bench.snapshot(tool, "operational-pages")
    violations = [
        {"configured_workers": s["configured_workers"], "endpoint": name}
        for s in stages
        for name, stats in s["endpoints"].items()
        if max_p95_ms is not None
        and stats["successful_latency_ms"] is not None
        and stats["successful_latency_ms"]["p95"] > max_p95_ms
    ]
    return {
        "version": 1,
        "scope": "local_exploratory_read_burst",
        "measured_at_utc": datetime.now(timezone.utc).isoformat(),
        "api_image_id": image,
        "workload": {
            "paths": bench.PAGE_PATHS,
            "page_limit": 20,
            "configured_workers": workers,
            "measured_requests": 3 + count,
            "authenticated_accounts": 1,
            "role": "SUPERADMIN",
            "rate_denominator": "whole_stage_elapsed_seconds",
            "representative_production_data": False,
            "sustained_load": False,
        },
        "latency_objective": {
            "max_p95_ms": max_p95_ms,
            "basis": "successful_samples_per_endpoint_per_stage",
            "violations": violations,
        },
        "production_capacity_verified": False,
        "rider_sessions_verified": False,
        "login_changes_auth_metadata": True,
        "protected_tables": sorted(before),
        "protected_snapshots": {"before": before, "after": after},
        "protected_data_unchanged": before == after,
        "stages": stages,
        "passed": before == after
        and not violations
        and all(s["failed"] == 0 for s in stages),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=50)
    parser.add_argument("--max-p95-ms", type=int)
    parser.add_argument("--wait-request-window", action="store_true")
    args = parser.parse_args()
    validate_options(args.workers, args.max_p95_ms)
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("No se sobrescriben informes existentes")
    tool = bench.recovery.Recovery()
    bench.verify_target(tool)
    if args.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    result = run(tool, args.workers, args.max_p95_ms)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    bench.local_test.write_private(args.output, json.dumps(result, indent=2) + "\n")
    print(
        "Lecturas exploratorias registradas; datos conservados:",
        result["protected_data_unchanged"],
    )
    if not result["passed"]:
        raise SystemExit(
            "Ensayo fallido; revisar estados y métricas del informe privado"
        )


if __name__ == "__main__":
    main()
