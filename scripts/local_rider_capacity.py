"""Fifty authenticated test riders with nonempty owned orders, on the marked lab only."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time
from uuid import uuid4

if __package__:
    from . import local_role_reads as roles, rider_capacity_fixture as fixture
else:
    import local_role_reads as roles
    import rider_capacity_fixture as fixture

bench = roles.bench
COUNT = 50
PATHS = {"profile": roles.PROFILE, "owned_orders": roles.OWNED}
PROTECTED = bench.OPERATIONAL_TABLES | {"users", "audit_logs"}


def validate_options(rounds, max_p95_ms):
    if type(rounds) is not int or not 1 <= rounds <= 5:
        raise ValueError("Usa entre1 y5 rondas acotadas")
    bench.validate_options(3, 2, "operational-pages", max_p95_ms)


def snapshot(tool):
    tables = tool.source_tables()
    if not PROTECTED <= tables.keys():
        raise ValueError("Faltan tablas protegidas del laboratorio")
    return {name: tables[name] for name in sorted(PROTECTED)}


class FixtureFailure(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__("Fixture protocol failed")


def fixture_command(tool, action, run_id):
    payload = {"action": action, "run_id": run_id, "instance": tool.source["instance"]}
    fixture.validate_context(payload, "testing")
    try:
        raw = tool.run(
            tool.compose[len(tool.docker) :]
            + ["exec", "-T", "api", "python", "-c", fixture.SCRIPT],
            data=json.dumps(payload).encode(),
        )
    except Exception:
        # Recovery retains stderr privately. Extract only a fixed exception class
        # for diagnostics; never copy its message, SQL parameters or credentials.
        import re

        code = "fixture_exec_failed"
        root = getattr(tool, "root", None)
        if isinstance(root, Path):
            paths = sorted(
                root.glob("backup-diagnostic-*.private"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if paths:
                raw_error = (
                    paths[0].read_bytes()[:65536].decode("utf-8", errors="replace")
                )
                names = re.findall(
                    r"(?m)^(?:[A-Za-z_][A-Za-z0-9_]*\.)*([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)):",
                    raw_error,
                )
                allowed = {
                    "ModuleNotFoundError",
                    "ImportError",
                    "SyntaxError",
                    "EOFError",
                    "JSONDecodeError",
                    "PermissionError",
                    "ValueError",
                    "TypeError",
                }
                if names and names[-1] in allowed:
                    code = "fixture_exec_" + names[-1]
        raise FixtureFailure(code) from None
    try:
        lines = [
            line[len(b"CAPACITY174:") :]
            for line in raw.splitlines()
            if line.startswith(b"CAPACITY174:")
        ]
        if len(lines) != 1:
            raise ValueError("Invalid frame count")
        result = json.loads(lines[0])
    except (ValueError, TypeError):
        raise FixtureFailure("fixture_output_invalid") from None
    if isinstance(result, dict) and "fixture_error" in result:
        allowed = {
            "invalid_fixture_context",
            "marker_mismatch",
            "identity_collision",
            "IntegrityError",
            "InvalidRequestError",
            "ProgrammingError",
            "OperationalError",
            "DBAPIError",
            "ValueError",
            "RuntimeError",
            "OSError",
            "JSONDecodeError",
            "fixture_failed",
        }
        code = result["fixture_error"]
        if type(code) is not str or code not in allowed:
            code = "fixture_failed"
        raise FixtureFailure(code)
    return result


class RiderClient(bench.Client):
    def __init__(self, port, session, foreign_order):
        super().__init__(port)
        self.session = session
        self.foreign_path = "/api/v1/orders/" + foreign_order
        self.token = session["access_token"]

    def allowed_paths(self):
        return set(PATHS.values()) | {"/api/v1/auth/me", self.foreign_path}

    def sample(self, name):
        started = time.perf_counter()
        try:
            status, body, error = self.request(PATHS[name])
            s = self.session
            if error is None:
                if name == "profile":
                    valid = (
                        isinstance(body, dict)
                        and body.get("id") == s["rider_id"]
                        and body.get("user_id") == s["user_id"]
                        and body.get("status") == "ACTIVO"
                        and body.get("is_online") is True
                    )
                else:
                    valid = (
                        roles.valid_owned_page(body, s["rider_id"])
                        and body["total"] == 1
                        and len(body["items"]) == 1
                        and body["items"][0]["id"] == s["order_id"]
                    )
                if not valid:
                    error = "invalid_owner_scope"
        except Exception:
            status, error = None, "transport"
        return {
            "endpoint": name,
            "slot": self.session["slot"],
            "status": status,
            "error": error,
            "milliseconds": round((time.perf_counter() - started) * 1000, 3),
        }


def validate_sessions(sessions):
    if not isinstance(sessions, list) or len(sessions) != COUNT:
        raise ValueError("Se requieren50 sesiones distintas")
    if any(
        not isinstance(s, dict)
        or set(s) != {"slot", "user_id", "rider_id", "order_id", "access_token"}
        for s in sessions
    ):
        raise ValueError("Formato de sesión de prueba inválido")
    if [s["slot"] for s in sessions] != list(range(COUNT)) or any(
        type(s["slot"]) is not int for s in sessions
    ):
        raise ValueError("Índices de sesión inválidos")
    for field in ["user_id", "rider_id", "order_id"]:
        if (
            any(not roles.valid_id(s[field]) for s in sessions)
            or len({s[field] for s in sessions}) != COUNT
        ):
            raise ValueError("Identidades de prueba repetidas o inválidas")
    if (
        any(
            type(s["access_token"]) is not str or not s["access_token"]
            for s in sessions
        )
        or len({s["access_token"] for s in sessions}) != COUNT
    ):
        raise ValueError("Credenciales de prueba distintas requeridas")


def stage(clients, workers, rounds):
    active = peak = 0
    lock = threading.Lock()
    samples = []

    def sample(pair):
        nonlocal active, peak
        client, name = pair
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            return client.sample(name)
        finally:
            with lock:
                active -= 1

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for _ in range(rounds):
            # Every round covers both endpoints for all50 identities. Do not
            # confuse configured workers with observed overlapping client calls.
            for name in PATHS:
                samples.extend(executor.map(sample, [(c, name) for c in clients]))
    elapsed = time.perf_counter() - started
    return {
        "configured_workers": workers,
        "rounds": rounds,
        "observed_peak_client_calls": peak,
        **bench.summarize(samples, elapsed),
        "endpoints": {
            name: bench.summarize(
                [s for s in samples if s["endpoint"] == name], elapsed
            )
            for name in PATHS
        },
        "samples": samples,
    }


def measure(tool, sessions, rounds, max_p95_ms):
    validate_sessions(sessions)
    clients = [
        RiderClient(tool.source["api_port"], s, sessions[(i + 1) % COUNT]["order_id"])
        for i, s in enumerate(sessions)
    ]
    # These are live JWT-authenticated sessions with persisted users/profiles.
    # Fixture JWT issuance is explicit: login latency and login bursts are excluded.
    for client in clients:
        status, body, error = client.request("/api/v1/auth/me")
        if (
            error
            or status != 200
            or not isinstance(body, dict)
            or body.get("id") != client.session["user_id"]
            or body.get("role") != "REPARTIDOR"
        ):
            raise ValueError("Identidad HTTP no coincide con la sesión de prueba")
    denied = [client.request(client.foreign_path)[0] for client in clients]
    stages = [stage(clients, 1, 1), stage(clients, COUNT, rounds)]
    violations = [
        {"workers": s["configured_workers"], "endpoint": name}
        for s in stages
        for name, stats in s["endpoints"].items()
        if max_p95_ms is not None
        and stats["successful_latency_ms"] is not None
        and stats["successful_latency_ms"]["p95"] > max_p95_ms
    ]
    profile_samples = [
        sample
        for stage in stages
        for sample in stage["samples"]
        if sample["endpoint"] == "profile"
    ]
    order_samples = [
        sample
        for stage in stages
        for sample in stage["samples"]
        if sample["endpoint"] == "owned_orders"
    ]
    profiles_valid = all(sample["error"] is None for sample in profile_samples)
    orders_valid = all(sample["error"] is None for sample in order_samples)
    return {
        "authenticated_accounts": COUNT,
        "distinct_http_identities_verified": True,
        "fifty_rider_sessions_verified": True,
        "nonempty_owned_order_per_rider": orders_valid,
        "online_active_profiles": COUNT if profiles_valid else 0,
        "foreign_order_checks": {
            "requests": COUNT,
            "expected_status": 403,
            "statuses": denied,
            "all_denied": all(s == 403 for s in denied),
        },
        "latency_objective": {
            "max_p95_ms": max_p95_ms,
            "basis": "successful_samples_per_endpoint_per_stage",
            "scope": "laboratory_only",
            "violations": violations,
        },
        "stages": stages,
        "passed": all(s == 403 for s in denied)
        and not violations
        and all(s["failed"] == 0 for s in stages),
    }


def run(tool, rounds=3, max_p95_ms=None):
    validate_options(rounds, max_p95_ms)
    image = bench.verify_target(tool)
    before = snapshot(tool)
    run_id = str(uuid4())
    report = {
        "version": 1,
        "scope": "local_fifty_authenticated_riders",
        "measured_at_utc": datetime.now(timezone.utc).isoformat(),
        "api_image_id": image,
        "workload": {
            "riders": COUNT,
            "rounds": rounds,
            "paths": PATHS,
            "max_workers": COUNT,
            "measured_requests": 100 * (1 + rounds),
            "identity_reads": COUNT,
            "foreign_order_reads": COUNT,
            "login_requests": 0,
            "fixture_jwt_issuance": True,
            "includes_login_latency": False,
            "business_writes": False,
            "representative_production_data": False,
            "sustained_load": False,
        },
        "production_capacity_verified": False,
        "passed": False,
    }
    try:
        sessions = fixture_command(tool, "seed", run_id)["sessions"]
        report.update(measure(tool, sessions, rounds, max_p95_ms))
    except FixtureFailure as error:
        report.update(passed=False, scenario_error=error.code)
    except Exception:
        # Preserve a safe failure result, then clean up even a seed that committed
        # before its output was lost. No exception text, identities or tokens leak.
        report.update(passed=False, scenario_error="probe_failed")
    finally:
        try:
            clean = fixture_command(tool, "cleanup", run_id)
            report["fixtures_removed"] = (
                isinstance(clean, dict)
                and set(clean) == {"remaining_fixture_rows"}
                and type(clean["remaining_fixture_rows"]) is int
                and clean["remaining_fixture_rows"] == 0
            )
        except FixtureFailure as error:
            report["fixtures_removed"] = False
            report["cleanup_error"] = error.code
        except Exception:
            report["fixtures_removed"] = False
            report["cleanup_error"] = "cleanup_failed"
        try:
            after = snapshot(tool)
        except Exception:
            after = None
            report["snapshot_error"] = "unavailable"
        report.update(
            protected_tables=sorted(before),
            protected_snapshots={"before": before, "after": after},
            original_data_unchanged=before == after,
        )
        report["passed"] = (
            report["passed"] and report["fixtures_removed"] and before == after
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--max-p95-ms", type=int)
    parser.add_argument("--wait-request-window", action="store_true")
    args = parser.parse_args()
    validate_options(args.rounds, args.max_p95_ms)
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("No se sobrescriben informes existentes")
    tool = bench.recovery.Recovery()
    bench.verify_target(tool)
    if args.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    result = run(tool, args.rounds, args.max_p95_ms)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    bench.local_test.write_private(args.output, json.dumps(result, indent=2) + "\n")
    print("Ensayo de50 sesiones de prueba; aprobado:", result["passed"])
    if not result["passed"]:
        raise SystemExit("Ensayo fallido; revisar informe privado sin credenciales")


if __name__ == "__main__":
    main()
