"""Independent protocol/transport checks for fixed low-cardinality observations."""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

from scripts import check_operational_http_metrics as probe
from backend.app.core.operational_http_contract import BUCKETS, ENDPOINTS, OUTCOMES


def body():
    lines = [f"# TYPE {probe.PREFIX}{name} {kind}" for name,kind in probe.TYPES.items()]
    for endpoint in ENDPOINTS:
        for outcome in OUTCOMES:
            labels=f'endpoint="{endpoint}",outcome="{outcome}"'
            count=3 if outcome=="success" else 0
            for name,value in (("requests_total",count),("duration_seconds_count",count),
                               ("duration_seconds_sum",count/10)):
                lines.append(f"{probe.PREFIX}{name}{{{labels}}} {value}")
            for boundary in [*(str(float(v)) for v in BUCKETS),"+Inf"]:
                labels=f'endpoint="{endpoint}",le="{boundary}",outcome="{outcome}"'
                value=count if boundary=="+Inf" or float(boundary)>=0.1 else 0
                lines.append(f"{probe.PREFIX}duration_seconds_bucket{{{labels}}} {value}")
    lines.append(probe.PREFIX+"observation_failures_total 0")
    return ("\n".join(lines)+"\n").encode()


class OperationalHTTPProbeTests(unittest.TestCase):
    def test_complete_observation_has_no_acceptance_or_client_latency_claim(self):
        result=probe.parse_metrics(body(),require_observed=True)
        self.assertEqual(set(result["observations"]),set(ENDPOINTS))
        self.assertEqual(result["observations"]["profile"]["success"]["requests"],3)
        self.assertFalse(result["production_capacity_verified"])
        self.assertFalse(result["changes_readiness"])
        self.assertFalse(result["client_latency_verified"])
        self.assertTrue(result["read_only"])

    def test_zero_traffic_is_distinct_from_observed_success(self):
        empty=body().replace(b" 3\n",b" 0\n").replace(b" 0.3",b" 0.0")
        # Avoid relying on binary formatting of 3/10.
        empty=empty.replace(b" 0.30000000000000004",b" 0")
        probe.parse_metrics(empty)
        with self.assertRaises(ValueError): probe.parse_metrics(empty,require_observed=True)

    def test_created_gauges_are_optional_bounded_and_cannot_add_identity_labels(self):
        raw=body()+f"# TYPE {probe.PREFIX}requests_created gauge\n".encode()
        raw+=f'{probe.PREFIX}requests_created{{endpoint="profile",outcome="success"}} 123\n'.encode()
        probe.parse_metrics(raw)
        with self.assertRaises(ValueError): probe.parse_metrics(raw+raw.splitlines()[-1]+b"\n")
        bad=raw.replace(b'endpoint="profile",outcome="success"} 123',b'identity="PRIVATE"} 123')
        with self.assertRaises(ValueError) as raised: probe.parse_metrics(bad)
        self.assertNotIn("PRIVATE",str(raised.exception))

    def test_duplicate_missing_unknown_or_nonfinite_samples_are_rejected(self):
        original=body()
        line=next(l for l in original.splitlines() if b"requests_total{" in l)
        changes=[
            original+line+b"\n",
            original.replace(line+b"\n",b""),
            original.replace(b"# TYPE "+probe.PREFIX.encode()+b"requests_total counter",b"# TYPE "+probe.PREFIX.encode()+b"requests_total gauge"),
            original.replace(line,line.rsplit(b" ",1)[0]+b" NaN"),
            original.replace(line,line.rsplit(b" ",1)[0]+b" true"),
            original.replace(b'endpoint="profile"',b'identity="PRIVATE"'),
            original+b"delivery360_operational_http_unreviewed_total 1\n",
            original.replace(b"observation_failures_total 0",b"observation_failures_total 1"),
        ]
        for raw in changes:
            with self.subTest(size=len(raw)),self.assertRaises(ValueError):
                probe.parse_metrics(raw)

    def test_histogram_counters_buckets_and_sum_must_be_coherent(self):
        original=body()
        key=b'duration_seconds_count{endpoint="profile",outcome="success"} 3'
        with self.assertRaises(ValueError):
            probe.parse_metrics(original.replace(key,key[:-1]+b"2"))
        key=b'duration_seconds_bucket{endpoint="profile",le="1.0",outcome="success"} 3'
        with self.assertRaises(ValueError):
            probe.parse_metrics(original.replace(key,key[:-1]+b"4"))
        key=b'duration_seconds_bucket{endpoint="profile",le="+Inf",outcome="success"} 3'
        with self.assertRaises(ValueError):
            probe.parse_metrics(original.replace(key,key[:-1]+b"2"))

    def test_invalid_encoding_and_oversized_body_are_rejected(self):
        for raw in (b"",b"\xff",b"x"*(probe.MAX_BODY+1),None):
            with self.subTest(kind=type(raw).__name__),self.assertRaises(ValueError):
                probe.parse_metrics(raw)

    def test_destination_validation_happens_before_transport(self):
        for base in ("https://127.0.0.1:8000","http://foreign.invalid:8000",
                     "http://127.0.0.1:8000/path","http://user:pass@localhost:8000"):
            with patch.object(probe,"build_opener") as opener:
                with self.assertRaises(ValueError): probe.probe(base)
                opener.assert_not_called()

    def test_real_loopback_scrape_sends_no_credentials_and_does_not_follow_redirects(self):
        captured=[]
        state={"redirect":False}
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                captured.append((self.path,dict(self.headers)))
                self.send_response(302 if state["redirect"] else 200)
                self.send_header("Content-Type","text/plain; version=0.0.4")
                self.send_header("Cache-Control","no-store")
                self.send_header("Location","http://foreign.invalid/private")
                self.end_headers()
                if not state["redirect"]: self.wfile.write(body())
            def log_message(self,*args): pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try:
            base=f"http://127.0.0.1:{server.server_port}"
            result=probe.probe(base,require_observed=True)
            self.assertTrue(result["read_only"])
            self.assertEqual(captured[0][0],"/metrics")
            self.assertNotIn("Authorization",captured[0][1])
            self.assertNotIn("Cookie",captured[0][1])
            state["redirect"]=True
            with self.assertRaises(HTTPError): probe.probe(base)
            self.assertEqual(len(captured),2)
        finally:
            server.shutdown(); server.server_close(); thread.join(2)


if __name__=="__main__": unittest.main()
