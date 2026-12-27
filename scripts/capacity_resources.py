"""Read-only resource observations around the unchanged marked-lab workload."""

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
import threading
import time

if __package__:
    from . import business_capacity as business, report_io
else:
    import business_capacity as business
    import report_io

SERVICES = ("api", "test-db", "test-redis")
COUNTERS = (
    "xact_commit",
    "xact_rollback",
    "blks_read",
    "blks_hit",
    "tup_returned",
    "tup_fetched",
    "tup_inserted",
    "tup_updated",
    "tup_deleted",
    "temp_files",
    "temp_bytes",
    "deadlocks",
)
SQL = (
    "SELECT json_build_object("
    + ",".join("'" + k + "'," + k for k in COUNTERS)
    + ",'numbackends',numbackends) FROM pg_stat_database WHERE datname=current_database()"
)
MAX_SAMPLES = 256


def require(value):
    if not value:
        raise ValueError("Resource observation rejected; private details omitted")


def number(value, maximum=2**63 - 1):
    require(
        type(value) in (int, float) and math.isfinite(value) and 0 <= value <= maximum
    )
    return value


def quantity(value):
    require(type(value) is str)
    match = re.fullmatch(
        r"([0-9]+(?:\.[0-9]+)?)\s*(B|kB|KB|MB|GB|TB|KiB|MiB|GiB|TiB)", value
    )
    require(match is not None)
    units = dict(
        B=1,
        kB=1000,
        KB=1000,
        MB=1000**2,
        GB=1000**3,
        TB=1000**4,
        KiB=1024,
        MiB=1024**2,
        GiB=1024**3,
        TiB=1024**4,
    )
    return round(number(float(match[1]) * units[match[2]]))


def pair(value):
    require(type(value) is str)
    parts = value.split("/")
    require(len(parts) == 2)
    return [quantity(v.strip()) for v in parts]


def stats(raw, identifiers):
    rows = [json.loads(line) for line in raw.decode().splitlines() if line.strip()]
    require(len(rows) == 3)
    result = {}
    for row in rows:
        require(type(row) is dict)
        cid = row.get("ID") or row.get("Container")
        matches = [
            name
            for name, full in identifiers.items()
            if type(cid) is str and full.startswith(cid) and len(cid) >= 12
        ]
        require(len(matches) == 1 and matches[0] not in result)
        cpu = row.get("CPUPerc")
        require(
            type(cpu) is str and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?%", cpu) is not None
        )
        memory, limit = pair(row["MemUsage"])
        require(memory <= limit)
        received, sent = pair(row["NetIO"])
        read, written = pair(row["BlockIO"])
        result[matches[0]] = dict(
            cpu_percent=number(float(cpu[:-1]), 100000),
            memory_bytes=memory,
            memory_limit_bytes=limit,
            network_received_bytes=received,
            network_sent_bytes=sent,
            block_read_bytes=read,
            block_written_bytes=written,
        )
    require(set(result) == set(SERVICES))
    return result


def command(tool, args):
    result = subprocess.run(
        tool.docker + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=tool.env,
        timeout=8,
    )
    require(result.returncode == 0 and len(result.stdout) <= 65536)
    return result.stdout


def targets(tool):
    result = {}
    for name in SERVICES:
        ids = (
            command(tool, tool.compose[len(tool.docker) :] + ["ps", "-q", name])
            .decode()
            .split()
        )
        require(len(ids) == 1 and re.fullmatch(r"[a-f0-9]{12,64}", ids[0]) is not None)
        labels = json.loads(
            command(tool, ["inspect", "--format", "{{json .Config.Labels}}", ids[0]])
        )
        require(type(labels) is dict)
        require(
            labels.get("com.docker.compose.project")
            == "delivery360-local-test-" + tool.source["instance"]
            and labels.get("com.docker.compose.service") == name
        )
        result[name] = ids[0]
    return result


