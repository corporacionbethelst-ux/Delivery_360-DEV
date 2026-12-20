"""Bounded preparation of public CI dependencies; never retries container startup."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

IMAGES = ("postgis/postgis:16-3.4", "redis:7-alpine")
ATTEMPTS = 3
TIMEOUT = 45
MAX_OUTPUT = 16384
TERMINAL = (
    "unauthorized",
    "authentication required",
    "denied",
    "pull access denied",
    "manifest unknown",
    "invalid reference",
    "x509",
    "certificate signed",
    "certificate verify",
    "no such host",
)
TRANSIENT = (
    "client.timeout",
    "timeout exceeded",
    "i/o timeout",
    "tls handshake timeout",
    "unexpected eof",
    "connection reset by peer",
    "temporary failure in name resolution",
    "toomanyrequests",
    "429 too many requests",
    "502 bad gateway",
    "503 service unavailable",
    "504 gateway timeout",
)


def execute(arguments):
    # Keep diagnostics private and bounded in memory; never print raw daemon output.
    with tempfile.TemporaryFile() as output:
        result = subprocess.run(
            arguments, stdout=output, stderr=output, timeout=TIMEOUT, check=False
        )
        output.seek(0)
        raw = output.read(MAX_OUTPUT + 1)
    if len(raw) > MAX_OUTPUT:
        raise ValueError("Dependency command output too large")
    return result.returncode, raw.decode("utf-8", errors="replace")


def retryable(message):
    if not isinstance(message, str):
        return False
    text = message.lower()
    return not any(marker in text for marker in TERMINAL) and any(
        marker in text for marker in TRANSIENT
    )


def digest_for(reference, output):
    if reference not in IMAGES:
        raise ValueError("Unreviewed dependency reference")
    values = json.loads(output)
    if not isinstance(values, list) or not values or len(values) > 16:
        raise ValueError("Dependency digest list required")
    repository = reference.split(":", 1)[0]
    prefixes = {repository, "docker.io/" + repository}
    if repository == "redis":
        prefixes.add("docker.io/library/redis")
    matching = {
        value.split("@", 1)[1]
        for value in values
        if isinstance(value, str)
        and any(
            re.fullmatch(re.escape(prefix) + r"@sha256:[a-f0-9]{64}", value)
            for prefix in prefixes
        )
    }
    if len(matching) != 1:
        raise ValueError("One identified dependency digest required")
    return matching.pop()


def prepare(*, runner=execute, wait=time.sleep, notify=print):
    entries = []
    for image in IMAGES:
        for attempt in range(1, ATTEMPTS + 1):
            notify(f"Preparing CI dependency {image}: attempt {attempt}/{ATTEMPTS}")
            try:
                code, message = runner(["docker", "pull", "--quiet", image])
                transient = retryable(message)
            except subprocess.TimeoutExpired:
                code, transient = 1, True
            if type(code) is not int or code < 0:
                raise ValueError("Dependency command status required")
            if code == 0:
                break
            if not transient or attempt == ATTEMPTS:
                raise ValueError("CI dependency could not be prepared")
            wait(attempt)
        # This is observation, not a pinned production dependency or an authenticated signature.
        code, output = runner(
            ["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image]
        )
        if type(code) is not int or code != 0:
            raise ValueError("Prepared dependency inspection failed")
        entries.append(
            dict(
                reference=image,
                attempts=attempt,
                retries=attempt - 1,
                resolved_digest=digest_for(image, output),
            )
        )
    return dict(
        schema=1,
        scope="ci_test_dependencies",
        dependencies=entries,
        maximum_attempts=ATTEMPTS,
        command_timeout_seconds=TIMEOUT,
        container_start_retried=False,
        application_deployed=False,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("New report required")
        result = prepare()
        with args.output.open("x", encoding="utf-8") as destination:
            destination.write(json.dumps(result, indent=2) + "\n")
    except Exception:
        raise SystemExit("CI dependency preparation failed") from None
    print("Both CI test dependencies prepared; no container startup retried")


if __name__ == "__main__":
    main()
