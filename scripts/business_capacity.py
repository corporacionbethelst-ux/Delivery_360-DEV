"""Sustained marked-lab capacity bundles and explicit business-reference review."""

import argparse
import copy
import hashlib
import inspect
import json
import math
from pathlib import Path
import re
import time
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

if __package__:
    from . import capacity_review, local_rider_mixed as mixed, report_io
    from .local_acceptance import revision as valid_revision
else:
    import capacity_review
    import local_rider_mixed as mixed
    import report_io
    from local_acceptance import revision as valid_revision

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "frontend/src/data/capacity-reference.json"
ROUND_LIMIT = 128 * 1024
TOTAL_LIMIT = 32 * 1024 * 1024
PROFILE_FIELDS = {
    "schema",
    "id",
    "riders",
    "maximum_p95_ms",
    "minimum_duration_seconds",
    "gps_interval_seconds",
    "endpoints",
    "percentile_basis",
    "latency_source",
    "duration_source",
    "session_refresh_interval_seconds",
    "session_endpoints",
    "scope",
    "representative_business_mix",
}


def require(value):
    if not value:
        raise ValueError(
            "Capacity bundle or reference rejected; private payload omitted"
        )


def profile(data):
    require(type(data) is dict and set(data) == PROFILE_FIELDS)
    require(type(data["schema"]) is int and data["schema"] == 1)
    require(data["id"] == "fifty-riders-one-second-v1")
    require(type(data["riders"]) is int and data["riders"] == 50)
    require(type(data["maximum_p95_ms"]) is int and data["maximum_p95_ms"] == 1000)
    seconds = data["minimum_duration_seconds"]
    require(type(seconds) is int and 900 <= seconds <= 3600 and seconds % 15 == 0)
    require(
        type(data["gps_interval_seconds"]) is int and data["gps_interval_seconds"] == 15
    )
    require(data["endpoints"] == list(mixed.ENDPOINTS))
    require(data["percentile_basis"] == "each_endpoint_whole_run")
    require(data["latency_source"] == "user_request")
    require(data["duration_source"] in {"engineering_proposal", "user_request"})
    require(data["scope"] == "local_fifty_rider_gps_and_owned_reads")
    require(data["representative_business_mix"] is False)
    require(
        type(data["session_refresh_interval_seconds"]) is int
        and data["session_refresh_interval_seconds"] == 600
    )
    require(data["session_endpoints"] == ["session_refresh", "session_identity"])
    return copy.deepcopy(data)


def read_profile(path=PROFILE):
    data, digest = report_io.read_report(path, limit=8192)
    return profile(data), digest


def encoded(data):
    return (json.dumps(data, indent=2, allow_nan=False) + "\n").encode("utf-8")


def prepare_document_directory(uploads):
    """Prepare only a missing child in an existing volume; retain every existing byte."""
    if uploads.is_symlink() or not uploads.is_dir():
        raise ValueError("Existing uploads volume required")
    documents = uploads / "documents"
    if documents.is_symlink():
        raise ValueError("Document directory cannot be a link")
    if documents.exists():
        if not documents.is_dir():
            raise ValueError("Document directory required")
        return True
    documents.mkdir(mode=0o700)
    return False


DOCUMENT_PREPARATION = inspect.getsource(prepare_document_directory) + r"""
import asyncio, json, re, sys
from pathlib import Path
from sqlalchemy import text
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine

async def main():
    data=json.load(sys.stdin)
    if settings.ENVIRONMENT != 'testing' or type(data) is not dict or set(data) != {'instance'} or type(data['instance']) is not str or not re.fullmatch('[a-f0-9]{16}',data['instance']):
        raise ValueError('Marked testing context required')
    async with AsyncSessionLocal() as db:
        if await db.scalar(text('SELECT id FROM local_test_instance')) != data['instance']:
            raise ValueError('Laboratory marker mismatch')
    existed=prepare_document_directory(Path('uploads'))
    await engine.dispose()
    return dict(documents_directory_ready=True, existed_before=existed)

try:
    result=asyncio.run(main())
except Exception:
    result=dict(preparation_error='document_directory_not_ready')
print('CAPACITY298:'+json.dumps(result))
"""


