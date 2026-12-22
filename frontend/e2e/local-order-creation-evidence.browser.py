"""Download original real creation receipts from both views without business writes."""
import argparse, hashlib, json, sys, time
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
    p.add_argument("--pricing-results", type=Path, required=True)
    p.add_argument("--wait-request-window", action="store_true")
    a = p.parse_args(); tool = Recovery(); verify_target(tool)
    if a.wait_request_window:
        for _ in range(61): time.sleep(1)
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    fixture = json.loads(a.pricing_results.read_text()); receipt = fixture["creation_receipt"]
    actor, key, oid = receipt["actor_id"], fixture["request_key"], fixture["order_id"]
    for value in (actor, key, oid): assert str(UUID(value)) == value
    assert receipt["order_id"] == oid and receipt["request_key"] == key and receipt["pricing"]["total"] == "0.50"
    assert tool.source_sql(f"SELECT count(*) FROM order_creation_receipts WHERE actor_id='{actor}'::uuid AND request_key='{key}'::uuid AND order_id='{oid}'::uuid") == "1"
    tables = OPERATIONAL_TABLES | {"audit_logs"}; original = tool.source_tables()
    assert tables <= original.keys(); before = {t: original[t] for t in sorted(tables)}
    accounts = json.loads(local_test.ACCOUNTS.read_text())
    base = "http://localhost:" + str(tool.source["web_port"])
    api = "http://localhost:" + str(tool.source["api_port"]) + "/api/v1"
    slot = "delivery360-order-creation-review-v1:" + actor
    raw = json.dumps(dict(version=2, owner=actor, request_key=key))
    checks, errors, rejected, writes, reads, screens, downloads, requests = [], [], [], [], [], [], [], []
    def passed(text): checks.append(text); print("passed:", text, flush=True)
    passed("marked lab and original actor-owned creation fixture verified")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"])
        def login(role, preserve=False):
            c = browser.new_context(viewport=dict(width=390, height=844), locale="es-VE", timezone_id="America/Caracas", reduced_motion="reduce", service_workers="block", accept_downloads=True)
            c.set_default_timeout(20000); account = accounts[role]
            r = c.request.post(api + "/auth/login", form=dict(username=account["email"], password=account["password"]), max_redirects=0)
            assert r.status == 200; pair = r.json(); headers = {"Authorization": "Bearer " + pair["access_token"]}
            me = c.request.get(api + "/auth/me", headers=headers, max_redirects=0)
            assert me.status == 200 and me.json()["role"] == role
            c.add_cookies([dict(name="auth-token", value=pair["access_token"], url=base)])
            c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token'," + json.dumps(pair["access_token"]) + ");localStorage.setItem('refresh_token'," + json.dumps(pair["refresh_token"]) + ");")
            if preserve: c.add_init_script("sessionStorage.setItem(" + json.dumps(slot) + "," + json.dumps(raw) + ")")
            def guard(route):
                q = route.request; u = urlparse(q.url); path = u.path.rstrip("/")
                if u.hostname not in ("localhost", "127.0.0.1") or u.port not in (tool.source["web_port"], tool.source["api_port"]): rejected.append("external"); route.abort(); return
                if path.startswith("/api/v1/") and q.method not in ("GET", "OPTIONS") and path not in ("/api/v1/auth/login", "/api/v1/auth/refresh", "/api/v1/auth/logout", "/api/v1/notifications/read", "/api/v1/notifications/read-all"):
                    writes.append(dict(method=q.method, path=path)); route.abort(); return
                route.continue_()
            c.route("**/*", guard); page = c.new_page(); page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda q: requests.append(dict(method=q.method, path=urlparse(q.url).path)) if urlparse(q.url).path.startswith("/api/v1/orders/creation-requests/") else None)
            return c, page, headers, me.json()["id"]
        c, page, headers, owner = login("SUPERADMIN", True); assert owner == actor
        current = c.request.get(api + "/orders/" + oid, headers=headers, max_redirects=0)
        assert current.status == 200 and current.json()["pricing"]["total"] == "0.70"
        passed("real current price is0.70 while the immutable creation receipt retains0.50 USD")
        for width in (320, 390):
            if width == 390:
                c.close()
                c, page, _, reopened_owner = login("SUPERADMIN")
                assert reopened_owner == actor
            if width == 390: page.add_init_script("sessionStorage.setItem(" + json.dumps(slot) + "," + json.dumps(raw) + ")")
            expected_marker = raw
            page.set_viewport_size(dict(width=width, height=844))
            page.goto(base + "/manager/operations/orders/new", wait_until="domcontentloaded")
            expect(page.get_by_label("Clave de creación conservada", exact=True)).to_have_value(key)
            page.get_by_role("button", name="Buscar creación por clave", exact=True).click()
            d = page.get_by_role("dialog", name="Consultar creación de orden", exact=True)
            expect(d.get_by_label("Clave de creación a consultar", exact=True)).to_have_value("")
            d.get_by_label("Clave de creación a consultar", exact=True).fill(key)
            with page.expect_response(lambda r: r.request.method == "GET" and urlparse(r.url).path == "/api/v1/orders/creation-requests/" + key) as response:
                d.get_by_role("button", name="Consultar creación", exact=True).evaluate("b=>{b.click();b.click();}")
            assert response.value.status == 200 and response.value.json() == receipt
            reads.append(dict(width=width, actor_id=actor, request_key=key, status=200))
            result = d.get_by_role("status", name="Creación original verificada")
            expect(result).to_contain_text(oid); expect(result).to_contain_text("0,50"); expect(result).not_to_contain_text("0,70")
            expect(result).to_contain_text("No confirma un cobro")
            assert page.evaluate("k=>sessionStorage.getItem(k)", slot) == expected_marker
            result.get_by_text("USD 0,50", exact=True).scroll_into_view_if_needed()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            for b in d.locator("button").all(): assert b.evaluate("e=>{const r=e.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight;}")
            def download_from(root, view):
                before_reads = len(requests)
                b = root.get_by_role("button", name="Descargar comprobante de creación", exact=True)
                b.scroll_into_view_if_needed()
                with page.expect_download() as event: b.click()
                item = event.value
                assert item.suggested_filename == f"delivery360-comprobante-creacion-{key}.json" and item.failure() is None
                target = a.artifacts_dir / f"receipt-{view}-{width}.json"; item.save_as(target); data = target.read_bytes()
                assert json.loads(data) == dict(format="delivery360.order-creation-receipt", version=1, receipt=receipt)
                assert len(requests) == before_reads and page.evaluate("k=>sessionStorage.getItem(k)", slot) == expected_marker
                downloads.append(dict(width=width, view=view, file=target.name, filename=item.suggested_filename, sha256=hashlib.sha256(data).hexdigest(), extra_creation_requests=0))
                target = f"creation-evidence-{view}-{width}.png"; page.screenshot(path=str(a.artifacts_dir / target), animations="disabled"); screens.append(target)
                passed(f"{width}: {view} downloads the exact original receipt without another creation request or reminder change")
            download_from(d, "lookup")
            d.get_by_role("button", name="Cerrar consulta", exact=True).click()
            with page.expect_response(lambda r: r.request.method == "GET" and urlparse(r.url).path == "/api/v1/orders/creation-requests/" + key) as response:
                page.get_by_role("button", name="Consultar comprobante", exact=True).click()
            assert response.value.status == 200 and response.value.json() == receipt
            reads.append(dict(width=width, view="confirmed", actor_id=actor, request_key=key, status=200))
            confirmed = page.get_by_role("region", name="Creación confirmada de orden", exact=True)
            expect(confirmed).to_contain_text("0,50"); expect(confirmed).not_to_contain_text("0,70")
            download_from(confirmed, "confirmed")
        c.close()
        c, page, _, other = login("GERENTE"); assert other != actor
        page.goto(base + "/manager/operations/orders/new", wait_until="domcontentloaded")
        page.get_by_role("button", name="Buscar creación por clave", exact=True).click()
        d = page.get_by_role("dialog", name="Consultar creación de orden", exact=True)
        d.get_by_label("Clave de creación a consultar", exact=True).fill(key)
        with page.expect_response(lambda r: r.request.method == "GET" and urlparse(r.url).path == "/api/v1/orders/creation-requests/" + key) as response:
            d.get_by_role("button", name="Consultar creación", exact=True).click()
        assert response.value.status == 404
        expect(d.get_by_role("alert")).to_contain_text("No hay un comprobante disponible")
        expect(d.get_by_role("status", name="Creación original verificada")).to_have_count(0)
        expect(d.get_by_role("button", name="Descargar comprobante de creación", exact=True)).to_have_count(0)
        file = "creation-real-foreign-390.png"; page.screenshot(path=str(a.artifacts_dir / file), animations="disabled"); screens.append(file)
        passed("different real manager cannot recover another actor's creation receipt")
        c.close(); browser.close()
    after = tool.source_tables(); assert all(after[t] == value for t, value in before.items())
    assert not errors and not rejected and not writes and len(downloads) == 4
    passed("all protected table hashes remain unchanged with zero business writes")
    (a.artifacts_dir / "results.json").write_text(json.dumps(dict(checks=checks, screenshots=screens, downloads=downloads, reads=reads, observed_creation_requests=requests, page_errors=errors, rejected_writes=rejected, business_writes=writes,
        receipt_actor_id=actor, request_key=key, order_id=oid, original_total="0.50", current_total="0.70", reminder_unchanged=True, both_receipt_views=True, no_download_business_requests=True,
        original_snapshot_before=before, original_snapshot_after={t: after[t] for t in before}, protected_table_count=len(before), real_api=True), indent=2) + "\n")

if __name__ == "__main__": main()
