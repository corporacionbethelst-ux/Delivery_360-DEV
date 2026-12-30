"""Bounded HTTPS checks for the explicitly selected deployment host.

Follows no redirects; sends no credentials; returns no bodies, cookies or headers.
"""
import argparse
import http.client
import json
from pathlib import Path
import re
import ssl

if __package__:
    from .deployment_review import write_new
    from .release import NAMESPACES, validate_target_host
else:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.deployment_review import write_new
    from scripts.release import NAMESPACES, validate_target_host

ERROR = "Public deployment verification failed; check TLS and the selected host."
MAX_BODY = 16 * 1024
TIMEOUT_SECONDS = 15


def probe(environment, host, revision, *, connection_factory=None):
    validate_target_host(environment, host)
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError(ERROR)
    factory = http.client.HTTPSConnection if connection_factory is None else connection_factory
    statuses = {}
    try:
        context = ssl.create_default_context()
        for name, path, expected, content_type in (
            ("login", "/login", 200, "text/html"),
            ("auth_me", "/api/v1/auth/me", 401, "application/json"),
        ):
            connection = factory(host, port=443, timeout=TIMEOUT_SECONDS, context=context)
            try:
                connection.request("GET", path, headers={
                    "Accept": content_type, "Cache-Control": "no-cache",
                })
                response = connection.getresponse()
                if response.status != expected or (
                    response.getheader("Content-Type", "").split(";")[0].strip().lower()
                    != content_type
                ):
                    raise ValueError(ERROR)
                body = response.read(MAX_BODY + 1)
                if name == "login":
                    prefix = body[:4096].lstrip().lower()
                    if not (prefix.startswith(b"<!doctype html") or prefix.startswith(b"<html")):
                        raise ValueError(ERROR)
                else:
                    if len(body) > MAX_BODY:
                        raise ValueError(ERROR)
                    value = json.loads(body.decode("utf-8"))
                    if not isinstance(value, dict) or not isinstance(value.get("detail"), str) or not value["detail"]:
                        raise ValueError(ERROR)
                statuses[name] = response.status
            finally:
                connection.close()
    except (OSError, ValueError, TypeError, http.client.HTTPException, RecursionError):
        raise ValueError(ERROR) from None
    return {
        "schema": 1, "scope": "public_deployment_probe",
        "environment": environment, "host": host, "declared_revision": revision,
        "statuses": statuses, "tls_verified": True, "redirects_followed": False,
        "authenticated_requests": False, "production_accepted": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=NAMESPACES, required=True)
    for name in ("host", "revision", "output"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        result = probe(args.environment, args.host, args.revision)
        write_new(args.output, result)
    except (OSError, ValueError, TypeError, UnicodeError):
        parser.exit(1, ERROR + "\n")
    print("Public HTTPS boundary verified; authenticated acceptance remains pending.")


if __name__ == "__main__":
    main()
