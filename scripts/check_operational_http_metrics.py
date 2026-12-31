"""One read-only loopback scrape of bounded private operational process metrics."""
import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
from urllib.request import ProxyHandler, Request, build_opener

if __package__:
    from .check_password_metrics import NoRedirect, local_base
    from .report_io import write_report
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.check_password_metrics import NoRedirect, local_base
    from scripts.report_io import write_report

from backend.app.core.operational_http_contract import BUCKETS, ENDPOINTS, OUTCOMES

PREFIX = "delivery360_operational_http_"
MAX_BODY = 128 * 1024
ERROR = "Operational HTTP metrics rejected; private details omitted."
TYPES = {"requests_total": "counter", "duration_seconds": "histogram",
         "observation_failures_total": "counter"}
CREATED = {"requests_created", "duration_seconds_created", "observation_failures_created"}


def number(raw, *, integer=False):
    if not isinstance(raw, str) or len(raw) > 40:
        raise ValueError(ERROR)
    value = Decimal(raw)
    if not value.is_finite() or not 0 <= value <= 2**53:
        raise ValueError(ERROR)
    if integer and value != value.to_integral_value():
        raise ValueError(ERROR)
    return int(value) if integer else float(value)


def parse_metrics(body, *, require_observed=False):
    if not isinstance(body, bytes) or not body or len(body) > MAX_BODY:
        raise ValueError(ERROR)
    types, samples, created = {}, {}, set()
    try:
        for line in body.decode("utf-8").splitlines():
            if line.startswith("# TYPE " + PREFIX):
                family, kind = line[len("# TYPE " + PREFIX):].split(" ")
                allowed = {**TYPES, **{name:"gauge" for name in CREATED}}
                if family in types or family not in allowed or allowed[family] != kind:
                    raise ValueError(ERROR)
                types[family] = kind
            elif line.startswith(PREFIX):
                match = re.fullmatch(
                    re.escape(PREFIX) + r"([a-z_]+)(?:\{([^{}]+)\})? ([^\s]+)", line
                )
                if not match:
                    raise ValueError(ERROR)
                name, encoded, value = match.groups()
                labels = {}
                if encoded:
                    for pair in encoded.split(","):
                        label = re.fullmatch(r'(endpoint|outcome|le)="([a-z_0-9.+Ifn]+)"', pair)
                        if not label or label[1] in labels:
                            raise ValueError(ERROR)
                        labels[label[1]] = label[2]
                if name in ("requests_created", "duration_seconds_created",
                            "observation_failures_created"):
                    number(value)
                    key = (name, tuple(sorted(labels.items())))
                    if key in created: raise ValueError(ERROR)
                    created.add(key)
                    if name == "observation_failures_created":
                        if labels: raise ValueError(ERROR)
                    elif set(labels) != {"endpoint","outcome"} or labels["endpoint"] not in ENDPOINTS or labels["outcome"] not in OUTCOMES:
                        raise ValueError(ERROR)
                    continue
                key = (name, tuple(sorted(labels.items())))
                if key in samples:
                    raise ValueError(ERROR)
                samples[key] = number(value, integer=name != "duration_seconds_sum")
        if {key:value for key,value in types.items() if key not in CREATED} != TYPES or len(samples) != 1 + len(ENDPOINTS)*len(OUTCOMES)*(4+len(BUCKETS)):
            raise ValueError(ERROR)
        expected = set()
        observations = {}
        for endpoint in ENDPOINTS:
            observations[endpoint] = {}
            for outcome in OUTCOMES:
                labels = {"endpoint":endpoint, "outcome":outcome}
                def sample(name, extra=None):
                    key = (name, tuple(sorted({**labels, **(extra or {})}.items())))
                    expected.add(key)
                    return samples[key]
                count = sample("requests_total")
                if count != sample("duration_seconds_count"):
                    raise ValueError(ERROR)
                seconds = sample("duration_seconds_sum")
                previous = 0
                within = None
                for boundary in [*(str(float(v)) for v in BUCKETS), "+Inf"]:
                    bucket = sample("duration_seconds_bucket", {"le":boundary})
                    if not previous <= bucket <= count:
                        raise ValueError(ERROR)
                    previous = bucket
                    if boundary == "1.0": within = bucket
                if previous != count or (count == 0 and seconds != 0):
                    raise ValueError(ERROR)
                observations[endpoint][outcome] = {
                    "requests":count, "within_one_server_second":within,
                    "server_seconds_sum":seconds,
                }
        expected.add(("observation_failures_total", ()))
        failures = samples[("observation_failures_total", ())]
        if set(samples) != expected or failures != 0:
            raise ValueError(ERROR)
        if require_observed and any(
            observations[e]["success"]["requests"] < 1 for e in ENDPOINTS
        ):
            raise ValueError(ERROR)
    except (ValueError, TypeError, KeyError, UnicodeError, InvalidOperation):
        raise ValueError(ERROR) from None
    return {
        "schema":1, "scope":"operational_http_process_observation",
        "observations":observations, "observation_failures":failures,
        "read_only":True, "client_latency_verified":False,
        "production_capacity_verified":False, "changes_readiness":False,
    }


def probe(base, *, require_observed=False):
    base = local_base(base)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    request = Request(base + "/metrics", method="GET")
    with opener.open(request, timeout=4) as response:
        if response.code != 200 or not response.headers.get(
            "Content-Type",""
        ).startswith("text/plain") or response.headers.get("Cache-Control") != "no-store":
            raise ValueError(ERROR)
        return parse_metrics(response.read(MAX_BODY+1), require_observed=require_observed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--require-observed", action="store_true")
    args = parser.parse_args()
    try:
        result = probe(args.base_url, require_observed=args.require_observed)
        write_report(args.output, result)
    except Exception:
        parser.exit(1, ERROR + "\n")
    print("Private process observations verified; client SLO remains independently measured.")


if __name__ == "__main__":
    main()
