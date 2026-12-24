"""Read complete inventory through real API; original tables unchanged after fixtures."""

import argparse, importlib.util, json, sys, time
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4, UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES, verify_target
from playwright.sync_api import sync_playwright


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
        "directory_ui", Path(__file__).with_name("rider-directory.browser.py")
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
    downloads = []
    errors = []
    writes = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for role in ["SUPERADMIN", "GERENTE"]:
            c = b.new_context(
                viewport=dict(width=320, height=844),
                locale="es-VE",
                reduced_motion="reduce",
                service_workers="block",
                accept_downloads=True,
            )
            c.set_default_timeout(20000)
            account = accounts[role]
            login = c.request.post(
                api + "/auth/login",
                form=dict(username=account["email"], password=account["password"]),
                max_redirects=0,
            )
            assert login.status == 200
            pair = login.json()
            c.add_cookies(
                [dict(name="auth-token", value=pair["access_token"], url=base)]
            )
            c.add_init_script(
                "if(location.origin === "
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
            state = dict(reads=[], fail_next=False)
            prefix = "D290" + uuid4().hex[:8].upper()
            ids = [str(uuid4()) for _ in range(51)]
            assert prefix.isalnum()
            user_ids = [str(uuid4()) for _ in range(51)]
            values = ",".join(
                "('"
                + id
                + "','"
                + prefix
                + str(i)
                + "@directory.test','fixture-not-for-login','"
                + prefix
                + "','"
                + str(i).zfill(4)
                + "','REPARTIDOR',"
                + ("NULL" if i == 50 else "true")
                + ",0)"
                for i, id in enumerate(user_ids)
            )
            tool.source_sql(
                "INSERT INTO users(id,email,hashed_password,first_name,last_name,role,is_active,token_version) VALUES "
                + values
            )
            values = ",".join(
                "('"
                + id
                + "','"
                + user_ids[i]
                + "',"
                + ("NULL" if i == 50 else "'ACTIVO'")
                + ","
                + ("NULL" if i == 50 else "true")
                + ",'BRONCE','PROPIO',"
                + ("NULL" if i == 50 else "timezone('UTC',statement_timestamp())")
                + ")"
                for i, id in enumerate(ids)
            )
            tool.source_sql(
                "INSERT INTO riders(id,user_id,status,is_online,tier,vehicle_ownership_type,created_at) VALUES "
                + values
            )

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
                if q.method == "GET" and path == "/api/v1/riders/directory":
                    state["reads"].append(q.url)
                    if state["fail_next"]:
                        state["fail_next"] = False
                        route.fulfill(
                            status=503,
                            json={"detail": "synthetic transport fault"},
                            headers={"access-control-allow-origin": base},
                        )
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
            try:
                r = ui.exercise(page, base, a.artifacts_dir, role, 320, state, prefix)
                checks += r["checks"]
                screens += r["screenshots"]
                downloads += r["downloads"]
            finally:
                for id in ids:
                    assert str(UUID(id)) == id
                quoted = ",".join("'" + id + "'" for id in ids)
                user_quoted = ",".join("'" + id + "'" for id in user_ids)
                assert (
                    tool.source_sql(
                        "SELECT count(*) FROM riders WHERE id IN ("
                        + quoted
                        + ") AND user_id IN ("
                        + user_quoted
                        + ")"
                    ).strip()
                    == "51"
                )
                assert (
                    tool.source_sql(
                        "SELECT count(*) FROM users WHERE id IN ("
                        + user_quoted
                        + ") AND first_name='"
                        + prefix
                        + "'"
                    ).strip()
                    == "51"
                )
                tool.source_sql(
                    "DELETE FROM riders WHERE id IN ("
                    + quoted
                    + ") AND user_id IN ("
                    + user_quoted
                    + ")"
                )
                tool.source_sql(
                    "DELETE FROM users WHERE id IN ("
                    + user_quoted
                    + ") AND first_name='"
                    + prefix
                    + "'"
                )
                c.close()
        b.close()
    after = {k: v for k, v in tool.source_tables().items() if k in protected}
    assert before == after and not errors and not writes
    checks.append(
        "all30 original protected tables including both vehicle receipt histories unchanged"
    )
    assert len(checks) == 13 and len(screens) == 4 and len(downloads) == 4
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                downloads=downloads,
                page_errors=errors,
                business_writes=writes,
                real_api=True,
                simulated_read_failure=True,
                protected_before=before,
                protected_after=after,
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS13 real directory checks,4captures,4summaries,30tables unchanged")


if __name__ == "__main__":
    main()