def prepare_laboratory_documents(tool):
    raw = tool.run(
        tool.compose[len(tool.docker) :]
        + ["exec", "-T", "api", "python", "-c", DOCUMENT_PREPARATION],
        data=json.dumps(dict(instance=tool.source["instance"])).encode(),
    )
    frames = [
        line[len(b"CAPACITY298:") :]
        for line in raw.splitlines()
        if line.startswith(b"CAPACITY298:")
    ]
    require(len(frames) == 1)
    result = json.loads(frames[0])
    require(
        type(result) is dict
        and set(result) == {"documents_directory_ready", "existed_before"}
        and result["documents_directory_ready"] is True
        and type(result["existed_before"]) is bool
    )
    return result


def maintenance_indices(round_count):
    # Three sessions per15second idle gap: six auth calls, below the shared IP quota.
    return [
        index for index in range(round_count) if index >= 4 and (index - 4) % 40 < 17
    ]


def maintenance_slots(index):
    start = ((index - 4) % 40) * 3
    return range(start, min(50, start + 3))


def write_bundle(out, data, reference, reference_digest, source_revision):
    """One bounded file per round; preserve failed/partial measurements as evidence."""
    valid_revision(source_revision)
    reference = profile(reference)
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", reference_digest) is not None)
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir())
    rounds = data.get("rounds", [])
    require(type(rounds) is list and len(rounds) <= 241)
    header = {
        k: v for k, v in data.items() if k not in {"rounds", "session_maintenance"}
    }
    rows = []
    raw_rounds = []
    total = 0
    for index, row in enumerate(rounds):
        raw = encoded(row)
        require(len(raw) <= ROUND_LIMIT)
        total += len(raw)
        require(total <= TOTAL_LIMIT)
        name = f"round-{index:04d}.json"
        rows.append(
            dict(
                file=name,
                bytes=len(raw),
                sha256="sha256:" + hashlib.sha256(raw).hexdigest(),
            )
        )
        raw_rounds.append((name, row))
    maintenance = data.get("session_maintenance", [])
    require(type(maintenance) is list and len(maintenance) <= 241)
    maintenance_rows = []
    for index, item in enumerate(maintenance):
        raw = encoded(item)
        require(len(raw) <= ROUND_LIMIT)
        total += len(raw)
        require(total <= TOTAL_LIMIT)
        name = f"session-{index:04d}.json"
        maintenance_rows.append(
            dict(
                file=name,
                bytes=len(raw),
                sha256="sha256:" + hashlib.sha256(raw).hexdigest(),
            )
        )
        raw_rounds.append((name, item))
    manifest = dict(
        schema=1,
        scope="local_capacity_bundle",
        source_revision=source_revision,
        profile=reference,
        profile_sha256=reference_digest,
        report_header=header,
        rounds=rows,
        sessions=maintenance_rows,
    )
    require(len(encoded(manifest)) <= 128 * 1024)
    out.mkdir(mode=0o700)
    for name, row in raw_rounds:
        report_io.write_report(out / name, row)
    report_io.write_report(out / "manifest.json", manifest)


