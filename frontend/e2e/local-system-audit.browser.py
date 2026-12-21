"""Real administrative audit reads/CSV and mobile cards on the owned laboratory."""

import argparse
import csv
import io
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import verify_target, snapshot, OPERATIONAL_TABLES


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    p.add_argument("--wait-request-window", action="store_true")
    args = p.parse_args()
    tool = Recovery()
    image = verify_target(tool)
    if args.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    base = "http://localhost:" + str(tool.source["web_port"])
    api = "http://localhost:" + str(tool.source["api_port"]) + "/api/v1"
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    checks = []
    errors = []
    blocked = []
    reads = []

    def passed(label):
        checks.append(label)
        print("passed:", label, flush=True)

    def protected():
        tables = tool.source_tables()
        result = snapshot(tool, "operational-pages")
        assert set(result) == OPERATIONAL_TABLES
        assert "zone_deletion_receipts" in result and "audit_logs" in tables
        return {**result, "audit_logs": tables["audit_logs"]}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 1050},
            timezone_id="Asia/Tokyo",
            accept_downloads=True,
            service_workers="block",
        )
        account = json.loads(local_test.ACCOUNTS.read_text())["GERENTE"]
        login = context.request.post(
            api + "/auth/login",
            form={"username": account["email"], "password": account["password"]},
            max_redirects=0,
        )
        assert login.status == 200
        tokens = login.json()
        assert all(
            isinstance(tokens.get(k), str) and tokens[k]
            for k in ["access_token", "refresh_token"]
        )
        headers = {"Authorization": "Bearer " + tokens["access_token"]}
        me = context.request.get(api + "/auth/me", headers=headers, max_redirects=0)
        assert me.status == 200 and me.json()["role"] == "GERENTE"
        before = protected()
        context.add_cookies(
            [
                {
                    "name": "auth-token",
                    "value": tokens["access_token"],
                    "url": base,
                    "sameSite": "Lax",
                }
            ]
        )
        context.add_init_script(
            "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"
            + json.dumps(tokens["access_token"])
            + ");localStorage.setItem('refresh_token',"
            + json.dumps(tokens["refresh_token"])
            + ");"
        )

        def gate(route):
            request = route.request
            target = urlparse(request.url)
            if target.hostname not in ("localhost", "127.0.0.1") or target.port not in (
                tool.source["web_port"],
                tool.source["api_port"],
            ):
                blocked.append("external")
                route.abort()
                return
            if target.path.startswith("/api/v1/") and request.method not in (
                "GET",
                "OPTIONS",
            ):
                blocked.append("mutation")
                route.abort()
                return
            route.continue_()

        context.route("**/*", gate)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        summary = page.get_by_role("region", name="Resumen global de auditoría")
        try:
            page.goto(base + "/manager/admin/audit", wait_until="domcontentloaded")
            assert urlparse(page.url).path == "/manager/admin/audit"
            expect(summary.get_by_text("Eventos correctos", exact=True)).to_be_visible()
        except Exception:
            page.screenshot(
                path=str(args.artifacts_dir / "navigation-failure.png"),
                animations="disabled",
            )
            local_test.write_private(
                args.artifacts_dir / "navigation-failure.json",
                json.dumps(
                    {
                        "path": urlparse(page.url).path,
                        "blocked_requests": blocked,
                        "page_errors": errors,
                    },
                    indent=2,
                )
                + "\n",
            )
            raise
        expect(summary.get_by_text("Advertencias", exact=True)).to_be_visible()
        expect(summary.get_by_text("Fallos", exact=True)).to_be_visible()
        expect(summary.get_by_text("Por confirmar", exact=True)).to_have_count(0)

        def get(path):
            response = context.request.get(api + path, headers=headers, max_redirects=0)
            assert response.status == 200
            reads.append({"path": path.split("?")[0], "status": response.status})
            return response

        data = get("/audit/summary").json()
        assert (
            sum(data["by_status"].values())
            == sum(data["by_action"].values())
            == sum(data["by_success"].values())
            == data["total"]
        )
        passed(
            "real summary classified totals share one result and render all three categories"
        )
        catalog = get("/audit?limit=50&offset=0").json()
        assert (
            catalog["limit"] == 50
            and catalog["offset"] == 0
            and len(catalog["items"]) == min(50, catalog["total"])
        )
        expect(
            page.get_by_role("button", name="Exportar CSV", exact=True)
        ).to_be_enabled()
        passed("real server total and bounded event page load without business writes")
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            page.wait_for_function(
                "document.querySelector('aside').getBoundingClientRect().right<=1"
            )
            summary.scroll_into_view_if_needed()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            page.screenshot(
                path=str(args.artifacts_dir / f"real-audit-summary-{width}.png"),
                animations="disabled",
            )
        passed("real classified cards remain readable without document overflow320390")
        if catalog["total"] <= 5000:
            page.get_by_role("button", name="Exportar CSV", exact=True).click()
            dialog = page.get_by_role("dialog", name="Exportar auditoría", exact=True)
            expect(dialog).to_contain_text("conjunto completo")
            for width in (320, 390):
                page.set_viewport_size({"width": width, "height": 844})
                button = dialog.get_by_role("button", name="Descargar CSV", exact=True)
                button.scroll_into_view_if_needed()
                assert button.evaluate(
                    "e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}"
                )
                page.screenshot(
                    path=str(args.artifacts_dir / f"real-audit-export-{width}.png"),
                    animations="disabled",
                )
            with page.expect_download() as info:
                dialog.get_by_role("button", name="Descargar CSV", exact=True).click()
            download = info.value
            exported = list(
                csv.DictReader(
                    io.StringIO(Path(download.path()).read_text(encoding="utf-8-sig"))
                )
            )
            current = get("/audit?limit=1&offset=0").json()
            assert len(exported) == catalog["total"] == current["total"]
            passed(
                "real complete CSV row count equals unchanged server catalog without storing business rows"
            )
        else:
            raise AssertionError(
                "Laboratory requires bounded audit data for complete export acceptance"
            )
        after = protected()
        assert before == after and not blocked and not errors
        passed(
            "27protected tables including audit history unchanged and no unexpected requests or page errors"
        )
        result = {
            "real_api": True,
            "role": "GERENTE",
            "api_image_id": image,
            "checks": checks,
            "reads": reads,
            "exported_rows": len(exported),
            "original_tables_preserved": 27,
            "protected_snapshots": {"before": before, "after": after},
            "blocked_requests": blocked,
            "page_errors": errors,
            "mobile_widths": [320, 390],
            "no_business_writes": True,
            "login_changes_auth_metadata": True,
        }
        local_test.write_private(
            args.artifacts_dir / "results.json", json.dumps(result, indent=2) + "\n"
        )
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
