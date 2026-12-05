"""Bounded reads using four real laboratory sessions; not production capacity."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from uuid import UUID

if __package__:
    from . import local_capacity_burst as burst
else:
    import local_capacity_burst as burst

bench = burst.bench
ROLES = ("SUPERADMIN", "GERENTE", "OPERADOR", "REPARTIDOR")
MANAGEMENT = "/api/v1/orders/page?limit=20&offset=0"
OWNED = "/api/v1/orders/my/page?limit=20&offset=0"
PROFILE = "/api/v1/riders/me"


def valid_id(value):
    try:
        return type(value) is str and str(UUID(value)) == value
    except ValueError:
        return False


class RoleClient(bench.Client):
    def allowed_paths(self):
        return {
            "/health/ready",
            "/api/v1/auth/login",
            "/api/v1/auth/me",
            MANAGEMENT,
            OWNED,
            PROFILE,
        }


def valid_owned_page(body, owner):
    return (
        valid_id(owner)
        and bench.valid_page("order_page", body)
        and body.get("owner_rider_id") == owner
        and all(
            row.get("rider_id") == row.get("assigned_rider_id") == owner
            for row in body["items"]
        )
    )


class Sampler:
    def __init__(self, clients, owner):
        self.clients, self.owner = clients, owner

    def sample(self, role):
        start = time.perf_counter()
        try:
            status, body, error = self.clients[role].request(
                OWNED if role == "REPARTIDOR" else MANAGEMENT
            )
            if error is None:
                valid = (
                    valid_owned_page(body, self.owner)
                    if role == "REPARTIDOR"
                    else bench.valid_page("order_page", body)
                )
                if not valid:
                    error = (
                        "invalid_owner_scope"
                        if role == "REPARTIDOR"
                        else "invalid_page"
                    )
        except Exception:
            status, error = None, "transport"
        return {
            "endpoint": role,
            "status": status,
            "error": error,
            "milliseconds": round((time.perf_counter() - start) * 1000, 3),
        }


def run(tool, max_p95_ms=None):
    bench.validate_options(3, 2, "operational-pages", max_p95_ms)
    image = bench.verify_target(tool)
    clients, identities = {}, {}
    for role in ROLES:
        client = bench.authenticated_client(tool, role, RoleClient)
        status, identity, error = client.request("/api/v1/auth/me")
        if (
            error
            or status != 200
            or not isinstance(identity, dict)
            or identity.get("role") != role
            or not valid_id(identity.get("id"))
            or identity["id"] in identities.values()
        ):
            raise ValueError(
                "Identidades de laboratorio distintas y verificadas requeridas"
            )
        identities[role] = identity["id"]
        clients[role] = client
    status, profile, error = clients["REPARTIDOR"].request(PROFILE)
    if (
        error
        or status != 200
        or not isinstance(profile, dict)
        or not valid_id(profile.get("id"))
        or profile.get("user_id") != identities["REPARTIDOR"]
    ):
        raise ValueError("El perfil de repartidor no coincide con su sesión")
    before = bench.snapshot(tool, "operational-pages")
    denied = []
    for role in ROLES:
        try:
            status, _, _ = clients[role].request(
                MANAGEMENT if role == "REPARTIDOR" else OWNED
            )
        except Exception:
            status = None
        denied.append(
            {
                "role": role,
                "expected_status": 403,
                "status": status,
                "passed": status == 403,
            }
        )
    sampler = Sampler(clients, profile["id"])
    stages = [burst.stage(sampler, workers, 12, ROLES) for workers in (1, 4)]
    after = bench.snapshot(tool, "operational-pages")
    violations = [
        {"configured_workers": s["configured_workers"], "role": role}
        for s in stages
        for role, stats in s["endpoints"].items()
        if max_p95_ms is not None
        and stats["successful_latency_ms"] is not None
        and stats["successful_latency_ms"]["p95"] > max_p95_ms
    ]
    return {
        "version": 1,
        "scope": "local_authenticated_role_reads",
        "measured_at_utc": datetime.now(timezone.utc).isoformat(),
        "api_image_id": image,
        "workload": {
            "roles": list(ROLES),
            "authenticated_accounts": 4,
            "distinct_identities_verified": True,
            "measured_requests": 24,
            "configured_workers": [1, 4],
            "requests_per_role_per_stage": 3,
            "paths": {
                role: OWNED if role == "REPARTIDOR" else MANAGEMENT for role in ROLES
            },
            "representative_production_data": False,
            "sustained_load": False,
        },
        "access_checks": denied,
        "rider_profile_bound_to_session": True,
        "latency_objective": {
            "max_p95_ms": max_p95_ms,
            "basis": "successful_samples_per_role_per_stage",
            "violations": violations,
        },
        "production_capacity_verified": False,
        "fifty_rider_sessions_verified": False,
        "includes_login_latency": False,
        "login_changes_auth_metadata": True,
        "protected_tables": sorted(before),
        "protected_snapshots": {"before": before, "after": after},
        "protected_data_unchanged": before == after,
        "stages": stages,
        "passed": before == after
        and all(r["passed"] for r in denied)
        and not violations
        and all(s["failed"] == 0 for s in stages),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-p95-ms", type=int)
    parser.add_argument("--wait-request-window", action="store_true")
    args = parser.parse_args()
    bench.validate_options(3, 2, "operational-pages", args.max_p95_ms)
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("No se sobrescriben informes existentes")
    tool = bench.recovery.Recovery()
    bench.verify_target(tool)
    if args.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    result = run(tool, args.max_p95_ms)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    bench.local_test.write_private(args.output, json.dumps(result, indent=2) + "\n")
    print(
        "Sesiones por rol verificadas; datos conservados:",
        result["protected_data_unchanged"],
    )
    if not result["passed"]:
        raise SystemExit("Ensayo fallido; revisar informe privado de roles")


if __name__ == "__main__":
    main()
