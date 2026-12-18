"""Observe one explicit local API without credentials or business mutations."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

if __package__:
    from .check_password_metrics import MAX_BODY, NoRedirect, local_base
    from .check_password_metrics import parse_metrics as password_metrics
    from .check_redis_rate_metrics import parse_metrics as redis_metrics
else:
    from check_password_metrics import MAX_BODY, NoRedirect, local_base
    from check_password_metrics import parse_metrics as password_metrics
    from check_redis_rate_metrics import parse_metrics as redis_metrics


def strict_json(body):
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("Duplicate field")
            value[key] = item
        return value

    return json.loads(body.decode("utf-8"), object_pairs_hook=unique)


def classify(live, readiness_code, readiness, metrics):
    """Interpret independent observations, never a global atomic snapshot or SLO."""
    if live != {"status": "alive"}:
        raise ValueError("Invalid liveness")
    if not isinstance(readiness, dict) or set(readiness) != {"status", "checks"}:
        raise ValueError("Invalid readiness")
    checks = readiness["checks"]
    if (
        not isinstance(checks, dict)
        or set(checks) != {"database", "redis"}
        or any(type(value) is not bool for value in checks.values())
    ):
        raise ValueError("Invalid dependency checks")
    ready = all(checks.values())
    if readiness_code != (200 if ready else 503) or readiness["status"] != (
        "ready" if ready else "not_ready"
    ):
        raise ValueError("Contradictory readiness")
    password, redis = password_metrics(metrics), redis_metrics(metrics)
    signals = []
    if not checks["database"]:
        signals.append("database_unavailable")
    if not checks["redis"]:
        signals.append("redis_unavailable")
    if password["reserved"] == password["capacity"]:
        signals.append("password_capacity_in_use")
    for owner in ["async", "sync"]:
        if redis[owner + "_present"]:
            if redis[owner + "_pending"] == redis[owner + "_capacity"]:
                signals.append("redis_" + owner + "_capacity_in_use")
            if redis[owner + "_retired"]:
                signals.append("redis_" + owner + "_retired")
    if redis["sync_close_failed"]:
        signals.append("redis_sync_close_failed")
    attention = bool(redis["async_retired"] or redis["sync_retired"])
    return dict(
        version=1,
        operational_snapshot_verified=True,
        read_only=True,
        scope="single_api_process",
        atomic=False,
        liveness=True,
        readiness=dict(status=readiness_code, **checks),
        state="not_ready" if not ready else "attention" if attention else "ready",
        signals=signals,
        password=password,
        redis=redis,
    )


def probe(base):
    base = local_base(base)
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def get(path, media, *, readiness=False):
        try:
            response = opener.open(Request(base + path, method="GET"), timeout=4)
        except HTTPError as error:
            if not readiness or error.code != 503:
                error.close()
                raise ValueError("Unexpected response") from None
            response = error
        with response:
            if (
                response.code not in ({200, 503} if readiness else {200})
                or response.headers.get("Content-Type", "")
                .split(";", 1)[0]
                .strip()
                .lower()
                != media
                or (
                    path != "/health/live"
                    and response.headers.get("Cache-Control") != "no-store"
                )
            ):
                raise ValueError("Unexpected response")
            body = response.read(MAX_BODY + 1)
            if len(body) > MAX_BODY:
                raise ValueError("Response too large")
            return response.code, body

    _, live = get("/health/live", "application/json")
    code, readiness = get("/health/ready", "application/json", readiness=True)
    _, metrics = get("/metrics", "text/plain")
    return classify(strict_json(live), code, strict_json(readiness), metrics)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--expect-redis-down", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = probe(args.base_url)
    except Exception:
        raise SystemExit("Operational snapshot failed") from None
    print(json.dumps(report, sort_keys=True))
    if args.expect_redis_down:
        valid = report["readiness"] == dict(status=503, database=True, redis=False)
        valid = valid and report["signals"] == ["redis_unavailable"]
    else:
        valid = report["state"] == "ready"
    if not valid:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
