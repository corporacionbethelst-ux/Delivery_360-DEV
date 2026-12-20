"""Exercise quotas on two explicitly isolated loopback APIs; no valid business body."""

import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import sys
from time import monotonic
import re
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener

if __package__:
    from .check_password_metrics import MAX_BODY, NoRedirect, local_base, parse_metrics
else:
    from check_password_metrics import MAX_BODY, NoRedirect, local_base, parse_metrics


def require(condition):
    if not condition:
        raise ValueError("Unexpected isolated rate observation")


class ProbeFailure(ValueError):
    """Only fixed stages and request coordinates; never payloads or transport text."""

    def __init__(self, phase, stage, pair):
        super().__init__("Unexpected isolated rate observation")
        self.report = dict(
            version=1,
            error="SHARED_RATE_OBSERVATION_FAILED",
            phase=phase,
            stage=stage,
            current=pair.current,
            requests=[
                {k: row[k] for k in ("target", "method", "path", "status")}
                for row in pair.requests
            ],
            quota_retries=0,
            credentials_sent=False,
        )


def validate_reset_progress(resets, started, finished, window):
    """Sliding reset timestamps may advance at a second boundary during the burst."""
    require(type(started) in (int, float) and type(finished) in (int, float))
    require(math.isfinite(started) and math.isfinite(finished))
    require(type(window) is int and window > 0)
    elapsed = finished - started
    require(0 <= elapsed < window)
    require(bool(resets) and all(type(value) is int and value > 0 for value in resets))
    require(all(a <= b for a, b in zip(resets, resets[1:])))
    span = resets[-1] - resets[0]
    require(span <= math.ceil(elapsed))
    return dict(
        elapsed_seconds=elapsed, reset_span_seconds=span, monotonic_reset_verified=True
    )


def validate_processes(before, after):
    """Validate selected Docker facts only; never inspect environments or secrets."""
    fields = {
        "container",
        "pid",
        "started_at",
        "restarts",
        "image",
        "uid",
        "running",
        "read_only",
        "cap_drop",
        "security_opt",
        "host_ip",
        "host_port",
    }
    require(
        isinstance(before, list)
        and isinstance(after, list)
        and len(before) == len(after) == 2
    )
    for snapshot in [before, after]:
        for item in snapshot:
            require(isinstance(item, dict) and set(item) == fields)
            require(re.fullmatch(r"[a-f0-9]{64}", item["container"]) is not None)
            require(type(item["pid"]) is int and item["pid"] > 0)
            require(isinstance(item["started_at"], str) and bool(item["started_at"]))
            require(
                datetime.fromisoformat(item["started_at"].replace("Z", "+00:00")).tzinfo
                is not None
            )
            require(type(item["restarts"]) is int and item["restarts"] == 0)
            require(re.fullmatch(r"sha256:[a-f0-9]{64}", item["image"]) is not None)
            require(type(item["uid"]) is int and item["uid"] == 10001)
            require(item["running"] is True and item["read_only"] is True)
            require(item["cap_drop"] == ["ALL"])
            require(
                isinstance(item["security_opt"], list)
                and any(
                    option in {"no-new-privileges", "no-new-privileges:true"}
                    for option in item["security_opt"]
                )
            )
            require(item["host_ip"] == "127.0.0.1")
            require(type(item["host_port"]) is int)
        require(
            len({x["container"] for x in snapshot})
            == len({x["pid"] for x in snapshot})
            == 2
        )
        require(len({x["image"] for x in snapshot}) == 1)
        require({x["host_port"] for x in snapshot} == {8074, 8075})
    require(before == after)
    return dict(
        version=1,
        distinct_containers=2,
        distinct_primary_processes=2,
        same_image=True,
        api_restarts=0,
        nonroot_readonly_restrictions_verified=True,
    )


