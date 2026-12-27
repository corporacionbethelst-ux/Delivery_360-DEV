"""Paced GPS writes and own reads on fifty exclusive, document-eligible lab riders."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, build_opener
from uuid import uuid4

if __package__:
    from . import local_rider_sustained as paced, rider_mixed_documents as documents
else:
    import local_rider_sustained as paced
    import rider_mixed_documents as documents

cap = paced.cap
ENDPOINTS = ("heartbeat", "profile", "owned_orders")


def document_command(tool, action, run_id):
    payload = dict(action=action, run_id=run_id, instance=tool.source["instance"])
    documents.validate_context(payload, "testing")
    try:
        raw = tool.run(
            tool.compose[len(tool.docker) :]
            + ["exec", "-T", "api", "python", "-c", documents.SCRIPT],
            data=json.dumps(payload).encode(),
        )
        frames = [
            line[len(b"MIXED182:") :]
            for line in raw.splitlines()
            if line.startswith(b"MIXED182:")
        ]
        if len(frames) != 1:
            raise ValueError("frame")
        result = json.loads(frames[0])
        if not isinstance(result, dict) or "fixture_error" in result:
            raise ValueError("fixture")
        return result
    except Exception:
        raise cap.FixtureFailure("document_fixture_failed") from None


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)?", value
    ):
        raise ValueError("timestamp")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result


class MixedClient(cap.RiderClient):
    def __init__(self, port, session, foreign_order):
        super().__init__(port, session, foreign_order)
        self.heartbeat_path = "/api/v1/riders/" + session["rider_id"] + "/heartbeat"
        self.last_timestamp = None

    def heartbeat(self, lat, lng):
        # No arbitrary mutation paths, proxy, redirect, retry or quota override.
        request = Request(
            self.base + self.heartbeat_path,
            data=json.dumps(dict(lat=lat, lng=lng)).encode(),
            headers={
                "Authorization": "Bearer " + self.token,
                "Content-Type": "application/json",
            },
            method="PATCH",
        )
        try:
            response = build_opener(
                ProxyHandler({}), cap.bench.recovery_probe.NoRedirect()
            ).open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            if response.code != 200:
                return response.code, None, "http_status"
            raw = response.read(cap.bench.MAX_BODY + 1)
            if len(raw) > cap.bench.MAX_BODY:
                return 200, None, "response_too_large"
            try:
                body = json.loads(raw)
            except (ValueError, UnicodeError):
                return 200, None, "invalid_json"
            return 200, body, None

    def cycle(self, round_index):
        slot = self.session["slot"]
        lat, lng = round(10 + slot / 1000 + round_index / 10000, 6), round(
            -66 - slot / 1000 - round_index / 10000, 6
        )
        samples, acknowledged = [], None
        for endpoint in ENDPOINTS:
            if samples and samples[-1]["error"] is not None:
                break  # Do not issue further calls after an uncertain write or failed read.
            started = time.perf_counter()
            status, error = None, None
            try:
                if endpoint == "heartbeat":
                    status, body, error = self.heartbeat(lat, lng)
                    if error is None:
                        if not isinstance(body, dict) or body.get("status") != "ok":
                            raise ValueError("ack")
                        acknowledged = timestamp(body.get("timestamp"))
                        if (
                            self.last_timestamp is not None
                            and acknowledged <= self.last_timestamp
                        ):
                            raise ValueError("old_ack")
                        self.last_timestamp = acknowledged
                elif endpoint == "profile":
                    status, body, error = self.request(cap.PATHS["profile"])
                    if error is None and not (
                        isinstance(body, dict)
                        and body.get("id") == self.session["rider_id"]
                        and body.get("user_id") == self.session["user_id"]
                        and body.get("status") == "ACTIVO"
                        and body.get("is_online") is True
                        and type(body.get("last_lat")) in (int, float)
                        and type(body.get("last_lng")) in (int, float)
                        and body["last_lat"] == lat
                        and body["last_lng"] == lng
                        and timestamp(body.get("last_location_at")) == acknowledged
                    ):
                        raise ValueError("readback")
                else:
                    sample = self.sample("owned_orders")
                    samples.append(sample)
                    continue
            except Exception:
                error = "invalid_gps_response" if status == 200 else "transport"
            samples.append(
                dict(
                    endpoint=endpoint,
                    slot=slot,
                    status=status,
                    error=error,
                    milliseconds=round((time.perf_counter() - started) * 1000, 3),
                )
            )
        return samples


def stage(clients, index):
    active = peak = 0
    lock = threading.Lock()

    def cycle(client):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            return client.cycle(index)
        finally:
            with lock:
                active -= 1

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=50) as pool:
        samples = [s for batch in pool.map(cycle, clients) for s in batch]
    elapsed = time.perf_counter() - started
    return dict(
        configured_workers=50,
        observed_peak_rider_cycles=peak,
        **paced.summarize_phase(samples, elapsed),
        endpoints={
            name: paced.summarize_phase(
                [s for s in samples if s["endpoint"] == name], elapsed
            )
            for name in ENDPOINTS
        },
        samples=samples,
    )


def measure(
    tool, sessions, duration, interval, max_p95_ms, clock, sleep, *, before_round=None,
    workload=None,
):
    cap.validate_sessions(sessions)
    clients = [
        MixedClient(tool.source["api_port"], s, sessions[(i + 1) % 50]["order_id"])
        for i, s in enumerate(sessions)
    ]
    for client in clients:
        status, body, error = client.request("/api/v1/auth/me")
        if (
            error
            or status != 200
            or not isinstance(body, dict)
            or body.get("id") != client.session["user_id"]
            or body.get("role") != "REPARTIDOR"
        ):
            raise paced.ProbeFailure("identity_failed")
    denied = [client.request(client.foreign_path)[0] for client in clients]
    if denied != [403] * 50:
        raise paced.ProbeFailure("foreign_owner_not_denied")
    if workload is not None:
        workload.bind(clients)
    started = due = clock()
    deadline = started + duration + interval
    rounds = []
    error = None
    expected = duration // interval + 1
    for index in range(expected):
        if before_round is not None:
            try:
                before_round(clients, index)
            except Exception:
                error = "session_maintenance_failed"
                break
        paced.wait_until(due, clock, sleep)
        actual = clock()
        if actual >= deadline:
            error = "time_budget_exceeded"
            break
        row = (
            stage(clients, index) if workload is None
            else workload.measure_stage(clients, index, stage)
        )
        ended = clock()
        row.update(
            index=index,
            started_offset_seconds=round(actual - started, 6),
            completed_offset_seconds=round(ended - started, 6),
        )
        rounds.append(row)
        if row["requests"] != 150 or row["failed"] or row["succeeded"] != 150:
            error = "round_failed"
            break
        if any(
            max_p95_ms is not None and r["successful_latency_ms"]["p95"] > max_p95_ms
            for r in row["endpoints"].values()
        ):
            error = "latency_objective_failed"
            break
        if ended >= deadline or (index + 1 < expected and ended > actual + interval):
            error = "cadence_overrun"
            break
        due = actual + interval
    elapsed = clock() - started
    samples = [s for r in rounds for s in r["samples"]]
    return dict(
        expected_rounds=expected,
        completed_rounds=len(rounds),
        rounds=rounds,
        measured_elapsed_seconds=elapsed,
        measurement_error=error,
        foreign_order_checks=dict(requests=50, statuses=denied, all_denied=True),
        summary=paced.summarize_phase(samples, elapsed),
        passed=error is None and len(rounds) == expected and elapsed >= duration,
    )


def uploads_snapshot(tool):
    volume = "delivery360-local-test-" + tool.source["instance"] + "_test_uploads"
    return cap.bench.recovery.archive_manifest(tool.tar(volume))


def run(
    tool,
    duration_seconds=120,
    interval_seconds=15,
    max_p95_ms=None,
    *,
    clock=time.monotonic,
    sleep=time.sleep,
    duration_limit_seconds=300,
    session_hook=None,
    workload=None,
):
    paced.validate_options(
        duration_seconds,
        interval_seconds,
        max_p95_ms,
        duration_limit_seconds=duration_limit_seconds,
    )
    if interval_seconds < 15:
        raise ValueError("Cadencia GPS mínima de15segundos")
    image = cap.bench.verify_target(tool)
    before = cap.snapshot(tool)
    files_before = uploads_snapshot(tool)
    if files_before.get("documents", {}).get("kind") != "directory":
        raise ValueError("Inicializa primero los documentos del laboratorio")
    run_id = str(uuid4())
    report = dict(
        version=1,
        scope="local_fifty_rider_gps_and_owned_reads",
        api_image_id=image,
        measured_at_utc=datetime.now(timezone.utc).isoformat(),
        production_capacity_verified=False,
        business_slo_verified=False,
        workload=dict(
            riders=50,
            duration_seconds=duration_seconds,
            interval_seconds=interval_seconds,
            expected_rounds=duration_seconds // interval_seconds + 1,
            expected_requests=150 * (duration_seconds // interval_seconds + 1),
            endpoints=list(ENDPOINTS),
            identity_reads=50,
            foreign_order_reads=50,
            login_requests=0,
            fixture_jwt_issuance=True,
            gps_writes=True,
            representative_production_data=False,
        ),
        latency_objective=dict(
            max_p95_ms=max_p95_ms,
            basis="each_endpoint_each_round",
            scope="laboratory_only",
        ),
        passed=False,
    )
    try:
        sessions = cap.fixture_command(tool, "seed", run_id)["sessions"]
        eligibility = document_command(tool, "seed", run_id)
        if eligibility != {
            "approved_documents": 200,
            "physical_files": 200,
            "eligible_riders": 50,
        }:
            raise cap.FixtureFailure("document_fixture_failed")
        report["document_eligibility"] = eligibility
        if workload is not None:
            workload.setup(tool, sessions, run_id)
        before_round = (
            session_hook(tool, sessions, run_id) if session_hook is not None else None
        )
        report.update(
            measure(
                tool,
                sessions,
                duration_seconds,
                interval_seconds,
                max_p95_ms,
                clock,
                sleep,
                before_round=before_round,
                workload=workload,
            )
        )
    except Exception:
        report.update(passed=False, scenario_error="mixed_probe_failed")
    finally:
        try:
            if workload is not None:
                workload.cleanup(tool, run_id)
            result = document_command(tool, "cleanup", run_id)
            clean_docs = (
                isinstance(result, dict)
                and set(result)
                == {"remaining_document_rows", "remaining_document_folders"}
                and all(type(value) is int and value == 0 for value in result.values())
            )
            report["documents_removed"] = clean_docs
            if not clean_docs:
                raise ValueError("Document cleanup incomplete")
            clean = cap.fixture_command(tool, "cleanup", run_id)
            report["fixtures_removed"] = (
                isinstance(clean, dict)
                and type(clean.get("remaining_fixture_rows")) is int
                and clean == {"remaining_fixture_rows": 0}
            )
        except Exception:
            # Never cascade Riders while unowned documents/files may remain.
            report.update(fixtures_removed=False, cleanup_error="mixed_cleanup_failed")
        try:
            after = cap.snapshot(tool)
            files_after = uploads_snapshot(tool)
        except Exception:
            after = files_after = None
        report.update(
            protected_tables=sorted(before),
            protected_snapshots=dict(before=before, after=after),
            original_data_unchanged=before == after,
            uploads=dict(before=files_before, after=files_after),
            original_uploads_unchanged=files_before == files_after,
        )
        report["passed"] = (
            report["passed"]
            and report.get("documents_removed", False)
            and report["fixtures_removed"]
            and before == after
            and files_before == files_after
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration-seconds", type=int, default=120)
    parser.add_argument("--interval-seconds", type=int, default=15)
    parser.add_argument("--max-p95-ms", type=int)
    parser.add_argument("--wait-request-window", action="store_true")
    args = parser.parse_args()
    paced.validate_options(
        args.duration_seconds, args.interval_seconds, args.max_p95_ms
    )
    if args.interval_seconds < 15 or args.output.exists() or args.output.is_symlink():
        raise ValueError("Cadencia/archivo de salida inválidos")
    tool = cap.bench.recovery.Recovery()
    cap.bench.verify_target(tool)
    if args.wait_request_window:
        paced.wait_until(time.monotonic() + 61, time.monotonic, time.sleep)
    result = run(tool, args.duration_seconds, args.interval_seconds, args.max_p95_ms)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cap.bench.local_test.write_private(args.output, json.dumps(result, indent=2) + "\n")
    print("Mezcla GPS/lecturas de50 cuentas; aprobado:", result["passed"])
    if not result["passed"]:
        raise SystemExit(
            "Ensayo mixto fallido; revisar informe privado sin credenciales"
        )


if __name__ == "__main__":
    main()