def read_bundle(directory, reference, reference_digest, expected_revision):
    valid_revision(expected_revision)
    require(not directory.is_symlink() and directory.is_dir())
    reference = profile(reference)
    manifest, digest = report_io.read_report(
        directory / "manifest.json", limit=128 * 1024
    )
    require(
        type(manifest) is dict
        and set(manifest)
        == {
            "schema",
            "scope",
            "source_revision",
            "profile",
            "profile_sha256",
            "report_header",
            "rounds",
            "sessions",
        }
    )
    require(type(manifest["schema"]) is int and manifest["schema"] == 1)
    require(
        manifest["scope"] == "local_capacity_bundle"
        and manifest["source_revision"] == expected_revision
    )
    require(
        manifest["profile"] == reference
        and manifest["profile_sha256"] == reference_digest
    )
    rows = manifest["rounds"]
    expected = (
        reference["minimum_duration_seconds"] // reference["gps_interval_seconds"] + 1
    )
    require(type(rows) is list and len(rows) == expected and expected <= 241)
    require(
        type(manifest["report_header"]) is dict
        and "rounds" not in manifest["report_header"]
    )
    session_rows = manifest["sessions"]
    require(
        type(session_rows) is list
        and len(session_rows) == len(maintenance_indices(expected))
    )
    require(
        {f.name for f in directory.iterdir()}
        == {"manifest.json"}
        | {f"round-{i:04d}.json" for i in range(expected)}
        | {f"session-{i:04d}.json" for i in range(len(session_rows))}
    )
    rounds, total = [], 0
    for index, item in enumerate(rows):
        require(type(item) is dict and set(item) == {"file", "bytes", "sha256"})
        require(item["file"] == f"round-{index:04d}.json")
        require(type(item["bytes"]) is int and 0 < item["bytes"] <= ROUND_LIMIT)
        total += item["bytes"]
        require(total <= TOTAL_LIMIT)
        path = directory / item["file"]
        row, actual = report_io.read_report(
            path, expected_digest=item["sha256"], limit=ROUND_LIMIT
        )
        require(path.stat().st_size == item["bytes"] and actual == item["sha256"])
        rounds.append(row)
    maintenance = []
    for index, item in enumerate(session_rows):
        require(type(item) is dict and set(item) == {"file", "bytes", "sha256"})
        require(
            item["file"] == f"session-{index:04d}.json"
            and type(item["bytes"]) is int
            and 0 < item["bytes"] <= ROUND_LIMIT
        )
        total += item["bytes"]
        require(total <= TOTAL_LIMIT)
        path = directory / item["file"]
        row, _ = report_io.read_report(
            path, expected_digest=item["sha256"], limit=ROUND_LIMIT
        )
        require(path.stat().st_size == item["bytes"])
        maintenance.append(row)
    data = dict(
        manifest["report_header"], rounds=rounds, session_maintenance=maintenance
    )
    return data, digest


def nearest_rank(values):
    require(bool(values))
    return sorted(values)[math.ceil(len(values) * 0.95) - 1]


