"""Recover durable vehicle key copies using original real receipts, without business writes."""

import argparse, importlib.util, json, sys, tempfile, time
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.local_read_benchmark import OPERATIONAL_TABLES, verify_target
from scripts.recovery import Recovery
from scripts.vehicle_evidence_review import review
from scripts.report_io import write_report
from playwright.sync_api import sync_playwright


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    p.add_argument("--registration-dir", type=Path, required=True)
    p.add_argument("--wait-request-window", action="store_true")
    a = p.parse_args()
    tool = Recovery()
    verify_target(tool)
    if a.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    private = Path.cwd() / ".local-test"
    private.mkdir(exist_ok=True)
    spec = importlib.util.spec_from_file_location(
        "vehicle_copy_ui", Path(__file__).with_name("vehicle-local-copy.browser.py")
    )
    ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ui)
    protected = OPERATIONAL_TABLES | {"audit_logs", "vehicle_creation_receipts"}
    before = {k: v for k, v in tool.source_tables().items() if k in protected}
    assert len(before) == 29
    accounts = json.loads(local_test.ACCOUNTS.read_text())
    base = "http://localhost:" + str(tool.source["web_port"])
    api = "http://localhost:" + str(tool.source["api_port"]) + "/api/v1"
    checks = []
    screens = []
    errors = []
    writes = []
    reviews = []
    with sync_playwright() as pw:
        http = pw.request.new_context()
        try:
            for role in ["SUPERADMIN", "GERENTE"]:
                account = accounts[role]
                login = http.post(
                    api + "/auth/login",
                    form=dict(username=account["email"], password=account["password"]),
                    max_redirects=0,
                )
                assert login.status == 200
                pair = login.json()
                h = {"Authorization": "Bearer " + pair["access_token"]}
                me = http.get(api + "/auth/me", headers=h, max_redirects=0)
                assert me.status == 200 and me.json()["role"] == role
                actor = me.json()["id"]
                envelope = json.loads(
                    (a.registration_dir / f"receipt-{role}-320.json").read_text()
                )
                receipt = envelope["receipt"]
                key = receipt["request_key"]
                assert receipt["actor_id"] == actor
                reads = []
                live = [None]
                with tempfile.TemporaryDirectory(
                    prefix="vehicle-copy-", dir=private
                ) as profile:

                    def attach(c):
                        c.set_default_timeout(20000)
                        c.add_cookies(
                            [
                                dict(
                                    name="auth-token",
                                    value=pair["access_token"],
                                    url=base,
                                )
                            ]
                        )
                        c.add_init_script(
                            (
                                "if(location.origin === "
                                + json.dumps(base)
                                + "){"
                                + (
                                    "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"
                                    + json.dumps(pair["access_token"])
                                    + ");localStorage.setItem('refresh_token',"
                                    + json.dumps(pair["refresh_token"])
                                    + ");"
                                )
                                + "}"
                            )
                        )
                        c.route_web_socket("**/*", lambda _: None)
                        c.on(
                            "page",
                            lambda page: page.on(
                                "pageerror", lambda e: errors.append(str(e))
                            ),
                        )

                        def guard(route):
                            q = route.request
                            u = urlparse(q.url)
                            path = u.path.rstrip("/")
                            if u.hostname not in (
                                "localhost",
                                "127.0.0.1",
                            ) or u.port not in (
                                tool.source["api_port"],
                                tool.source["web_port"],
                            ):
                                writes.append("external")
                                route.abort()
                                return
                            if q.method == "GET" and path.startswith(
                                "/api/v1/vehicles/creation/"
                            ):
                                assert path.endswith(key)
                                reads.append(path)
                            if (
                                path.startswith("/api/v1/")
                                and q.method not in ("GET", "OPTIONS")
                                and path
                                not in (
                                    "/api/v1/auth/refresh",
                                    "/api/v1/auth/logout",
                                    "/api/v1/notifications/read",
                                    "/api/v1/notifications/read-all",
                                )
                            ):
                                writes.append(dict(method=q.method, path=path))
                                route.abort()
                                return
                            route.continue_()

                        c.route("**/*", guard)

                    def start():
                        live[0] = pw.chromium.launch_persistent_context(
                            profile,
                            executable_path=a.chromium,
                            args=["--no-sandbox", "--disable-dev-shm-usage"],
                            viewport=dict(width=320, height=844),
                            locale="es-VE",
                            reduced_motion="reduce",
                            service_workers="block",
                            accept_downloads=True,
                        )
                        attach(live[0])
                        return live[0]

                    def restart():
                        live[0].close()
                        return start()

                    try:
                        result = ui.exercise(
                            start,
                            restart,
                            base,
                            a.artifacts_dir,
                            actor,
                            role,
                            320,
                            key,
                            receipt,
                            reads,
                        )
                        checks += result["checks"]
                        screens += result["screenshots"]
                        live[0].close()
                        live[0] = None
                    finally:
                        if live[0]:
                            live[0].close()
                result = review(
                    json.loads(
                        (a.registration_dir / f"key-{role}-320.json").read_text()
                    ),
                    envelope,
                )
                assert (
                    result["identities_match"]
                    and not result["authenticity_verified"]
                    and not result["changes_readiness"]
                )
                name = f"offline-review-{role}.json"
                write_report(a.artifacts_dir / name, result)
                reviews.append(name)
                checks.append(
                    role
                    + ":offline review matches actual downloaded original without certifying it"
                )
        finally:
            http.dispose()
    after = {k: v for k, v in tool.source_tables().items() if k in protected}
    assert before == after and not errors and not writes
    checks += [
        "all29 original protected tables including historical vehicle receipts unchanged",
        "no vehicle POST or mutation while recovering local copies",
    ]
    assert len(checks) == 18 and len(screens) == 6
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                offline_reviews=reviews,
                page_errors=errors,
                business_writes=writes,
                real_api=True,
                real_indexeddb=True,
                persistent_browser_restart=True,
                protected_before=before,
                protected_after=after,
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS18 real API copy checks,6captures,29tables unchanged")


if __name__ == "__main__":
    main()
