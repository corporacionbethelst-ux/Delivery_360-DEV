"""Exercise actual atomic administrative changes, lost acknowledgements and recovery history."""

import argparse, importlib.util, json, sys, time
from pathlib import Path
from uuid import UUID, uuid4
from urllib.parse import urlparse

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
        "change_ui", Path(__file__).with_name("vehicle-change.browser.py")
    )
    ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ui)
    all_before = tool.source_tables()
    protected = OPERATIONAL_TABLES | {"audit_logs", "vehicle_creation_receipts"}
    before = {k: all_before[k] for k in sorted(protected)}
    assert len(before) == 29
    accounts = json.loads(local_test.ACCOUNTS.read_text())
    base = "http://localhost:" + str(tool.source["web_port"])
    api = "http://localhost:" + str(tool.source["api_port"]) + "/api/v1"
    checks = []
    screens = []
    downloads = []
    errors = []
    rejected = []
    receipts = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for role in ["SUPERADMIN", "GERENTE"]:
            c = browser.new_context(
                viewport=dict(width=320, height=844),
                locale="es-VE",
                reduced_motion="reduce",
                service_workers="block",
                accept_downloads=True,
            )
            c.set_default_timeout(20000)
            account = accounts[role]

            def login():
                r = c.request.post(
                    api + "/auth/login",
                    form=dict(username=account["email"], password=account["password"]),
                    max_redirects=0,
                )
                assert r.status == 200
                return r.json()

            pair = login()
            headers = {"Authorization": "Bearer " + pair["access_token"]}
            me = c.request.get(api + "/auth/me", headers=headers, max_redirects=0)
            assert me.status == 200 and me.json()["role"] == role
            actor = me.json()["id"]
            plate = "T270" + uuid4().hex[:12].upper()
            created = c.request.post(
                api + "/vehicles",
                headers=headers,
                data=dict(
                    plate=plate,
                    type="MOTO",
                    model="Model",
                    color="Blue",
                    year=2026,
                    notes="Before",
                ),
                max_redirects=0,
            )
            assert created.status == 201
            vehicle = str(UUID(created.json()["id"]))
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
            state = dict(
                posts=[], lookups=[], reads=[], receipts=[], reserved_before_post=False
            )

            def guard(route):
                q = route.request
                u = urlparse(q.url)
                path = u.path.rstrip("/")
                if u.hostname not in ("localhost", "127.0.0.1") or u.port not in (
                    tool.source["api_port"],
                    tool.source["web_port"],
                ):
                    rejected.append("external")
                    route.abort()
                    return
                if q.method == "POST" and path == f"/api/v1/vehicles/{vehicle}/changes":
                    key = str(UUID(q.headers["idempotency-key"]))
                    body = q.post_data_json
                    saved = page.evaluate(
                        "v=>JSON.parse(sessionStorage.getItem('delivery360.vehicle-change.v1:'+v.actor+':'+v.vehicle))",
                        dict(actor=actor, vehicle=vehicle),
                    )
                    state["reserved_before_post"] = (
                        saved["request_key"] == key
                        and saved["expected_revision"] == body["expected_revision"]
                    )
                    assert state["reserved_before_post"]
                    assert body["changes"] == (
                        {"color": "Red"}
                        if not state["posts"]
                        else {"notes": "NOTE_AFTER_270"}
                    )
                    state["posts"].append(dict(key=key, body=body))
                    r = route.fetch(max_redirects=0)
                    assert r.status == 201
                    value = r.json()
                    assert (
                        value["actor_id"] == actor
                        and value["vehicle_id"] == vehicle
                        and value["original"]["changes"] == body["changes"]
                    )
                    state["receipts"].append(value)
                    route.abort("failed")
                    return
                if q.method == "GET" and path == f"/api/v1/vehicles/{vehicle}":
                    state["reads"].append(path)
                if q.method == "GET" and path.startswith("/api/v1/vehicles/changes/"):
                    state["lookups"].append(path)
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
                    rejected.append(dict(method=q.method, path=path))
                    route.abort()
                    return
                route.continue_()

            c.route("**/*", guard)
            try:
                result = ui.exercise(
                    page, base, a.artifacts_dir, actor, vehicle, role, 320, state
                )
                checks += result["checks"]
                screens += result["screenshots"]
                downloads += result["downloads"]
                assert len(state["receipts"]) == 2
            finally:
                assert plate.startswith("T270") and plate.isalnum()
                assert (
                    tool.source_sql(
                        "SELECT plate FROM vehicles WHERE id='" + vehicle + "'"
                    ).strip()
                    == plate
                )
                tool.source_sql(
                    "DELETE FROM vehicles WHERE id='"
                    + vehicle
                    + "' AND plate='"
                    + plate
                    + "'"
                )
                tool.source_sql(
                    "DELETE FROM audit_logs WHERE resource_type='Vehicle' AND resource_id='"
                    + vehicle
                    + "'"
                )
            pair = login()
            for value in state["receipts"]:
                h = {
                    "Authorization": "Bearer " + pair["access_token"],
                    "Idempotency-Key": value["request_key"],
                }
                body = {
                    k: value["original"][k] for k in ("expected_revision", "changes")
                }
                r = c.request.post(
                    api + f"/vehicles/{vehicle}/changes",
                    headers=h,
                    data=body,
                    max_redirects=0,
                )
                assert r.status == 201 and r.json() == value
                receipts.append(value)
            assert (
                tool.source_sql(
                    "SELECT count(*) FROM vehicles WHERE id='" + vehicle + "'"
                ).strip()
                == "0"
            )
            checks.append(
                role
                + ":both original changes replay after deletion without reapplying or resurrection"
            )
            c.close()
        browser.close()
    after = tool.source_tables()
    assert all(after[t] == v for t, v in before.items()) and not errors and not rejected
    assert (
        after["vehicle_change_receipts"]["rows"]
        == all_before["vehicle_change_receipts"]["rows"] + 4
    )
    checks += [
        "all29 original protected tables unchanged",
        "four original change receipts retained for recovery",
    ]
    assert len(checks) == 18 and len(screens) == 6 and len(downloads) == 2
    (a.artifacts_dir / "retained-receipts.json").write_text(
        json.dumps(receipts, indent=2) + "\n"
    )
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                downloads=downloads,
                page_errors=errors,
                rejected_writes=rejected,
                real_api=True,
                protected_before=before,
                protected_after={t: after[t] for t in before},
                retained_receipts=4,
                receipt_table_before=all_before["vehicle_change_receipts"],
                receipt_table_after=after["vehicle_change_receipts"],
            ),
            indent=2,
        )
        + "\n"
    )
    print(
        "PASS18 real administrative change checks,6captures,29tables unchanged,4retained receipts"
    )


if __name__ == "__main__":
    main()