def review(data, reference, expected_image):
    reference = profile(reference)
    preparation = data.get("laboratory_preparation")
    require(
        type(preparation) is dict
        and set(preparation) == {"documents_directory_ready", "existed_before"}
        and preparation["documents_directory_ready"] is True
        and type(preparation["existed_before"]) is bool
    )
    # Recompute every sample, identity slot, round, cadence, preservation and duration.
    checked = capacity_review.review(
        data,
        expected_image,
        reference["minimum_duration_seconds"],
        60000,
        duration_limit_seconds=3600,
    )
    require(checked["local_objectives_met"])
    require(
        data["workload"]["duration_seconds"] == reference["minimum_duration_seconds"]
    )
    require(data["workload"]["interval_seconds"] == reference["gps_interval_seconds"])
    peaks = []
    for row in data["rounds"]:
        require(
            type(row.get("configured_workers")) is int
            and row["configured_workers"] == 50
        )
        peak = row.get("observed_peak_rider_cycles")
        require(type(peak) is int and 1 <= peak <= 50)
        peaks.append(peak)
    samples = [s for r in data["rounds"] for s in r["samples"]]
    p95 = {
        name: nearest_rank(
            [s["milliseconds"] for s in samples if s["endpoint"] == name]
        )
        for name in mixed.ENDPOINTS
    }
    maintenance = data.get("session_maintenance")
    expected_indices = maintenance_indices(len(data["rounds"]))
    expected_maintenance = len(expected_indices)
    require(type(maintenance) is list and len(maintenance) == expected_maintenance)
    for index, row in enumerate(maintenance):
        require(
            type(row) is dict
            and set(row) == {"round_index", "samples"}
            and type(row["round_index"]) is int
            and row["round_index"] == expected_indices[index]
        )
        samples_session = row["samples"]
        require(
            type(samples_session) is list
            and len(samples_session)
            == 2 * len(maintenance_slots(expected_indices[index]))
        )
        require(all(type(sample) is dict for sample in samples_session))
        require(
            {(s.get("slot"), s.get("endpoint")) for s in samples_session}
            == {
                (i, e)
                for i in maintenance_slots(expected_indices[index])
                for e in ["session_refresh", "session_identity"]
            }
        )
        for sample in samples_session:
            require(
                set(sample) == {"endpoint", "slot", "status", "error", "milliseconds"}
                and type(sample["slot"]) is int
                and type(sample["status"]) is int
                and sample["status"] == 200
                and sample["error"] is None
            )
            capacity_review.finite(sample["milliseconds"])
        samples.extend(samples_session)
    for endpoint in ["session_refresh", "session_identity"]:
        p95[endpoint] = nearest_rank(
            [s["milliseconds"] for s in samples if s["endpoint"] == endpoint]
        )
    breaches = [
        "p95_exceeded:" + name
        for name, value in p95.items()
        if value > reference["maximum_p95_ms"]
    ]
    return dict(
        schema=1,
        scope="local_business_reference_review",
        api_image_id=expected_image,
        reference_id=reference["id"],
        duration_source=reference["duration_source"],
        observed_riders=50,
        observed_rounds=checked["observed_rounds"],
        gps_and_owned_requests=checked["observed_requests"],
        observed_requests=len(samples),
        observed_duration_seconds=checked["observed_duration_seconds"],
        maximum_p95_ms=reference["maximum_p95_ms"],
        percentile_basis=reference["percentile_basis"],
        endpoint_p95_ms=p95,
        all_samples_p95_ms=nearest_rank([s["milliseconds"] for s in samples]),
        worst_round_p95_ms=checked["max_round_p95_ms"],
        minimum_round_peak_rider_cycles=min(peaks),
        maximum_round_peak_rider_cycles=max(peaks),
        session_maintenance_rounds=expected_maintenance,
        session_refresh_requests=sum(
            1
            for row in maintenance
            for sample in row["samples"]
            if sample["endpoint"] == "session_refresh"
        ),
        access_token_lifetime_unchanged=True,
        functional_checks_verified=True,
        reference_met=not breaches,
        violations=breaches,
        laboratory_documents_directory_preexisting=preparation["existed_before"],
        preparation_before_protected_snapshot=True,
        original_data_unchanged=True,
        original_uploads_unchanged=True,
        fixtures_removed=True,
        reference_is_production_slo=False,
        representative_business_mix=False,
        business_slo_verified=False,
        production_capacity_verified=False,
        authenticity_verified=False,
        changes_readiness=False,
    )


