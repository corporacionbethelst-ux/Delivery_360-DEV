"""Prepare Chromium in hosted CI with bounded network retries, never rerunning tests."""

import argparse
import json
import os
import signal
from pathlib import Path
import subprocess
import tempfile
import time

BUDGET = 600
ATTEMPTS = 2
STAGES = (
    (
        "python_package",
        [
            "python",
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--retries",
            "2",
            "--timeout",
            "30",
            "playwright==1.56.0",
        ],
    ),
    ("system_packages", ["python", "-m", "playwright", "install-deps", "chromium"]),
    ("chromium", ["python", "-m", "playwright", "install", "chromium"]),
)
TERMINAL = (
    "unauthorized",
    "403",
    "404",
    "certificate",
    "permission denied",
    "could not get lock",
    "dpkg was interrupted",
    "hash sum mismatch",
)
TRANSIENT = (
    "timed out",
    "timeout",
    "connection reset",
    "temporary failure resolving",
    "temporary failure in name resolution",
    "502 bad gateway",
    "503 service unavailable",
    "504 gateway timeout",
    "econnreset",
)


def execute(command, timeout):
    with tempfile.TemporaryFile() as stream:
        process = subprocess.Popen(
            command,
            stdout=stream,
            stderr=stream,
            start_new_session=True,
            env={
                **os.environ,
                "DEBIAN_FRONTEND": "noninteractive",
                "PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT": "30000",
            },
        )
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # The dependency wrapper can spawn apt/Node children in the same session.
            # Retire this owned command group before another preparation attempt.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
            raise
        stream.seek(0, 2)
        size = stream.tell()
        stream.seek(max(0, size - 65536))
        return process.returncode, stream.read(65536).decode("utf-8", errors="replace")


def prepare(
    *, runner=execute, clock=time.monotonic, wait=time.sleep, notify=lambda _: None
):
    started = clock()
    entries = []
    for name, command in STAGES:
        for attempt in range(1, ATTEMPTS + 1):
            remaining = BUDGET - (clock() - started)
            if remaining <= 0:
                raise ValueError("Browser dependency budget exhausted")
            notify(
                "Preparing browser dependency "
                + name
                + ": attempt "
                + str(attempt)
                + "/"
                + str(ATTEMPTS)
            )
            try:
                code, message = runner(command, min(180, remaining))
                if type(code) is not int or code < 0 or not isinstance(message, str):
                    raise ValueError("Invalid dependency command result")
                terminal = next((x for x in TERMINAL if x in message.lower()), None)
                transient = next((x for x in TRANSIENT if x in message.lower()), None)
                retry = terminal is None and transient is not None
                category = (
                    "terminal:" + terminal
                    if terminal is not None
                    else (
                        "transient:" + transient
                        if transient is not None
                        else "exit_code"
                    )
                )
            except subprocess.TimeoutExpired:
                code, retry, category = 1, True, "command_timeout"
            if code == 0:
                break
            notify(
                "Browser dependency failure: "
                + name
                + " attempt "
                + str(attempt)
                + "/"
                + str(ATTEMPTS)
                + " category="
                + category
                + " exit_code="
                + str(code)
            )
            if not retry or attempt == ATTEMPTS:
                raise ValueError("Browser dependency stage failed: " + name)
            if BUDGET - (clock() - started) <= attempt:
                raise ValueError("Browser dependency budget exhausted")
            wait(attempt)
        entries.append({"stage": name, "attempts": attempt})
    if clock() - started > BUDGET:
        raise ValueError("Browser dependency budget exhausted")
    return {
        "schema": 1,
        "scope": "ci_browser_dependencies",
        "stages": entries,
        "budget_seconds": BUDGET,
        "tests_retried": False,
        "playwright_version": "1.56.0",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if (
            os.environ.get("GITHUB_ACTIONS") != "true"
            or args.output.exists()
            or args.output.is_symlink()
        ):
            raise ValueError("Hosted CI and new report required")
        result = prepare(notify=lambda message: print(message, flush=True))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
    except Exception:
        raise SystemExit(
            "Browser dependency preparation failed; tests were not retried or skipped."
        ) from None
    print("Browser dependencies prepared within bounded CI budget; no tests retried")


if __name__ == "__main__":
    main()