def validate_shutdown(before, after):
    """Link graceful stop facts to the already verified isolated API processes."""
    validate_processes(before, before)
    require(isinstance(after, list) and len(after) == 2)
    expected = {row["container"]: row for row in before}
    fields = {
        "container",
        "pid",
        "image",
        "started_at",
        "finished_at",
        "restarts",
        "running",
        "exit_code",
        "oom_killed",
        "runtime_error",
        "graceful_shutdown_complete",
        "server_process_finished",
    }
    require(all(isinstance(row, dict) and set(row) == fields for row in after))
    require({row["container"] for row in after} == set(expected))
    for row in after:
        original = expected[row["container"]]
        require(
            row["image"] == original["image"]
            and row["started_at"] == original["started_at"]
        )
        require(type(row["pid"]) is int and row["pid"] == 0)
        require(
            row["running"] is False
            and row["oom_killed"] is False
            and row["runtime_error"] is False
        )
        require(
            type(row["restarts"]) is int
            and row["restarts"] == original["restarts"] == 0
        )
        require(type(row["exit_code"]) is int and row["exit_code"] in {0, 143})
        require(
            row["graceful_shutdown_complete"] is True
            and row["server_process_finished"] is True
        )
        finished = datetime.fromisoformat(row["finished_at"].replace("Z", "+00:00"))
        started = datetime.fromisoformat(row["started_at"].replace("Z", "+00:00"))
        require(finished.tzinfo is not None and finished >= started)
    return dict(
        version=1,
        api_processes=2,
        graceful_stops=2,
        no_forced_kill=True,
        no_oom=True,
        api_restarts=0,
        original_processes_verified=True,
    )


def integer(headers, name, *, positive=False):
    entries = headers.get_all(name, [])
    require(len(entries) == 1 and re.fullmatch(r"[0-9]{1,16}", entries[0]) is not None)
    value = int(entries[0])
    require(int(positive) <= value <= 2**53)
    return value


class PairProbe:
    def __init__(self, bases):
        require(len(bases) == 2)
        self.bases = [local_base(value) for value in bases]
        require(len({urlparse(base).port for base in self.bases}) == 2)
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
        self.requests = []
        self.current = None

    def request(self, target, path, *, post=False, text=False):
        request = Request(
            self.bases[target] + path,
            data=b"{" if post else None,
            headers={"Content-Type": "application/json"} if post else {},
            method="POST" if post else "GET",
        )
        self.current = dict(
            target=target, method=request.method, path=path, status=None
        )
        try:
            response = self.opener.open(request, timeout=4)
        except HTTPError as error:
            response = error
        with response:
            self.current["status"] = response.code
            raw = response.read(MAX_BODY + 1)
            require(len(raw) <= MAX_BODY)
            content_type = response.headers.get("Content-Type", "")
            require(
                content_type.startswith("text/plain" if text else "application/json")
            )
            body = raw if text else json.loads(raw)
            self.requests.append(
                dict(
                    target=target,
                    method=request.method,
                    path=path,
                    status=response.code,
                )
            )
            return response.code, body, response.headers

    def health(self, redis_up):
        snapshots = []
        for target in range(2):
            status, body, _ = self.request(target, "/health/ready")
            require(status == (200 if redis_up else 503))
            require(
                isinstance(body, dict)
                and body.get("checks") == dict(database=True, redis=redis_up)
            )
            require(self.request(target, "/health/live")[0] == 200)
            status, raw, headers = self.request(target, "/metrics", text=True)
            require(status == 200 and headers.get("Cache-Control") == "no-store")
            snapshots.append(parse_metrics(raw))
        return snapshots

    def attempt(
        self, target, path, limit, remaining, window, *, denied=False, outage=False
    ):
        status, body, headers = self.request(target, path, post=True)
        require(status == (429 if denied else 422))
        require(integer(headers, "X-RateLimit-Limit", positive=True) == limit)
        require(integer(headers, "X-RateLimit-Remaining") == remaining)
        reset = integer(headers, "X-RateLimit-Reset", positive=True)
        require(isinstance(body, dict))
        if denied:
            retry = integer(headers, "Retry-After", positive=True)
            require(retry == 1 if outage else retry <= window)
            error = body.get("error")
            require(
                isinstance(error, dict) and error.get("code") == "RATE_LIMIT_EXCEEDED"
            )
            for name, expected in [
                ("limit", limit),
                ("remaining", 0),
                ("reset_at", reset),
                ("retry_after", retry),
            ]:
                require(type(error.get(name)) is int and error[name] == expected)
            self.requests[-1]["error_code"] = error["code"]
        else:
            require("Retry-After" not in headers)
        self.requests[-1].update(limit=limit, remaining=remaining, reset=reset)
        if denied:
            self.requests[-1]["retry_after"] = retry
        return reset