class Sampler:
    def __init__(self, tool, image, revision, interval=17):
        business.valid_revision(revision)
        require(
            type(interval) is int and 15 <= interval <= 60 and sys.platform == "linux"
        )
        self.tool, self.image, self.revision, self.interval = (
            tool,
            image,
            revision,
            interval,
        )
        self.ids = targets(tool)
        self.samples = []
        self.stop = threading.Event()
        self.started = time.monotonic()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def sample(self):
        elapsed = round(time.monotonic() - self.started, 6)
        usage = resource.getrusage(resource.RUSAGE_SELF)
        try:
            containers = stats(
                command(
                    self.tool,
                    [
                        "stats",
                        "--no-stream",
                        "--format",
                        "{{json .}}",
                        *self.ids.values(),
                    ],
                ),
                self.ids,
            )
            raw = command(
                self.tool,
                self.tool.compose[len(self.tool.docker) :]
                + [
                    "exec",
                    "-T",
                    "test-db",
                    "psql",
                    "-U",
                    "local_test",
                    "-d",
                    "test_delivery360_manual",
                    "-Atc",
                    SQL,
                ],
            )
            database = json.loads(raw)
            require(set(database) == set(COUNTERS) | {"numbackends"})
            for value in database.values():
                number(value)
            sample = dict(
                elapsed_seconds=elapsed,
                containers=containers,
                database=database,
                driver=dict(
                    cpu_seconds=usage.ru_utime + usage.ru_stime,
                    maximum_rss_bytes=usage.ru_maxrss * 1024,
                ),
                error=None,
            )
        except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired):
            sample = dict(elapsed_seconds=elapsed, error="resource_sample_unavailable")
        require(len(self.samples) < MAX_SAMPLES)
        self.samples.append(sample)

    def loop(self):
        deadline = self.started
        while not self.stop.is_set():
            self.sample()
            deadline += self.interval
            if self.stop.wait(max(0, deadline - time.monotonic())):
                break

    def finish(self, succeeded):
        self.stop.set()
        self.thread.join(timeout=20)
        require(not self.thread.is_alive())
        self.sample()
        try:
            stable = targets(self.tool) == self.ids
        except (ValueError, OSError, subprocess.TimeoutExpired):
            stable = False
        return dict(
            schema=1,
            scope="local_capacity_resources",
            source_revision=self.revision,
            api_image_id=self.image,
            interval_seconds=self.interval,
            window="driver_startup_through_cleanup",
            driver_succeeded=succeeded,
            container_identity_stable=stable,
            logical_cpus=os.cpu_count(),
            affinity_cpus=len(os.sched_getaffinity(0)),
            includes_profiler_overhead=True,
            sampler_database_queries_included=True,
            samples=self.samples,
            production_capacity_verified=False,
            changes_readiness=False,
        )


