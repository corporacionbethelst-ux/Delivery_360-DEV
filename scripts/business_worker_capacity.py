"""Agreed 50-rider/15-order reference with an actual isolated Celery consumer."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import re
import select
import subprocess
import time
from types import MethodType
from urllib.request import Request, ProxyHandler, build_opener
from uuid import UUID, uuid4

if __package__:
    from . import (
        business_capacity as business,
        business_worker_fixture as fixture,
        report_io,
        capacity_resources,
    )
else:
    import business_capacity as business
    import business_worker_fixture as fixture
    import report_io
    import capacity_resources

mixed = business.mixed
PROFILE = (
    Path(__file__).resolve().parents[1]
    / "frontend/src/data/business-worker-reference.json"
)
TASK = "app.workers.alert_worker.generate_operational_alert"


def require(value):
    if not value:
        raise ValueError("Business worker evidence rejected; private details omitted")


def validate_reference(data):
    # Schema 1 is the exact approved workload; different cadences require a new agreement.
    expected = dict(
        schema=1,
        id="fifty-riders-fifteen-orders-sla-worker-v1",
        approval_basis="user_request",
        riders=50,
        minimum_duration_seconds=900,
        gps_interval_seconds=15,
        maximum_p95_ms=1000,
        latency_endpoints=["heartbeat", "profile", "owned_orders"],
        latency_basis="each_endpoint_whole_run",
        order_cycles=15,
        order_cycle_interval_seconds=60,
        order_completion_offset_seconds=30,
        sla_tasks_per_cycle=2,
        worker_concurrency=1,
        worker_queue="isolated_marked_laboratory",
        sla_clock_fixture="synthetic_overdue_delivery",
        scope="agreed_local_business_mix",
        production_capacity_verified=False,
    )
    require(type(data) is dict and set(data) == set(expected))
    for name, value in expected.items():
        require(type(data[name]) is type(value) and data[name] == value)
    require(all(type(endpoint) is str for endpoint in data["latency_endpoints"]))


def public_summary(result):
    """A bounded projection for local reading; imported summaries are never authenticated."""
    profile, _ = reference()
    require(type(result) is dict)
    revision = result.get("source_revision")
    business.valid_revision(revision)
    for key in ["functional_checks_verified", "agreed_business_mix_verified",
                "access_token_lifetime_unchanged", "original_database_unchanged",
                "original_uploads_unchanged", "fixtures_removed", "business_fixtures_removed",
                "worker_stopped", "worker_uses_broker"]:
        require(result.get(key) is True)
    for key in ["production_capacity_verified", "authenticity_verified", "changes_readiness", "eager_execution"]:
        require(result.get(key) is False)
    require(result.get("scope") == profile["scope"] and result.get("percentile_basis") == profile["latency_basis"])
    mapping = dict(riders="observed_riders", duration_seconds="observed_duration_seconds",
                   rounds="observed_rounds", requests="observed_requests",
                   gps_owned_requests="gps_and_owned_requests", order_cycles="order_cycles_verified",
                   business_requests="business_api_requests_verified", sla_tasks="worker_tasks_verified",
                   alerts="persisted_alerts", deduplicated_tasks="repeated_tasks_without_duplicate_alerts",
                   worker_concurrency="worker_concurrency", protected_tables="protected_table_count")
    observed = {name: result.get(key) for name, key in mapping.items()}
    expected = dict(riders=50, duration_seconds=900, rounds=61, requests=9350,
                    gps_owned_requests=9150, order_cycles=15, business_requests=90,
                    sla_tasks=30, alerts=15, deduplicated_tasks=15, worker_concurrency=1)
    for key, value in observed.items():
        require(type(value) is int and (value == expected[key] if key in expected else 55 <= value <= 10000))
    def number(value):
        require(type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 10**12)
        return value
    endpoints = profile["latency_endpoints"] + ["session_refresh", "session_identity"]
    latencies = {key: number(result["endpoint_p95_ms"][key]) for key in endpoints}
    worst = {key: number(result["worst_round_p95_ms"][key]) for key in profile["latency_endpoints"]}
    within = all(value <= profile["maximum_p95_ms"] for value in latencies.values())
    require(type(result.get("reference_met")) is bool and result["reference_met"] == within)
    resources = result["resources"]
    require(resources["source_revision"] == revision)
    require(resources["production_capacity_verified"] is resources["changes_readiness"] is False)
    require(resources["sampling_window_includes_setup_and_cleanup"] is False and resources["includes_profiler_overhead"] is True)
    resource = dict(samples=resources["samples"], seconds=number(resources["observed_seconds"]),
                    affinity_cpus=resources["affinity_cpus"], api_cpu_peak_percent=number(resources["container_peaks"]["api"]["cpu_percent"]),
                    api_memory_peak_bytes=resources["container_peaks"]["api"]["memory_bytes"],
                    maximum_database_connections=resources["maximum_database_connections"])
    for key in ["samples", "affinity_cpus", "api_memory_peak_bytes", "maximum_database_connections"]:
        require(type(resource[key]) is int and 1 <= resource[key] <= 10**12)
    require(resource["samples"] >= 30 and resource["seconds"] >= 900 and resource["affinity_cpus"] <= 1024)
    return dict(schema=1, format="delivery360.capacity-summary", evidence_kind="local_worker_review",
                source_revision=revision, profile_id=profile["id"], scope=profile["scope"],
                observed=observed, latency=dict(basis=profile["latency_basis"], limit_ms=profile["maximum_p95_ms"],
                endpoint_p95_ms=latencies, worst_round_p95_ms=worst, within_reference=within),
                preservation=dict(database=True, uploads=True, fixtures_removed=True, worker_stopped=True),
                resources=resource, authenticity_verified=False, acceptance_verified=False,
                production_capacity_verified=False, changes_readiness=False)


def reference():
    data, digest = report_io.read_report(PROFILE)
    validate_reference(data)
    # Keep the independent read reference and the combined plan aligned.
    reads, _ = business.read_profile()
    for name in [
        "riders",
        "minimum_duration_seconds",
        "maximum_p95_ms",
        "gps_interval_seconds",
    ]:
        require(data[name] == reads[name])
    return data, digest


def command(tool, action, run_id, slot=0):
    payload = dict(
        action=action, instance=tool.source["instance"], run_id=run_id, slot=slot
    )
    fixture.validate_context(payload, "testing")
    raw = tool.run(
        tool.compose[len(tool.docker) :]
        + ["exec", "-T", "api", "python", "-c", fixture.SCRIPT],
        data=json.dumps(payload).encode(),
    )
    frames = [
        line[12:] for line in raw.splitlines() if line.startswith(b"BUSINESS302:")
    ]
    require(len(frames) == 1)
    result = json.loads(frames[0])
    require(type(result) is dict and "fixture_error" not in result)
    return result


class PrivateChannel:
    """One bounded pipe to the verified API image; no fresh imports during bursts."""

    def __init__(self, tool, run_id):
        self.tool, self.run_id = tool, run_id
        self.diagnostic = (tool.root / ("worker-fixture-" + run_id + ".private")).open(
            "xb"
        )
        self.diagnostic_path = tool.root / ("worker-fixture-" + run_id + ".private")
        self.diagnostic_path.chmod(0o600)
        try:
            self.process = subprocess.Popen(
                tool.compose
                + ["exec", "-T", "api", "python", "-u", "-c", fixture.SERVER_SCRIPT],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self.diagnostic,
                env=tool.env,
                bufsize=0,
            )
        except BaseException:
            self.diagnostic.close()
            raise

    def command(self, action, slot=0):
        payload = dict(
            action=action,
            instance=self.tool.source["instance"],
            run_id=self.run_id,
            slot=slot,
        )
        fixture.validate_context(payload, "testing")
        require(self.process.poll() is None)
        self.process.stdin.write((json.dumps(payload) + "\n").encode())
        self.process.stdin.flush()
        require(select.select([self.process.stdout], [], [], 20)[0])
        line = self.process.stdout.readline(16385)
        require(
            len(line) <= 16384
            and line.startswith(b"BUSINESS302:")
            and line.endswith(b"\n")
        )
        result = json.loads(line[12:])
        require(type(result) is dict and "fixture_error" not in result)
        return result

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)
        finally:
            self.process.stdout.close()
            self.diagnostic.close()


class LaboratoryBaseline:
    """Explicit exclusive-lab recovery, without disabling historical guards."""

    def __init__(self, tool):
        self.tool = tool
        self.image = mixed.cap.bench.verify_target(tool)
        ids = (
            tool.run(tool.compose[len(tool.docker) :] + ["ps", "-q", "api"])
            .decode()
            .split()
        )
        require(len(ids) == 1 and re.fullmatch(r"[a-f0-9]{12,64}", ids[0]))
        self.api_id = ids[0]
        self.rows = command(tool, "baseline", str(uuid4()))
        self.guards = tool.source_sql(
            "SELECT count(*) FROM pg_trigger WHERE tgrelid='public.deliveries'::regclass AND tgname IN ('preserve_delivery_bonus','preserve_delivery_bonus_factors') AND tgenabled='O'"
        )
        require(self.guards == "2")
        self.tables = tool.source_tables()
        require(set(self.rows) == set(self.tables))
        self.path = tool.root / ("business-baseline-" + str(uuid4()) + ".private")
        raw = tool.source_exec(
            "pg_dump", "-U", "local_test", "-d", "test_delivery360_manual", "-Fc"
        )
        require(raw.startswith(b"PGDMP") and len(raw) <= mixed.cap.bench.recovery.LIMIT)
        with os.fdopen(
            os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        self.digest = hashlib.sha256(raw).hexdigest()
        require(tool.source_tables() == self.tables)
        require(command(tool, "baseline", str(uuid4())) == self.rows)
        self.restored = False
        self.phase = "backup_verified"

    def restore(self, workload, run_id):
        tool = self.tool
        require(mixed.cap.bench.verify_target(tool) == self.image)
        docs = mixed.document_command(tool, "cleanup", run_id)
        require(docs == {"remaining_document_rows": 0, "remaining_document_folders": 0})
        self.unowned = workload.channel.command("verify")
        require(self.unowned == self.rows)
        self.phase = "unowned_rows_verified"
        checkpoint = tool.source_tables()
        workload.channel.close()
        workload.channel = None
        compose = tool.compose[len(tool.docker) :]
        tool.run(compose + ["stop", "-t", "10", "api"])
        # Refuse recovery if another client changed the lab during shutdown.
        require(
            tool.source_sql("SELECT id FROM local_test_instance")
            == tool.source["instance"]
        )
        require(
            tool.source_sql(
                "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'"
            )
            == "0"
        )
        require(tool.source_tables() == checkpoint)
        self.phase = "exclusive_database_verified"
        raw = self.path.read_bytes()
        require(
            hashlib.sha256(raw).hexdigest() == self.digest and raw.startswith(b"PGDMP")
        )
        tool.run(
            compose
            + [
                "exec",
                "-T",
                "test-db",
                "pg_restore",
                "--clean",
                "--if-exists",
                "--exit-on-error",
                "--single-transaction",
                "-U",
                "local_test",
                "-d",
                "test_delivery360_manual",
            ],
            data=raw,
        )
        require(tool.source_tables() == self.tables)
        self.phase = "database_restored"
        # Start precisely the previously verified container, without Compose dependencies.
        tool.run(["start", self.api_id])
        self.phase = "api_started"
        ready = False
        for _ in range(30):
            try:
                status, value = mixed.cap.bench.recovery.local_test.api_request(
                    "http://127.0.0.1:" + str(tool.source["api_port"]), "/health/ready"
                )
                ready = status == 200 and value.get("checks") == {
                    "database": True,
                    "redis": True,
                }
                if ready:
                    break
            except Exception as error:
                self.health_error = type(error).__name__
            time.sleep(1)
        if not ready:
            print(
                "Laboratory readiness not confirmed:",
                getattr(self, "health_error", "unexpected_health_response"),
            )
        require(ready)
        self.phase = "api_readiness_verified"
        try:
            require(mixed.cap.bench.verify_target(tool) == self.image)
        except ValueError as error:
            # This verifier emits only fixed messages, never SQL, tokens or accounts.
            print("Laboratory API identity rejected:", str(error))
            raise
        self.phase = "api_ready"
        require(tool.source_tables() == self.tables)
        require(
            tool.source_sql(
                "SELECT count(*) FROM pg_trigger WHERE tgrelid='public.deliveries'::regclass AND tgname IN ('preserve_delivery_bonus','preserve_delivery_bonus_factors') AND tgenabled='O'"
            )
            == self.guards
        )
        self.phase = "historical_guards_verified"
        require(command(tool, "forget", run_id) == {"own_task_keys_removed": True})
        require(command(tool, "baseline", str(uuid4())) == self.rows)
        self.restored = True
        self.phase = "recovery_verified"

    def report(self):
        return dict(
            schema=1,
            mode="exclusive_marked_testing_baseline",
            phase=self.phase,
            backup_sha256=self.digest,
            baseline=self.rows,
            unowned_before_restore=getattr(self, "unowned", None),
            restored=self.restored,
            historical_guards_preserved=self.restored and self.guards == "2",
        )


def request(port, token, method, path, body=None, expected=200):
    require(type(port) is int and 1024 <= port <= 65535)
    require(path.startswith("/orders") or path.startswith("/deliveries/"))
    req = Request(
        "http://127.0.0.1:" + str(port) + "/api/v1" + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
    )
    with build_opener(
        ProxyHandler({}), mixed.cap.bench.recovery_probe.NoRedirect()
    ).open(req, timeout=8) as response:
        require(response.status == expected)
        raw = response.read(mixed.cap.bench.MAX_BODY + 1)
        require(len(raw) <= mixed.cap.bench.MAX_BODY)
        return json.loads(raw)


def owned_sample(client, name):
    if name != "owned_orders":
        return mixed.cap.RiderClient.sample(client, name)
    started = time.perf_counter()
    status, error = None, None
    try:
        status, body, error = client.request(mixed.cap.PATHS[name])
        if error is None:
            s = client.session
            require(mixed.cap.roles.valid_owned_page(body, s["rider_id"]))
            ids = [row["id"] for row in body["items"]]
            require(s["order_id"] in ids and len(ids) == len(set(ids)))
            require(
                body["total"] == len(ids)
                and 1 <= len(ids) <= (2 if s["slot"] < 15 else 1)
            )
    except Exception:
        error = "invalid_owner_scope" if status == 200 else "transport"
    return dict(
        endpoint=name,
        slot=client.session["slot"],
        status=status,
        error=error,
        milliseconds=round((time.perf_counter() - started) * 1000, 3),
    )


class Workload:
    def __init__(self, baseline=None):
        self.baseline = baseline
        self.cycles, self.tasks, self.windows, self.api_samples = [], [], [], []
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.worker_started = self.fixtures_attempted = False
        self.fixtures_owned = False
        self.worker_stopped = self.cleaned = False
        self.pending = None

    def setup(self, tool, sessions, run_id):
        self.tool, self.sessions, self.run_id = tool, sessions, run_id
        self.port = tool.source["api_port"]
        active = (
            tool.run(tool.compose[len(tool.docker) :] + ["ps", "-q", "capacity-worker"])
            .decode()
            .split()
        )
        require(active == [])
        self.previous_run = tool.env.get("CAPACITY_RUN_ID")
        tool.env["CAPACITY_RUN_ID"] = run_id
        self.channel = PrivateChannel(tool, run_id)
        self.fixtures_attempted = True
        private = self.channel.command("seed")
        self.fixtures_owned = True
        self.token = private["access_token"]
        self.staff_id = private["staff_id"]
        self.worker_started = True  # Even a partial start must be stopped in finally.
        tool.run(
            tool.compose[len(tool.docker) :]
            + ["--profile", "capacity", "up", "-d", "--no-deps", "capacity-worker"]
        )
        self.worker = None
        for _ in range(30):
            try:
                self.worker = self.channel.command("worker")
                break
            except ValueError:
                time.sleep(1)
        require(type(self.worker) is dict and self.worker["max_concurrency"] == 1)
        require(
            self.worker["pool"] == "celery.concurrency.solo:TaskPool"
            and self.worker["eager"] is False
        )
        ids = (
            tool.run(tool.compose[len(tool.docker) :] + ["ps", "-q", "capacity-worker"])
            .decode()
            .split()
        )
        require(len(ids) == 1 and re.fullmatch(r"[a-f0-9]{12,64}", ids[0]))
        self.cid = ids[0]
        info = json.loads(tool.run(["inspect", self.cid]))[0]
        require(
            info["Config"]["Labels"]["com.docker.compose.project"]
            == "delivery360-local-test-" + tool.source["instance"]
        )
        require(
            info["Config"]["Labels"]["com.docker.compose.service"] == "capacity-worker"
        )
        self.image = info["Image"]
        require(self.image == mixed.cap.bench.verify_target(tool))
        self.limits = dict(
            nano_cpus=info["HostConfig"]["NanoCpus"],
            memory_bytes=info["HostConfig"]["Memory"],
            published_ports=bool(info["HostConfig"].get("PortBindings")),
        )
        require(
            self.limits
            == dict(nano_cpus=1000000000, memory_bytes=536870912, published_ports=False)
        )

    def bind(self, clients):
        for client in clients:
            client.sample = MethodType(owned_sample, client)

    def call(self, slot, method, path, body=None, expected=200, rider=False):
        token = self.sessions[slot]["access_token"] if rider else self.token
        endpoint = (
            "order_read"
            if method == "GET"
            else (
                "create"
                if path.startswith("/orders/creation-requests/")
                else (
                    "assign"
                    if path.endswith("/assign")
                    else (
                        "start"
                        if path.endswith("/start")
                        else (
                            "complete"
                            if body and body.get("status") == "COMPLETADA"
                            else "pickup"
                        )
                    )
                )
            )
        )
        started = time.time()
        elapsed = time.perf_counter()
        sample = dict(
            slot=slot,
            endpoint=endpoint,
            started_at=started,
            completed_at=None,
            status=None,
            error="request_failed",
            milliseconds=None,
        )
        try:
            result = request(self.port, token, method, path, body, expected)
            sample.update(status=expected, error=None)
            return result
        finally:
            sample.update(
                completed_at=time.time(),
                milliseconds=round((time.perf_counter() - elapsed) * 1000, 3),
            )
            self.api_samples.append(sample)

    def open_cycle(self, slot):
        started = time.time()
        key = fixture.order_request_key(self.run_id, slot)
        order = self.call(
            slot,
            "POST",
            "/orders/creation-requests/" + key,
            fixture.order_payload(self.run_id, slot),
            201,
        )
        require(order["request_key"] == key and order["actor_id"] == self.staff_id)
        require(
            order["pricing"]
            == dict(
                version=1,
                revision=1,
                currency="USD",
                subtotal="1.00",
                delivery_fee="1.00",
                total="2.00",
            )
        )
        oid = str(UUID(order["order_id"]))
        assigned = self.call(
            slot,
            "PATCH",
            "/orders/" + oid + "/assign",
            dict(rider_id=self.sessions[slot]["rider_id"]),
        )
        require(
            assigned["status"] == "ASIGNADO"
            and assigned["assigned_rider_id"] == self.sessions[slot]["rider_id"]
        )
        did = str(UUID(assigned["delivery"]["id"]))
        self.call(
            slot,
            "PATCH",
            "/deliveries/" + did + "/status",
            dict(status="EN_PICKUP"),
            rider=True,
        )
        self.call(
            slot,
            "POST",
            "/deliveries/" + did + "/start",
            dict(lat=0, lng=0),
            rider=True,
        )
        code = self.channel.command("prepare", slot * 2)["otp_code"]
        require(type(code) is str and re.fullmatch(r"[0-9]{6}", code))
        self.cycles.append(
            dict(
                slot=slot,
                order_id=oid,
                delivery_id=did,
                otp_code=code,
                started_at=started,
                opened_at=time.time(),
                completed_at=None,
                verified=False,
            )
        )
        self.channel.command("dispatch", slot * 2)

    def close_cycle(self, slot):
        row = self.cycles[slot]
        require(row["slot"] == slot and row["completed_at"] is None)
        self.call(
            slot,
            "PATCH",
            "/deliveries/" + row["delivery_id"] + "/status",
            dict(status="COMPLETADA", otp_code=row["otp_code"]),
            rider=True,
        )
        order = self.call(slot, "GET", "/orders/" + row["order_id"])
        require(
            order["status"] == "ENTREGADO"
            and order["delivery"]["status"] == "COMPLETADA"
        )
        require(order["assigned_rider_id"] == self.sessions[slot]["rider_id"])
        row.update(completed_at=time.time(), verified=True)
        del row["otp_code"]

    def measure_stage(self, clients, index, stage):
        cycle, phase = divmod(index, 4)
        task_slot = None
        if cycle < 15:
            if phase == 0:
                self.pending = self.pool.submit(self.open_cycle, cycle)
                task_slot = cycle * 2
            elif phase == 1:
                self.channel.command("dispatch", cycle * 2 + 1)
                task_slot = cycle * 2 + 1
            elif phase == 2:
                self.pending = self.pool.submit(self.close_cycle, cycle)
        start = time.time()
        try:
            return stage(clients, index)
        finally:
            self.windows.append(
                dict(index=index, started_at=start, completed_at=time.time())
            )
            if self.pending is not None:
                pending, self.pending = self.pending, None
                pending.result(timeout=12)
            if task_slot is not None:
                result = self.channel.command("result", task_slot)
                result.update(slot=task_slot, round_index=index)
                self.tasks.append(result)

    def cleanup(self, tool, run_id):
        try:
            if hasattr(self, "sampler"):
                self.resources = self.sampler.finish(False)
                self.resources["window"] = "driver_startup_through_measurement"
            self.cleanup_owned(tool, run_id)
        finally:
            if getattr(self, "channel", None) is not None:
                self.channel.close()
            if hasattr(self, "previous_run"):
                if self.previous_run is None:
                    tool.env.pop("CAPACITY_RUN_ID", None)
                else:
                    tool.env["CAPACITY_RUN_ID"] = self.previous_run

    def cleanup_owned(self, tool, run_id):
        self.pool.shutdown(wait=True, cancel_futures=True)
        if self.worker_started:
            tool.run(
                tool.compose[len(tool.docker) :]
                + ["--profile", "capacity", "stop", "-t", "10", "capacity-worker"]
            )
            ids = (
                tool.run(
                    tool.compose[len(tool.docker) :] + ["ps", "-q", "capacity-worker"]
                )
                .decode()
                .split()
            )
            require(ids == [])
            self.worker_stopped = True
        if self.fixtures_attempted:
            require(self.fixtures_owned)
            require(self.baseline is not None)
            self.baseline.restore(self, run_id)
            require(self.baseline.restored)
            self.cleaned = True

    def report(self):
        # Never export real identities, OTP, tokens, request bodies or task args.
        return dict(
            schema=1,
            cycles=[
                {
                    k: v
                    for k, v in row.items()
                    if k
                    in {"slot", "started_at", "opened_at", "completed_at", "verified"}
                }
                for row in self.cycles
            ],
            tasks=self.tasks,
            windows=self.windows,
            business_api_samples=self.api_samples,
            worker=getattr(self, "worker", None),
            worker_image=getattr(self, "image", None),
            worker_limits=getattr(self, "limits", None),
            worker_stopped=self.worker_stopped,
            business_fixtures_removed=self.cleaned,
        )


def review_workload(data, image):
    require(type(data) is dict and data.get("schema") == 1)
    require(
        set(data)
        == {
            "schema",
            "cycles",
            "tasks",
            "windows",
            "business_api_samples",
            "worker",
            "worker_image",
            "worker_limits",
            "worker_stopped",
            "business_fixtures_removed",
        }
    )
    require(
        data.get("worker_image") == image
        and data.get("worker_stopped") is True
        and data.get("business_fixtures_removed") is True
    )
    worker, cycles, tasks, windows = (
        data[k] for k in ("worker", "cycles", "tasks", "windows")
    )
    require(
        data["worker_limits"]
        == dict(nano_cpus=1000000000, memory_bytes=536870912, published_ports=False)
    )
    require(
        worker["eager"] is False
        and worker["max_concurrency"] == 1
        and worker["pool"] == "celery.concurrency.solo:TaskPool"
    )
    require(type(worker["pid"]) is int and worker["pid"] > 0)
    require(len(cycles) == 15 and len(tasks) == 30 and len(windows) == 61)
    require([r["slot"] for r in cycles] == list(range(15)))
    require([r["slot"] for r in tasks] == list(range(30)))
    require([r["index"] for r in windows] == list(range(61)))
    for row in windows:
        require(set(row) == {"index", "started_at", "completed_at"})
        for field in ("started_at", "completed_at"):
            capacity_resources.number(row[field])
        require(row["started_at"] < row["completed_at"] <= row["started_at"] + 15)
    require(windows[-1]["started_at"] - windows[0]["started_at"] >= 900)
    for row in cycles:
        require(
            set(row) == {"slot", "started_at", "opened_at", "completed_at", "verified"}
        )
        for field in ("started_at", "opened_at", "completed_at"):
            capacity_resources.number(row[field])
        require(
            row["verified"] is True
            and row["started_at"] <= row["opened_at"] < row["completed_at"]
        )
        start = windows[row["slot"] * 4]["started_at"]
        require(start - 15 <= row["started_at"] <= start + 15)
        require(
            windows[row["slot"] * 4 + 2]["started_at"]
            <= row["completed_at"]
            <= windows[row["slot"] * 4 + 2]["completed_at"] + 15
        )
    overlaps = 0
    queue = None
    for row in tasks:
        require(
            set(row)
            == {
                "slot",
                "round_index",
                "timing",
                "alerts_created",
                "persisted_breach_alerts",
                "warning_inbox_created",
            }
        )
        require(row["round_index"] == (row["slot"] // 2) * 4 + row["slot"] % 2)
        timing = row["timing"]
        require(
            set(timing)
            == {"task", "queue", "eager", "pid", "started_at", "completed_at", "state"}
        )
        for field in ("started_at", "completed_at"):
            capacity_resources.number(timing[field])
        require(
            timing["task"] == TASK
            and timing["eager"] is False
            and timing["state"] == "SUCCESS"
            and timing["pid"] == worker["pid"]
        )
        require(
            type(timing["queue"]) is str
            and re.fullmatch(
                r"capacity302-[a-f0-9]{16}-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
                timing["queue"],
            )
        )
        if queue is None:
            queue = timing["queue"]
        require(
            timing["queue"] == queue and timing["started_at"] < timing["completed_at"]
        )
        require(
            row["alerts_created"] == (1 if row["slot"] % 2 == 0 else 0)
            and row["persisted_breach_alerts"] == 1
            and row["warning_inbox_created"] == 0
        )
        require(not isinstance(row["alerts_created"], bool))
        window = windows[row["round_index"]]
        overlaps += max(timing["started_at"], window["started_at"]) < min(
            timing["completed_at"], window["completed_at"]
        )
    require(overlaps >= 15)
    api = data["business_api_samples"]
    require(type(api) is list and len(api) == 90)
    phases = ("create", "assign", "pickup", "start", "complete", "order_read")
    business_overlap = set()
    for slot in range(15):
        calls = [r for r in api if r["slot"] == slot]
        require([r["endpoint"] for r in calls] == list(phases))
        for row in calls:
            require(
                set(row)
                == {
                    "slot",
                    "endpoint",
                    "started_at",
                    "completed_at",
                    "status",
                    "error",
                    "milliseconds",
                }
            )
            require(
                type(row["slot"]) is int
                and row["error"] is None
                and type(row["status"]) is int
            )
            require(row["status"] == (201 if row["endpoint"] == "create" else 200))
            for field in ("started_at", "completed_at", "milliseconds"):
                capacity_resources.number(row[field])
            require(
                row["started_at"] <= row["completed_at"]
                and row["milliseconds"] <= 15000
            )
            index = slot * 4 + (
                2 if row["endpoint"] in ("complete", "order_read") else 0
            )
            window = windows[index]
            if max(row["started_at"], window["started_at"]) < min(
                row["completed_at"], window["completed_at"]
            ):
                business_overlap.add(index)
    require(len(business_overlap) == 30)
    return dict(
        order_cycles_verified=15,
        worker_tasks_verified=30,
        persisted_alerts=15,
        repeated_tasks_without_duplicate_alerts=15,
        tasks_overlapping_rider_rounds=overlaps,
        business_api_requests_verified=90,
        rider_rounds_overlapping_business_requests=len(business_overlap),
        worker_concurrency=1,
        worker_uses_broker=True,
        eager_execution=False,
        worker_stopped=True,
        business_fixtures_removed=True,
    )


def review_database_snapshots(extra):
    snapshots = extra.get("database_snapshots")
    require(type(snapshots) is dict and set(snapshots) == {"before", "after"})
    before, after = snapshots["before"], snapshots["after"]
    require(type(before) is dict and type(after) is dict and 55 <= len(before) <= 128)
    require(before == after and sorted(before) == extra.get("original_tables"))
    for name, row in before.items():
        require(type(name) is str and re.fullmatch(r"[a-z_][a-z0-9_]*", name))
        require(type(row) is dict and set(row) == {"rows", "sha256"})
        require(type(row["rows"]) is int and row["rows"] >= 0)
        require(
            type(row["sha256"]) is str and re.fullmatch(r"[a-f0-9]{64}", row["sha256"])
        )
    require(extra.get("original_database_unchanged") is True)
    return len(before)


def review_laboratory_recovery(extra):
    recovery = extra.get("laboratory_recovery")
    require(
        type(recovery) is dict
        and set(recovery)
        == {
            "schema",
            "mode",
            "phase",
            "backup_sha256",
            "baseline",
            "unowned_before_restore",
            "restored",
            "historical_guards_preserved",
        }
    )
    require(type(recovery["schema"]) is int and recovery["schema"] == 1)
    require(recovery["mode"] == "exclusive_marked_testing_baseline")
    require(recovery["phase"] == "recovery_verified")
    require(
        type(recovery["backup_sha256"]) is str
        and re.fullmatch(r"[a-f0-9]{64}", recovery["backup_sha256"]) is not None
    )
    require(recovery["restored"] is recovery["historical_guards_preserved"] is True)
    return review_database_snapshots(
        dict(
            database_snapshots=dict(
                before=recovery["baseline"], after=recovery["unowned_before_restore"]
            ),
            original_tables=extra["original_tables"],
            original_database_unchanged=True,
        )
    )


def rehearse_recovery(tool, revision, output):
    """Close one real order and recover first, before spending fifteen minutes."""
    before, uploads = tool.source_tables(), mixed.uploads_snapshot(tool)
    baseline = LaboratoryBaseline(tool)
    workload = Workload(baseline)
    run_id = str(uuid4())
    complete = False
    cleaned = False
    try:
        sessions = mixed.cap.fixture_command(tool, "seed", run_id)["sessions"]
        require(
            mixed.document_command(tool, "seed", run_id)
            == {"approved_documents": 200, "physical_files": 200, "eligible_riders": 50}
        )
        workload.setup(tool, sessions, run_id)
        workload.open_cycle(0)
        first = workload.channel.command("result", 0)
        require(first["alerts_created"] == first["persisted_breach_alerts"] == 1)
        workload.channel.command("dispatch", 1)
        second = workload.channel.command("result", 1)
        require(
            second["alerts_created"] == 0 and second["persisted_breach_alerts"] == 1
        )
        workload.close_cycle(0)
        complete = True
    except Exception:
        pass
    finally:
        try:
            workload.cleanup(tool, run_id)
            require(
                mixed.document_command(tool, "cleanup", run_id)
                == {"remaining_document_rows": 0, "remaining_document_folders": 0}
            )
            require(
                mixed.cap.fixture_command(tool, "cleanup", run_id)
                == {"remaining_fixture_rows": 0}
            )
            cleaned = True
        except Exception:
            pass
        after = tool.source_tables()
        try:
            uploads_after = mixed.uploads_snapshot(tool)
        except Exception:
            uploads_after = None
        result = dict(
            schema=1,
            source_revision=revision,
            api_image_id=baseline.image,
            completed_order_cycles=1 if complete else 0,
            sla_tasks_verified=2 if complete else 0,
            recovery=baseline.report(),
            database_snapshots=dict(before=before, after=after),
            original_tables=sorted(before),
            original_database_unchanged=before == after,
            original_uploads_unchanged=uploads == uploads_after,
            passed=complete
            and cleaned
            and before == after
            and uploads == uploads_after,
            production_capacity_verified=False,
            changes_readiness=False,
        )
        report_io.write_report(output, result)
    require(result["passed"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run")
    run.add_argument("--output-dir", type=Path, required=True)
    run.add_argument("--revision", required=True)
    run.add_argument("--wait-request-window", action="store_true")
    run.add_argument(
        "--restore-laboratory",
        action="store_true",
        help="Exclusive marked testing lab only: restore verified private baseline after the measured run",
    )
    check = sub.add_parser("review")
    check.add_argument("directory", type=Path)
    check.add_argument("--expected-revision", required=True)
    check.add_argument("--expected-image", required=True)
    check.add_argument("--output", type=Path, required=True)
    check.add_argument("--public-output", type=Path)
    args = parser.parse_args()
    profile, digest = reference()
    limited, limited_digest = business.read_profile()
    if args.action == "run":
        require(args.restore_laboratory)
        business.valid_revision(args.revision)
        require(
            args.output_dir.parent.is_dir()
            and not args.output_dir.exists()
            and not args.output_dir.is_symlink()
        )
        tool = mixed.cap.bench.recovery.Recovery()
        mixed.cap.bench.verify_target(tool)
        preparation = business.prepare_laboratory_documents(tool)
        original = tool.source_tables()
        args.output_dir.mkdir(mode=0o700)
        rehearse_recovery(
            tool, args.revision, args.output_dir / "recovery-rehearsal.json"
        )
        if args.wait_request_window:
            mixed.paced.wait_until(time.monotonic() + 61, time.monotonic, time.sleep)
        maintenance = []
        baseline = LaboratoryBaseline(tool)
        workload = Workload(baseline)
        image = mixed.cap.bench.verify_target(tool)
        sampler = capacity_resources.Sampler(tool, image, args.revision)
        workload.sampler = sampler
        sampler.thread.start()
        data = {"passed": False}
        try:
            data = mixed.run(
                tool,
                900,
                15,
                None,
                duration_limit_seconds=3600,
                session_hook=business.session_hook(maintenance),
                workload=workload,
            )
        finally:
            resources = getattr(workload, "resources", None)
            if resources is None:
                resources = sampler.finish(False)
                resources["window"] = "driver_startup_through_measurement"
            resources["driver_succeeded"] = data["passed"]
            report_io.write_report(args.output_dir / "resources.json", resources)
        data["laboratory_preparation"] = preparation
        data["session_maintenance"] = maintenance
        business.write_bundle(
            args.output_dir / "riders", data, limited, limited_digest, args.revision
        )
        after = tool.source_tables()
        report_io.write_report(
            args.output_dir / "worker-workload.json",
            dict(
                source_revision=args.revision,
                profile_sha256=digest,
                workload=workload.report(),
                laboratory_recovery=baseline.report(),
                original_tables=sorted(original),
                database_snapshots=dict(before=original, after=after),
                original_database_unchanged=original == after,
                production_capacity_verified=False,
                changes_readiness=False,
            ),
        )
        require(data["passed"])
    else:
        rehearsal, _ = report_io.read_report(args.directory / "recovery-rehearsal.json")
        require(
            rehearsal["source_revision"] == args.expected_revision
            and rehearsal["api_image_id"] == args.expected_image
        )
        require(rehearsal["passed"] is rehearsal["original_uploads_unchanged"] is True)
        require(
            rehearsal["completed_order_cycles"] == 1
            and rehearsal["sla_tasks_verified"] == 2
        )
        require(
            rehearsal["production_capacity_verified"]
            is rehearsal["changes_readiness"]
            is False
        )
        require(
            review_database_snapshots(rehearsal)
            == review_laboratory_recovery(
                dict(
                    laboratory_recovery=rehearsal["recovery"],
                    original_tables=rehearsal["original_tables"],
                )
            )
        )
        data, manifest_digest = business.read_bundle(
            args.directory / "riders", limited, limited_digest, args.expected_revision
        )
        result = business.review(data, limited, args.expected_image)
        extra, extra_digest = report_io.read_report(
            args.directory / "worker-workload.json"
        )
        require(
            extra["source_revision"] == args.expected_revision
            and extra["profile_sha256"] == digest
        )
        table_count = review_database_snapshots(extra)
        require(
            extra["production_capacity_verified"] is False
            and extra["changes_readiness"] is False
        )
        result.update(review_workload(extra["workload"], args.expected_image))
        require(review_laboratory_recovery(extra) == table_count)
        resource_data, resource_digest = report_io.read_report(
            args.directory / "resources.json"
        )
        resource_review = capacity_resources.review(
            resource_data,
            args.expected_revision,
            args.expected_image,
            window="driver_startup_through_measurement",
        )
        result.update(
            scope=profile["scope"],
            agreed_business_mix_verified=True,
            source_revision=args.expected_revision,
            business_profile_sha256=digest,
            manifest_sha256=manifest_digest,
            workload_sha256=extra_digest,
            original_database_unchanged=True,
            protected_table_count=table_count,
            resources=resource_review,
            resource_sha256=resource_digest,
        )
        if args.public_output is not None:
            try:
                public_path = args.public_output.resolve()
                require(public_path != args.output.resolve())
                require(not public_path.is_relative_to(args.directory.resolve()))
            except RuntimeError:
                raise ValueError("Invalid public summary output") from None
            summary = public_summary(result)
        report_io.write_report(args.output, result)
        if args.public_output is not None:
            report_io.write_report(args.public_output, summary)
        require(result["reference_met"] is True)
        print(
            "Agreed local workload verified; production hardware and human acceptance remain pending."
        )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        raise SystemExit(
            "Business worker run/review rejected; private details omitted; evidence retained."
        ) from None