def probe(bases, phase, *, allow_isolated_rate_test=False):
    require(allow_isolated_rate_test is True)
    require(phase in {"available", "outage", "recovered"})
    pair = PairProbe(bases)
    try:
        stage = "health"
        snapshots = pair.health(phase != "outage")
        stage = "quota"
        reset_progress = None
        if phase == "outage":
            for target in range(2):
                # Register has not been spent in the available phase: a local fallback
                # would accept this malformed request instead of failing closed.
                for path, limit, window in [("login", 5, 60), ("register", 3, 300)]:
                    pair.attempt(
                        target,
                        "/api/v1/auth/" + path,
                        limit,
                        0,
                        window,
                        denied=True,
                        outage=True,
                    )
            admitted, rejected = 0, 4
        else:
            path, limit, window = (
                ("login", 5, 60)
                if phase == "available"
                else ("forgot-password", 2, 300)
            )
            path = "/api/v1/auth/" + path
            started = monotonic()
            resets = [
                pair.attempt(i % 2, path, limit, limit - i - 1, window)
                for i in range(limit)
            ]
            resets.extend(
                pair.attempt(i, path, limit, 0, window, denied=True) for i in range(2)
            )
            finished = monotonic()
            stage = "reset_progress"
            reset_progress = validate_reset_progress(resets, started, finished, window)
            admitted, rejected = limit, 2
    except Exception as error:
        raise ProbeFailure(phase, stage, pair) from error
    return dict(
        version=1,
        phase=phase,
        http_targets=2,
        malformed_body_only=True,
        credentials_sent=False,
        redirects=False,
        proxies=False,
        quota_retries=0,
        reset_progress=reset_progress,
        redis_available=phase != "outage",
        admitted_validation_rejections=admitted,
        quota_rejections=rejected,
        password_pool_snapshots=snapshots,
        requests=pair.requests,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", action="append", required=True)
    parser.add_argument(
        "--phase", choices=["available", "outage", "recovered"], required=True
    )
    parser.add_argument("--allow-isolated-rate-test", action="store_true")
    parser.add_argument("--failure-report", type=Path)
    args = parser.parse_args()
    try:
        result = probe(
            args.base_url,
            args.phase,
            allow_isolated_rate_test=args.allow_isolated_rate_test,
        )
    except Exception as error:
        record = (
            error.report
            if isinstance(error, ProbeFailure)
            else dict(
                version=1,
                error="SHARED_RATE_OBSERVATION_FAILED",
                phase=args.phase,
                stage="initialization",
                current=None,
                requests=[],
                quota_retries=0,
                credentials_sent=False,
            )
        )
        diagnostic = json.dumps(record, sort_keys=True) + "\n"
        sys.stderr.write(diagnostic)
        if args.failure_report is not None:
            try:
                with args.failure_report.open("x") as output:
                    output.write(diagnostic)
            except OSError:
                raise SystemExit(
                    "Isolated shared rate check failed; failure report unavailable"
                ) from None
        raise SystemExit("Isolated shared rate check failed") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
