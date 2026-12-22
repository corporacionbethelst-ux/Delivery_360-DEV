"""Real owner downloads and same-key replay of an already committed lab receipt."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES, verify_target
from playwright.sync_api import sync_playwright, expect


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    p.add_argument("--fixture-results", type=Path, required=True)
    p.add_argument("--wait-request-window", action="store_true")
    a = p.parse_args()
    tool = Recovery()
    verify_target(tool)
    if a.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    fixture = json.loads(a.fixture_results.read_text())
    assert fixture["receipt_fixture_only_added"] and fixture["deleted_fixture_zone_absent"]
    actor, key, zone = (fixture[k] for k in ("receipt_actor_id", "retained_receipt_key", "fixture_zone_id"))
    for value in (actor, key, zone):
        assert str(UUID(value)) == value
    # Refuse to exercise a new deletion: this test can only replay a committed receipt.
    assert tool.source_sql(f"SELECT count(*) FROM zones WHERE id='{zone}'::uuid") == "0"
    assert tool.source_sql(f"SELECT count(*) FROM zone_deletion_receipts WHERE actor_id='{actor}'::uuid AND request_key='{key}'::uuid AND zone_id='{zone}'::uuid") == "1"
    tables = OPERATIONAL_TABLES | {"audit_logs"}
    before = tool.source_tables()
    assert tables <= before.keys()
    before = {name: before[name] for name in sorted(tables)}
    accounts = json.loads(local_test.ACCOUNTS.read_text())
    base = "http://localhost:" + str(tool.source["web_port"])
    api = "http://localhost:" + str(tool.source["api_port"]) + "/api/v1"
    checks, errors, rejected, screens, downloads, browser_writes = [], [], [], [], [], []

    def passed(text):
        checks.append(text)
        print("passed:", text, flush=True)

    passed("marked lab, deleted disposable zone and existing actor-owned receipt verified before replay")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"])

        def login(role):
            c = browser.new_context(viewport=dict(width=390, height=844), locale="es-VE",
                timezone_id="America/Caracas", reduced_motion="reduce", service_workers="block", accept_downloads=True)
            c.set_default_timeout(20000)
            account = accounts[role]
            r = c.request.post(api + "/auth/login", form=dict(username=account["email"], password=account["password"]), max_redirects=0)
            assert r.status == 200
            pair = r.json()
            headers = {"Authorization": "Bearer " + pair["access_token"]}
            me = c.request.get(api + "/auth/me", headers=headers, max_redirects=0)
            assert me.status == 200 and me.json()["role"] == role
            c.add_cookies([dict(name="auth-token", value=pair["access_token"], url=base)])
            c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token'," + json.dumps(pair["access_token"]) + ");localStorage.setItem('refresh_token'," + json.dumps(pair["refresh_token"]) + ");")

            def guard(route):
                q = route.request
                u = urlparse(q.url)
                path = u.path.rstrip("/")
                if u.hostname not in ("localhost", "127.0.0.1") or u.port not in (tool.source["web_port"], tool.source["api_port"]):
                    rejected.append("external")
                    route.abort()
                    return
                if path.startswith("/api/v1/") and q.method not in ("GET", "OPTIONS") and path not in (
                    "/api/v1/auth/login", "/api/v1/auth/refresh", "/api/v1/auth/logout", "/api/v1/notifications/read", "/api/v1/notifications/read-all"):
                    browser_writes.append(dict(method=q.method, path=path))
                    route.abort()
                    return
                route.continue_()

            c.route("**/*", guard)
            page = c.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            return c, page, headers, me.json()["id"]

        c, page, headers, owner = login("SUPERADMIN")
        assert owner == actor
        response = c.request.get(api + "/zones/deletion-requests/" + key, headers=headers, max_redirects=0)
        assert response.status == 200
        receipt = response.json()
        assert receipt["actor_id"] == actor and receipt["request_key"] == key and receipt["zone_id"] == zone
        revision = receipt["metadata_revision"]
        assert len(revision) == 64 and all(ch in "0123456789abcdef" for ch in revision)
        # This request is explicit and separate from the UI downloads; it must return the original receipt.
        response = c.request.post(api + f"/zones/{zone}/deletion-requests/{key}", headers={**headers, "If-Match": '"' + revision + '"'}, max_redirects=0)
        assert response.status == 200 and response.json() == receipt
        passed("one explicit real same-key POST after the zone is gone returns the identical immutable receipt")
        for width in (320, 390):
            page.set_viewport_size(dict(width=width, height=844))
            page.goto(base + "/manager/fleet/zones", wait_until="domcontentloaded")
            page.get_by_role("button", name="Consultar comprobante de eliminación", exact=True).click()
            d = page.get_by_role("dialog")
            d.get_by_label("Clave a consultar", exact=True).fill(key)
            expect(d.get_by_role("button", name="Descargar comprobante operativo", exact=True)).to_have_count(0)
            d.get_by_role("button", name="Buscar comprobante", exact=True).click()
            expect(d.get_by_role("status", name="Comprobante de eliminación verificado")).to_contain_text(zone)
            expect(d).to_contain_text("sin firma digital")
            with page.expect_download() as pending:
                d.get_by_role("button", name="Descargar comprobante operativo", exact=True).click()
            download = pending.value
            filename = f"delivery360-comprobante-zona-{key}.json"
            assert download.suggested_filename == filename and download.failure() is None
            path = a.artifacts_dir / f"receipt-{width}.json"
            download.save_as(path)
            raw = path.read_bytes()
            assert json.loads(raw) == dict(format="delivery360.zone-deletion-receipt", version=1, receipt=receipt)
            downloads.append(dict(width=width, file=path.name, filename=filename, sha256=hashlib.sha256(raw).hexdigest()))
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            for b in d.locator("button").all():
                assert b.evaluate("e=>{const r=e.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight;}")
            filename = f"receipt-evidence-owner-{width}.png"
            page.screenshot(path=str(a.artifacts_dir / filename), animations="disabled")
            screens.append(filename)
            passed(f"{width}: original owner downloads exact real receipt with no browser business writes")
        c.close()
        c, page, _, other = login("GERENTE")
        assert other != actor
        page.goto(base + "/manager/fleet/zones", wait_until="domcontentloaded")
        page.get_by_role("button", name="Consultar comprobante de eliminación", exact=True).click()
        d = page.get_by_role("dialog")
        d.get_by_label("Clave a consultar", exact=True).fill(key)
        d.get_by_role("button", name="Buscar comprobante", exact=True).click()
        expect(d.get_by_role("alert")).to_contain_text("No hay un comprobante disponible")
        expect(d.get_by_role("button", name="Descargar comprobante operativo", exact=True)).to_have_count(0)
        filename = "receipt-evidence-foreign-390.png"
        page.screenshot(path=str(a.artifacts_dir / filename), animations="disabled")
        screens.append(filename)
        passed("a different real manager cannot read or download the owner's receipt")
        c.close()
        browser.close()
    after = tool.source_tables()
    assert all(after[name] == value for name, value in before.items())
    assert not errors and not rejected and not browser_writes and len(downloads) == 2
    passed("every protected original table including receipts remains byte-for-byte unchanged")
    (a.artifacts_dir / "results.json").write_text(json.dumps(dict(checks=checks, screenshots=screens, downloads=downloads,
        page_errors=errors, rejected_writes=rejected, browser_business_writes=browser_writes,
        explicit_api_replay=dict(method="POST", zone_id=zone, request_key=key, actor_id=actor, identical_receipt=True),
        original_snapshot_before=before, original_snapshot_after={name: after[name] for name in before},
        protected_table_count=len(before), no_business_data_changed=True, real_api=True), indent=2) + "\n")


if __name__ == "__main__":
    main()
