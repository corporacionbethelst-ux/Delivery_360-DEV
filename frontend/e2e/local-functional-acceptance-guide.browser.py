"""Real QA accounts validate the functional guide without business writes or human approval."""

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
    p.add_argument("--revision", required=True)
    p.add_argument("--wait-request-window", action="store_true")
    a = p.parse_args()
    tool = Recovery()
    verify_target(tool)
    from scripts.local_acceptance import revision

    revision(a.revision)
    if a.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location(
        "functional_guide_ui",
        Path(__file__).with_name("functional-acceptance-guide.browser.py"),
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
    checks, screens, downloads, errors, writes, rejected, plans, closures = (
        [],
        [],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for role in ["SUPERADMIN", "GERENTE"]:
            account = accounts[role]
            pair = None
            owner = None
            for width in [320, 1280]:
                c = browser.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                    accept_downloads=True,
                )
                c.set_default_timeout(20000)
                if pair is None:
                    response = c.request.post(
                        api + "/auth/login",
                        form=dict(
                            username=account["email"], password=account["password"]
                        ),
                        max_redirects=0,
                    )
                    assert response.status == 200
                    pair = response.json()
                    me = c.request.get(
                        api + "/auth/me",
                        headers={"Authorization": "Bearer " + pair["access_token"]},
                        max_redirects=0,
                    )
                    assert me.status == 200
                    identity = me.json()
                    assert identity["role"] == role
                    owner = identity["id"]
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

                def guard(route):
                    q = route.request
                    u = urlparse(q.url)
                    path = u.path.rstrip("/")
                    if u.hostname not in ("localhost", "127.0.0.1") or u.port not in (
                        tool.source["web_port"],
                        tool.source["api_port"],
                    ):
                        rejected.append("external")
                        route.abort()
                        return
                    if path.startswith("/api/v1/") and q.method not in (
                        "GET",
                        "OPTIONS",
                    ):
                        writes.append(dict(method=q.method, path=path))
                        route.abort()
                        return
                    route.continue_()

                c.route("**/*", guard)
                page = c.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                result = ui.exercise(
                    page, base, a.artifacts_dir, role, width, owner, a.revision
                )
                checks += result["checks"]
                screens += result["screenshots"]
                downloads += result["downloads"]
                plans += result["capacity_plans"]
                closures += result["closure_plans"]
                c.close()
        browser.close()
    after = tool.source_tables()
    assert all(after[k] == v for k, v in before.items())
    assert (
        len(checks) == 60
        and len(screens) == 36
        and len(downloads) == 4
        and len(plans) == 4
        and len(closures) == 4
        and not errors
        and not writes
        and not rejected
    )
    checks.append(
        "all30original operational, audit and vehicle receipt tables unchanged"
    )
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                downloads=downloads,
                capacity_plans=plans,
                closure_plans=closures,
                page_errors=errors,
                business_writes=writes,
                rejected=rejected,
                real_accounts=True,
                role_accounts=2,
                browser_contexts=4,
                login_requests=2,
                protected_before=before,
                protected_after={k: after[k] for k in before},
                human_acceptance=False,
                changes_readiness=False,
                source_revision=a.revision,
            ),
            indent=2,
        )
        + "\n"
    )
    print(
        "PASS61 real functional guide checks,36captures,4partial declarations,4capacityplans,4closureplans,30protected tables unchanged"
    )


if __name__ == "__main__":
    main()