def review(data, revision, image, *, window="driver_startup_through_cleanup"):
    business.valid_revision(revision)
    require(
        type(data) is dict
        and set(data)
        == {
            "schema",
            "scope",
            "source_revision",
            "api_image_id",
            "interval_seconds",
            "window",
            "driver_succeeded",
            "container_identity_stable",
            "logical_cpus",
            "affinity_cpus",
            "includes_profiler_overhead",
            "sampler_database_queries_included",
            "samples",
            "production_capacity_verified",
            "changes_readiness",
        }
        and type(data.get("schema")) is int
        and data.get("schema") == 1
        and data.get("scope") == "local_capacity_resources"
        and data.get("source_revision") == revision
        and data.get("api_image_id") == image
    )
    require(
        data.get("driver_succeeded") is True
        and data.get("container_identity_stable") is True
        and window
        in {"driver_startup_through_cleanup", "driver_startup_through_measurement"}
        and data.get("window") == window
        and data.get("includes_profiler_overhead") is True
        and data.get("sampler_database_queries_included") is True
    )
    require(
        data.get("production_capacity_verified")
        is data.get("changes_readiness")
        is False
    )
    interval = data.get("interval_seconds")
    require(type(interval) is int and 15 <= interval <= 60)
    for k in ["logical_cpus", "affinity_cpus"]:
        require(type(data.get(k)) is int and 1 <= data[k] <= 4096)
    samples = data.get("samples")
    require(type(samples) is list and 2 <= len(samples) <= MAX_SAMPLES)
    previous = -1
    for s in samples:
        require(
            type(s) is dict
            and set(s)
            == {"elapsed_seconds", "containers", "database", "driver", "error"}
            and s["error"] is None
        )
        elapsed = number(s["elapsed_seconds"], 7200)
        require(elapsed > previous)
        require(previous < 0 or elapsed - previous <= interval + 20)
        previous = elapsed
        require(
            set(s["containers"]) == set(SERVICES)
            and set(s["database"]) == set(COUNTERS) | {"numbackends"}
            and set(s["driver"]) == {"cpu_seconds", "maximum_rss_bytes"}
        )
        for name, v in s["containers"].items():
            require(
                set(v)
                == {
                    "cpu_percent",
                    "memory_bytes",
                    "memory_limit_bytes",
                    "network_received_bytes",
                    "network_sent_bytes",
                    "block_read_bytes",
                    "block_written_bytes",
                }
            )
            for value in v.values():
                number(value)
            require(
                v["cpu_percent"] <= 100000
                and v["memory_bytes"] <= v["memory_limit_bytes"]
            )
        for value in [*s["database"].values(), *s["driver"].values()]:
            number(value)
    require(previous >= 900 and len(samples) >= int(previous // (interval + 16)))
    first, last = samples[0], samples[-1]
    require(all(last["database"][k] >= first["database"][k] for k in COUNTERS))
    require(last["driver"]["cpu_seconds"] >= first["driver"]["cpu_seconds"])
    return dict(
        schema=1,
        scope="local_capacity_resource_review",
        source_revision=revision,
        api_image_id=image,
        samples=len(samples),
        observed_seconds=previous,
        affinity_cpus=data["affinity_cpus"],
        container_peaks={
            name: dict(
                cpu_percent=max(s["containers"][name]["cpu_percent"] for s in samples),
                memory_bytes=max(
                    s["containers"][name]["memory_bytes"] for s in samples
                ),
            )
            for name in SERVICES
        },
        database_delta={
            k: last["database"][k] - first["database"][k] for k in COUNTERS
        },
        maximum_database_connections=max(s["database"]["numbackends"] for s in samples),
        driver_cpu_seconds=last["driver"]["cpu_seconds"]
        - first["driver"]["cpu_seconds"],
        driver_maximum_rss_bytes=max(s["driver"]["maximum_rss_bytes"] for s in samples),
        sampling_window_includes_setup_and_cleanup=window
        == "driver_startup_through_cleanup",
        includes_profiler_overhead=True,
        performance_gain_demonstrated=False,
        production_capacity_verified=False,
        changes_readiness=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    run = subs.add_parser("run")
    run.add_argument("--output-dir", type=Path, required=True)
    run.add_argument("--resources-out", type=Path, required=True)
    run.add_argument("--revision", required=True)
    run.add_argument("--wait-request-window", action="store_true")
    check = subs.add_parser("review")
    check.add_argument("file", type=Path)
    check.add_argument("--expected-revision", required=True)
    check.add_argument("--expected-image", required=True)
    check.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "review":
        data, digest = report_io.read_report(args.file)
        result = review(data, args.expected_revision, args.expected_image)
        result["source_sha256"] = digest
        report_io.write_report(args.output, result)
        print(
            "Resource observations independently reviewed; no production approval granted."
        )
        return
    require(
        not args.resources_out.exists()
        and not args.resources_out.is_symlink()
        and args.resources_out.parent.is_dir()
    )
    tool = business.mixed.cap.bench.recovery.Recovery()
    image = business.mixed.cap.bench.verify_target(tool)
    sampler = Sampler(tool, image, args.revision)
    succeeded = False
    original = sys.argv
    sampler.thread.start()
    try:
        sys.argv = [
            "business_capacity",
            "run",
            "--output-dir",
            str(args.output_dir),
            "--revision",
            args.revision,
        ] + (["--wait-request-window"] if args.wait_request_window else [])
        business.main()
        succeeded = True
    finally:
        sys.argv = original
        report = sampler.finish(succeeded)
        report_io.write_report(args.resources_out, report)
    require(business.mixed.cap.bench.verify_target(tool) == image)
    review(report, args.revision, image)
    print("Complete workload and read-only resource observations retained.")


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        OverflowError,
        subprocess.TimeoutExpired,
    ):
        raise SystemExit(
            "Resource run/review rejected; private details omitted; evidence retained."
        ) from None