def session_hook(records):
    def setup(tool, sessions, run_id):
        result = mixed.cap.fixture_command(tool, "session_tokens", run_id)
        pairs = result.get("refresh_sessions")
        require(type(pairs) is list and len(pairs) == 50)
        require(
            all(
                set(row) == {"slot", "user_id", "refresh_token"}
                and row["slot"] == i
                and row["user_id"] == sessions[i]["user_id"]
                and type(row["refresh_token"]) is str
                and bool(row["refresh_token"])
                for i, row in enumerate(pairs)
            )
        )
        tokens = [row["refresh_token"] for row in pairs]

        def before(clients, index):
            if index < 4 or (index - 4) % 40 >= 17:
                return
            samples = []
            for slot in maintenance_slots(index):
                client = clients[slot]
                start = time.perf_counter()
                request = Request(
                    client.base + "/api/v1/auth/refresh",
                    data=json.dumps({"refresh_token": tokens[slot]}).encode(),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with build_opener(
                    ProxyHandler({}), mixed.cap.bench.recovery_probe.NoRedirect()
                ).open(request, timeout=5) as response:
                    require(response.status == 200)
                    raw = response.read(mixed.cap.bench.MAX_BODY + 1)
                    require(len(raw) <= mixed.cap.bench.MAX_BODY)
                    pair = json.loads(raw)
                require(
                    type(pair) is dict
                    and pair.get("user_id") == client.session["user_id"]
                    and pair.get("role") == "REPARTIDOR"
                )
                require(
                    all(
                        type(pair.get(k)) is str and bool(pair[k])
                        for k in ["access_token", "refresh_token"]
                    )
                )
                client.token = pair["access_token"]
                tokens[slot] = pair["refresh_token"]
                samples.append(
                    dict(
                        endpoint="session_refresh",
                        slot=slot,
                        status=200,
                        error=None,
                        milliseconds=round((time.perf_counter() - start) * 1000, 3),
                    )
                )
                start = time.perf_counter()
                status, identity, error = client.request("/api/v1/auth/me")
                require(
                    status == 200
                    and error is None
                    and type(identity) is dict
                    and identity.get("id") == client.session["user_id"]
                    and identity.get("role") == "REPARTIDOR"
                )
                samples.append(
                    dict(
                        endpoint="session_identity",
                        slot=slot,
                        status=200,
                        error=None,
                        milliseconds=round((time.perf_counter() - start) * 1000, 3),
                    )
                )
            records.append(dict(round_index=index, samples=samples))

        return before

    return setup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    run = subs.add_parser("run")
    run.add_argument("--output-dir", type=Path, required=True)
    run.add_argument("--revision", required=True)
    run.add_argument("--profile", type=Path, default=PROFILE)
    run.add_argument("--wait-request-window", action="store_true")
    check = subs.add_parser("review")
    check.add_argument("directory", type=Path)
    check.add_argument("--profile", type=Path, default=PROFILE)
    check.add_argument("--expected-revision", required=True)
    check.add_argument("--expected-image", required=True)
    check.add_argument("--output", type=Path, required=True)
    check.add_argument("--require-reference", action="store_true")
    args = parser.parse_args()
    reference, reference_digest = read_profile(args.profile)
    if args.action == "run":
        valid_revision(args.revision)
        require(
            args.output_dir.parent.is_dir()
            and not args.output_dir.exists()
            and not args.output_dir.is_symlink()
        )
        tool = mixed.cap.bench.recovery.Recovery()
        mixed.cap.bench.verify_target(tool)
        preparation = prepare_laboratory_documents(tool)
        print(
            "Verified laboratory document directory ready before protected snapshots."
        )
        if args.wait_request_window:
            mixed.paced.wait_until(time.monotonic() + 61, time.monotonic, time.sleep)
        maintenance = []
        data = mixed.run(
            tool,
            reference["minimum_duration_seconds"],
            reference["gps_interval_seconds"],
            None,
            duration_limit_seconds=3600,
            session_hook=session_hook(maintenance),
        )
        data["laboratory_preparation"] = preparation
        data["session_maintenance"] = maintenance
        write_bundle(args.output_dir, data, reference, reference_digest, args.revision)
        if not data["passed"]:
            raise ValueError("Incomplete measurement retained")
        print(
            "Capacity measurement complete; reference compliance requires independent review."
        )
    else:
        data, digest = read_bundle(
            args.directory, reference, reference_digest, args.expected_revision
        )
        result = review(data, reference, args.expected_image)
        result.update(
            source_revision=args.expected_revision,
            profile_sha256=reference_digest,
            manifest_sha256=digest,
        )
        report_io.write_report(args.output, result)
        print(
            "Functional measurement valid; one-second reference met:",
            result["reference_met"],
        )
        if args.require_reference and not result["reference_met"]:
            raise SystemExit(
                "Business reference not met; review preserved, production remains unverified."
            )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        raise SystemExit(
            "Capacity run/review rejected; private details omitted; existing data and evidence retained."
        ) from None
