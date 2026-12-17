"""Read password pool telemetry from an explicit loopback test backend only."""

import argparse
from decimal import Decimal, InvalidOperation
import json
import re
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

PREFIX = "delivery360_password_work_"
MAX_BODY = 256 * 1024
FIELDS = {
    "capacity": "gauge",
    "reserved": "gauge",
    "running": "gauge",
    "queued": "gauge",
    "admitted_total": "counter",
    "rejected_total": "counter",
    "completed_total": "counter",
    "failed_total": "counter",
    "withdrawn_total": "counter",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def local_base(value):
    try:
        target = urlparse(value)
        valid = (
            target.scheme == "http"
            and target.hostname in {"127.0.0.1", "localhost"}
            and target.port is not None
            and 1 <= target.port <= 65535
            and target.username is None
            and target.password is None
            and target.path in {"", "/"}
            and not target.query
            and not target.fragment
        )
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise ValueError("Explicit plain loopback test URL required")
    return value.rstrip("/")


def parse_metrics(body):
    if not isinstance(body, bytes) or len(body) > MAX_BODY:
        raise ValueError("Invalid metrics body")
    values, types = {}, {}
    try:
        for line in body.decode("utf-8").splitlines():
            if line.startswith("# TYPE " + PREFIX):
                match = re.fullmatch(
                    r"# TYPE " + PREFIX + r"([a-z_]+) (gauge|counter)", line
                )
                if not match or match[1] in types:
                    raise ValueError("Invalid family")
                types[match[1]] = match[2]
            elif line.startswith(PREFIX):
                match = re.fullmatch(PREFIX + r"([a-z_]+) ([^\s]+)", line)
                if not match or match[1] not in FIELDS or match[1] in values:
                    raise ValueError("Invalid sample")
                value = Decimal(match[2])
                if (
                    not value.is_finite()
                    or not 0 <= value <= 2**53
                    or value != value.to_integral_value()
                ):
                    raise ValueError("Invalid sample")
                values[match[1]] = int(value)
    except (UnicodeError, InvalidOperation):
        raise ValueError("Invalid metrics body") from None
    if set(values) != set(FIELDS) or types != FIELDS:
        raise ValueError("Missing or unexpected password metric families")
    if not (
        1 <= values["capacity"] <= 32
        and values["reserved"] <= values["capacity"]
        and values["reserved"] == values["running"] + values["queued"]
        and values["admitted_total"]
        == values["reserved"] + values["completed_total"] + values["withdrawn_total"]
        and values["failed_total"] <= values["completed_total"]
    ):
        raise ValueError("Incoherent password pool observation")
    return values


def probe(base):
    base = local_base(base)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    # No authorization, body, redirects, retries, password work or business writes.
    request = Request(base + "/metrics", method="GET")
    with opener.open(request, timeout=4) as response:
        if (
            response.code != 200
            or not response.headers.get("Content-Type", "").startswith("text/plain")
            or response.headers.get("Cache-Control") != "no-store"
        ):
            raise ValueError("Unexpected metrics response")
        values = parse_metrics(response.read(MAX_BODY + 1))
    return dict(
        version=1, password_pool_metrics_verified=True, read_only=True, samples=values
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    args = parser.parse_args()
    try:
        result = probe(args.base_url)
    except Exception:
        # Never reflect response bodies, credentials, URLs or transport exceptions.
        raise SystemExit("Password pool metrics check failed") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
