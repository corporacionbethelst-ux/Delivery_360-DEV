"""Daily dashboard CSV against the real API for three roles, preserving source tables."""

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES, verify_target
from playwright.sync_api import sync_playwright, expect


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
        "dashboard_ui", Path(__file__).with_name("dashboard-export.browser.py")
    )
    ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ui)
    tables = OPERATIONAL_TABLES | {"audit_logs"}
    source = tool.source_tables()
    assert tables <= source.keys()
    before = {t: source[t] for t in sorted(tables)}
    accounts = json.loads(local_test.ACCOUNTS.read_text())
    base = "http://localhost:" + str(tool.source["web_port"])
    api = "http://localhost:" + str(tool.source["api_port"]) + "/api/v1"
    checks, errors, rejected, writes, downloads, screens = [], [], [], [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for role in ("SUPERADMIN", "GERENTE", "OPERADOR"):
            mode = "operator" if role == "OPERADOR" else "manager"
            reads = []
            c = browser.new_context(
                viewport=dict(width=320, height=844),
                locale="es-VE",
                timezone_id="America/Caracas",
                reduced_motion="reduce",
                service_workers="block",
                accept_downloads=True,
            )
            c.set_default_timeout(20000)
            account = accounts[role]
            r = c.request.post(
                api + "/auth/login",
                form=dict(username=account["email"], password=account["password"]),
                max_redirects=0,
            )
            assert r.status == 200
            pair = r.json()
            me = c.request.get(
                api + "/auth/me",
                headers={"Authorization": "Bearer " + pair["access_token"]},
                max_redirects=0,
            )
            assert me.status == 200 and me.json()["role"] == role
            c.add_cookies(
                [dict(name="auth-token", value=pair["access_token"], url=base)]
            )
            c.add_init_script(
                "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"
                + json.dumps(pair["access_token"])
                + ");localStorage.setItem('refresh_token',"
                + json.dumps(pair["refresh_token"])
                + ");"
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
                if (
                    path.startswith("/api/v1/")
                    and q.method not in ("GET", "OPTIONS")
                    and path
                    not in (
                        "/api/v1/auth/login",
                        "/api/v1/auth/refresh",
                        "/api/v1/auth/logout",
                        "/api/v1/notifications/read",
                        "/api/v1/notifications/read-all",
                    )
                ):
                    writes.append(dict(method=q.method, path=path))
                    route.abort()
                    return
                if path == "/api/v1/dashboard/" + mode:
                    reads.append(q.method)
                route.continue_()

            c.route("**/*", guard)
            page = c.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))

            def matching_response(response, days):
                url = urlparse(response.url)
                return (
                    response.request.method == "GET"
                    and url.path == "/api/v1/dashboard/" + mode
                    and parse_qs(url.query).get("days") == [str(days)]
                )

            with page.expect_response(
                lambda response: matching_response(response, 7)
            ) as received:
                page.goto(base + "/" + mode, wait_until="domcontentloaded")
            response = received.value
            assert response.status == 200
            value = response.json()
            assert len(value["series"]) == 7
            expect(page.get_by_test_id("Pedidos creados")).to_be_visible()
            for days, width in [(7, 320), (1, 390)]:
                if days == 1:
                    page.set_viewport_size(dict(width=width, height=844))
                    with page.expect_response(
                        lambda response: matching_response(response, 1)
                    ) as received:
                        page.get_by_label("Período", exact=True).select_option("1")
                    response = received.value
                    assert response.status == 200
                    value = response.json()
                    expect(
                        page.get_by_role("table", name="Actividad diaria").locator(
                            "tbody tr"
                        )
                    ).to_have_count(1)
                    expect(
                        page.get_by_role(
                            "button", name="Descargar actividad CSV", exact=True
                        )
                    ).to_be_enabled()
                assert len(value["series"]) == days
                calendar = page.get_by_role("region", name="Calendario del período")
                expect(calendar).to_be_visible()
                expect(calendar).to_contain_text(value["timezone"])
                times = calendar.locator("time")
                expect(times).to_have_count(2)
                expect(times.nth(0)).to_have_attribute("datetime", value["period_start"])
                expect(times.nth(1)).to_have_attribute("datetime", value["period_end"])
                count = len(reads)
                name = f"daily-{role}-{days}.csv"
                ui.save(page, a.artifacts_dir, name, value)
                assert len(reads) == count
                downloads.append(
                    dict(file=name, role=role, days=days, extra_dashboard_reads=0)
                )
                ui.bounded(page)
                name = f"dashboard-{role}-{width}.png"
                page.screenshot(path=str(a.artifacts_dir / name), animations="disabled")
                screens.append(name)
                checks.append(
                    f"{role}:{days}: real displayed cohorts exported with exact original period and no extra HTTP"
                )
            c.close()
        browser.close()
    after = tool.source_tables()
    assert (
        all(after[t] == value for t, value in before.items())
        and not errors
        and not rejected
        and not writes
    )
    checks.append("all28original protected tables unchanged")
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                downloads=downloads,
                screenshots=screens,
                page_errors=errors,
                business_writes=writes,
                rejected=rejected,
                real_api=True,
                protected_before=before,
                protected_after={t: after[t] for t in before},
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS real dashboard exports;3roles/6CSV/28tables unchanged")


if __name__ == "__main__":
    main()
