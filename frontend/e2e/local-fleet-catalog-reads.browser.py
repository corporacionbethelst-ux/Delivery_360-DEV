"""Legacy catalogs: bounded session-bound reads against the real API; no business writes."""

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES, verify_target


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    p.add_argument("--wait-request-window", action="store_true")
    a = p.parse_args()
    tool = Recovery()
    verify_target(tool)
    if a.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location(
        "fleet_catalog_ui",
        Path(__file__).with_name("fleet-catalog-reads.browser.py"),
    )
    ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ui)
    protected = OPERATIONAL_TABLES | {
        "audit_logs",
        "vehicle_creation_receipts",
        "vehicle_change_receipts",
    }
    before = {k: v for k, v in tool.source_tables().items() if k in protected}
    assert len(before) == 30
    accounts = json.loads(local_test.ACCOUNTS.read_text())
    base = "http://localhost:" + str(tool.source["web_port"])
    api = "http://localhost:" + str(tool.source["api_port"]) + "/api/v1"
    checks = []
    screens = []
    errors = []
    writes = []
    sessions = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for view_index, kind in enumerate(ui.VIEWS):
            if view_index and a.wait_request_window:
                for _ in range(61):
                    time.sleep(1)
            for role in ["SUPERADMIN", "GERENTE", "OPERADOR"]:
                c = browser.new_context(
                    viewport=dict(width=320, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                )
                c.set_default_timeout(20000)
                if role not in sessions:
                    account = accounts[role]
                    login = c.request.post(
                        api + "/auth/login",
                        form=dict(
                            username=account["email"], password=account["password"]
                        ),
                        max_redirects=0,
                    )
                    assert login.status == 200
                    sessions[role] = login.json()
                pair = sessions[role]
                c.add_cookies(
                    [dict(name="auth-token", value=pair["access_token"], url=base)]
                )
                c.add_init_script(
                    "if(location.origin==="
                    + json.dumps(base)
                    + "){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"
                    + json.dumps(pair["access_token"])
                    + ");localStorage.setItem('refresh_token',"
                    + json.dumps(pair["refresh_token"])
                    + ");}"
                )
                c.route_web_socket("**/*", lambda _: None)
                page = c.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                state = dict(reads=0, hold=True, held=[], synthetic=False)

                def guard(route):
                    q = route.request
                    u = urlparse(q.url)
                    path = u.path.rstrip("/")
                    if u.hostname not in ("localhost", "127.0.0.1") or u.port not in (
                        tool.source["api_port"],
                        tool.source["web_port"],
                    ):
                        writes.append("external")
                        route.abort()
                        return
                    if q.method == "GET" and path == ui.VIEWS[kind]["endpoint"]:
                        state["reads"] += 1
                        if state["hold"]:
                            state["held"].append(route)
                            return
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
                result = ui.exercise(
                    page, base, a.artifacts_dir, kind, role, 320, state
                )
                checks += result["checks"]
                screens += result["screenshots"]
                c.close()
        browser.close()
    after = {k: v for k, v in tool.source_tables().items() if k in protected}
    assert before == after and not errors and not writes
    checks.append(
        "all30 original protected tables including both vehicle receipt histories unchanged"
    )
    assert len(checks) == 49 and len(screens) == 18 and len(sessions) == 3
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                page_errors=errors,
                business_writes=writes,
                real_api=True,
                login_requests=3,
                distinct_role_accounts=3,
                independent_browser_contexts=9,
                simulated_transport_delay=True,
                deadline_seconds=30,
                simulated_browser_clock=True,
                fixture_writes=False,
                protected_before=before,
                protected_after=after,
            ),
            indent=2,
        )
        + "\n"
    )
    print(
        "PASS49 real catalog checks,18captures,30originaltables unchanged,zero fixture writes"
    )


if __name__ == "__main__":
    main()
