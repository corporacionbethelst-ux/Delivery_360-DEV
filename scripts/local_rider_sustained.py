"""Paced reads by fifty distinct riders on the marked laboratory, not business capacity."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from uuid import uuid4

if __package__:
    from . import local_rider_capacity as cap
else:
    import local_rider_capacity as cap


class ProbeFailure(ValueError):
    pass


def validate_options(
    duration_seconds, interval_seconds, max_p95_ms, *, duration_limit_seconds=300
):
    if (
        type(duration_limit_seconds) is not int
        or not 300 <= duration_limit_seconds <= 3600
        or type(duration_seconds) is not int
        or not 30 <= duration_seconds <= duration_limit_seconds
        or type(interval_seconds) is not int
        or not 5 <= interval_seconds <= 30
        or duration_seconds % interval_seconds
    ):
        raise ValueError("Usa30..300segundos, intervalos5..30 y duración divisible")
    cap.bench.validate_options(3, 2, "operational-pages", max_p95_ms)


def wait_until(deadline, clock, sleep):
    while True:
        remaining = deadline - clock()
        if remaining <= 0:
            return
        sleep(min(1, remaining))


def summarize_phase(samples, elapsed):
    # Keep failed samples even when the clock has not advanced. Do not invent a rate.
    stats = cap.bench.summarize(samples, elapsed if elapsed > 0 else 1)
    if elapsed <= 0:
        stats.update(elapsed_seconds=0, completed_requests_per_second=None)
    return stats


def measure(tool, sessions, duration, interval, max_p95_ms, clock, sleep):
    cap.validate_sessions(sessions)
    clients = [
        cap.RiderClient(
            tool.source["api_port"], session, sessions[(i + 1) % cap.COUNT]["order_id"]
        )
        for i, session in enumerate(sessions)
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
            raise ProbeFailure("identity_failed")
    denied = [client.request(client.foreign_path)[0] for client in clients]
    if denied != [403] * cap.COUNT:
        raise ProbeFailure("foreign_owner_not_denied")
    expected = duration // interval + 1
    started = due = clock()
    deadline = started + duration + interval
    rounds, error = [], None
    for index in range(expected):
        wait_until(due, clock, sleep)
        actual = clock()
        if actual >= deadline:
            error = "time_budget_exceeded"
            break
        current = cap.stage(clients, cap.COUNT, 1)
        ended = clock()
        current.update(
            index=index,
            scheduled_offset_seconds=round(due - started, 6),
            started_offset_seconds=round(actual - started, 6),
            completed_offset_seconds=round(ended - started, 6),
        )
        rounds.append(current)
        if (
            current["requests"] != 100
            or current["failed"]
            or current["succeeded"] != 100
        ):
            error = "round_failed"
            break
        if any(
            max_p95_ms is not None
            and stats["successful_latency_ms"]["p95"] > max_p95_ms
            for stats in current["endpoints"].values()
        ):
            error = "latency_objective_failed"
            break
        if ended >= deadline:
            error = "time_budget_exceeded"
            break
        # A slow round stops the run. Never launch a batch to catch up.
        if index + 1 < expected and ended > actual + interval:
            error = "cadence_overrun"
            break
        due = actual + interval
    elapsed = clock() - started
    samples = [sample for row in rounds for sample in row["samples"]]
    summary = summarize_phase(samples, elapsed)
    return dict(
        authenticated_accounts=cap.COUNT,
        fifty_rider_sessions_verified=True,
        foreign_order_checks=dict(
            requests=cap.COUNT, expected_status=403, statuses=denied, all_denied=True
        ),
        expected_rounds=expected,
        completed_rounds=len(rounds),
        rounds=rounds,
        measured_elapsed_seconds=elapsed,
        measurement_error=error,
        observed_peak_client_calls=max(
            (row["observed_peak_client_calls"] for row in rounds), default=0
        ),
        summary=summary,
        endpoints={
            name: summarize_phase(
                [s for s in samples if s["endpoint"] == name], elapsed
            )
            for name in cap.PATHS
        },
        passed=error is None
        and len(rounds) == expected
        and elapsed >= duration
        and summary["failed"] == 0,
    )


def run(
    tool,
    duration_seconds=120,
    interval_seconds=10,
    max_p95_ms=None,
    *,
    clock=time.monotonic,
    sleep=time.sleep
):
    validate_options(duration_seconds, interval_seconds, max_p95_ms)
    image = cap.bench.verify_target(tool)
    before = cap.snapshot(tool)
    run_id = str(uuid4())
    report = dict(
        version=1,
        scope="local_fifty_rider_sustained_reads",
        measured_at_utc=datetime.now(timezone.utc).isoformat(),
        api_image_id=image,
        production_capacity_verified=False,
        sustained_business_load_verified=False,
        workload=dict(
            riders=cap.COUNT,
            duration_seconds=duration_seconds,
            interval_seconds=interval_seconds,
            expected_rounds=duration_seconds // interval_seconds + 1,
            expected_measured_requests=100 * (duration_seconds // interval_seconds + 1),
            paths=cap.PATHS,
            max_workers=cap.COUNT,
            identity_reads=cap.COUNT,
            foreign_order_reads=cap.COUNT,
            login_requests=0,
            includes_login_latency=False,
            fixture_jwt_issuance=True,
            business_writes=False,
            sustained_reads=True,
            representative_production_data=False,
            cadence="previous_actual_start_plus_interval_no_catch_up",
            rate_denominator="whole_measured_phase_including_pacing",
        ),
        latency_objective=dict(
            max_p95_ms=max_p95_ms,
            scope="laboratory_only",
            basis="each_endpoint_each_round",
        ),
        passed=False,
    )
    try:
        sessions = cap.fixture_command(tool, "seed", run_id)["sessions"]
        report.update(
            measure(
                tool,
                sessions,
                duration_seconds,
                interval_seconds,
                max_p95_ms,
                clock,
                sleep,
            )
        )
    except cap.FixtureFailure as error:
        report.update(passed=False, scenario_error=error.code)
    except ProbeFailure as error:
        code = str(error)
        report.update(
            passed=False,
            scenario_error=(
                code
                if code in {"identity_failed", "foreign_owner_not_denied"}
                else "probe_failed"
            ),
        )
    except Exception:
        report.update(passed=False, scenario_error="probe_failed")
    finally:
        try:
            clean = cap.fixture_command(tool, "cleanup", run_id)
            report["fixtures_removed"] = (
                isinstance(clean, dict)
                and set(clean) == {"remaining_fixture_rows"}
                and type(clean["remaining_fixture_rows"]) is int
                and clean["remaining_fixture_rows"] == 0
            )
        except cap.FixtureFailure as error:
            report.update(fixtures_removed=False, cleanup_error=error.code)
        except Exception:
            report.update(fixtures_removed=False, cleanup_error="cleanup_failed")
        try:
            after = cap.snapshot(tool)
        except Exception:
            after = None
            report["snapshot_error"] = "unavailable"
        report.update(
            protected_tables=sorted(before),
            protected_snapshots=dict(before=before, after=after),
            original_data_unchanged=before == after,
        )
        report["passed"] = (
            report["passed"] and report["fixtures_removed"] and before == after
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration-seconds", type=int, default=120)
    parser.add_argument("--interval-seconds", type=int, default=10)
    parser.add_argument("--max-p95-ms", type=int)
    parser.add_argument("--wait-request-window", action="store_true")
    args = parser.parse_args()
    validate_options(args.duration_seconds, args.interval_seconds, args.max_p95_ms)
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("No se sobrescriben informes existentes")
    tool = cap.bench.recovery.Recovery()
    cap.bench.verify_target(tool)
    if args.wait_request_window:
        wait_until(time.monotonic() + 61, time.monotonic, time.sleep)
    result = run(tool, args.duration_seconds, args.interval_seconds, args.max_p95_ms)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cap.bench.local_test.write_private(args.output, json.dumps(result, indent=2) + "\n")
    print(
        "Lecturas sostenidas de50 cuentas de laboratorio; aprobado:", result["passed"]
    )
    if not result["passed"]:
        raise SystemExit("Ensayo fallido; revisar informe privado sin credenciales")


if __name__ == "__main__":
    main()
