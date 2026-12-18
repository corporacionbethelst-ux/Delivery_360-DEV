"""Read Redis lifecycle gauges from one explicit loopback test API."""

import argparse
from decimal import Decimal, InvalidOperation
import json
import re
from urllib.request import ProxyHandler, Request, build_opener

if __package__:
    from .check_password_metrics import MAX_BODY, NoRedirect, local_base
else:
    from check_password_metrics import MAX_BODY, NoRedirect, local_base

PREFIX = "delivery360_rate_limiter_redis_"
FIELDS = tuple(
    backend + "_" + name
    for backend in ("async", "sync")
    for name in (
        ["present", "pending", "capacity", "retired"]
        + (
            ["close_started", "close_completed", "close_failed"]
            if backend == "sync"
            else []
        )
    )
)


def parse_metrics(body):
    if not isinstance(body, bytes) or len(body) > MAX_BODY:
        raise ValueError("Invalid metrics body")
    values, types = {}, {}
    try:
        for line in body.decode("utf-8").splitlines():
            if line.startswith("# TYPE " + PREFIX):
                match = re.fullmatch(r"# TYPE " + PREFIX + r"([a-z_]+) gauge", line)
                if not match or match[1] in types or match[1] not in FIELDS:
                    raise ValueError("Invalid family")
                types[match[1]] = "gauge"
            elif line.startswith(PREFIX):
                match = re.fullmatch(PREFIX + r"([a-z_]+) ([^\s]+)", line)
                if not match or match[1] not in FIELDS or match[1] in values:
                    raise ValueError("Invalid sample")
                number = Decimal(match[2])
                if (
                    not number.is_finite()
                    or not 0 <= number <= 2**53
                    or number != number.to_integral_value()
                ):
                    raise ValueError("Invalid value")
                values[match[1]] = int(number)
    except (UnicodeError, InvalidOperation):
        raise ValueError("Invalid metrics body") from None
    if set(values) != set(FIELDS) or set(types) != set(FIELDS):
        raise ValueError("Missing lifecycle metrics")
    for backend in ["async", "sync"]:
        get = lambda field: values[backend + "_" + field]
        if get("present") not in (0, 1) or get("retired") not in (0, 1):
            raise ValueError("Invalid lifecycle flag")
        if not 0 <= get("pending") <= get("capacity") <= 512:
            raise ValueError("Invalid reservation bounds")
        if get("present"):
            if get("capacity") < 1:
                raise ValueError("Missing owner capacity")
        elif any(v for k, v in values.items() if k.startswith(backend + "_")):
            raise ValueError("Absent owner retains state")
    get = lambda field: values["sync_" + field]
    if any(
        get(f) not in (0, 1)
        for f in ["close_started", "close_completed", "close_failed"]
    ):
        raise ValueError("Invalid close flags")
    if get("close_started") and (not get("retired") or get("pending")):
        raise ValueError("Close overlaps active reservations")
    if get("close_completed") + get("close_failed") > 1 or (
        (get("close_completed") or get("close_failed")) and not get("close_started")
    ):
        raise ValueError("Invalid close outcome")
    return values


def probe(base, *, expect_async_owner=False):
    base = local_base(base)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(Request(base + "/metrics", method="GET"), timeout=4) as response:
        if (
            response.code != 200
            or not response.headers.get("Content-Type", "").startswith("text/plain")
            or response.headers.get("Cache-Control") != "no-store"
        ):
            raise ValueError("Unexpected metrics response")
        values = parse_metrics(response.read(MAX_BODY + 1))
    expected = {k: 0 for k in FIELDS}
    if expect_async_owner:
        expected.update(async_present=1, async_capacity=64)
    if values != expected:
        raise ValueError("Unexpected test API owner state")
    return dict(
        version=1, redis_lifecycle_metrics_verified=True, read_only=True, samples=values
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--expect-async-owner", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = probe(args.base_url, expect_async_owner=args.expect_async_owner)
    except Exception:
        raise SystemExit("Redis lifecycle metrics check failed") from None
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
