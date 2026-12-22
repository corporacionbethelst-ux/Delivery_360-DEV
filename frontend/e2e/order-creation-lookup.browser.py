"""Explicit creation receipt reads with intercepted APIs; no business writes."""
import argparse, json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:3072")
    p.add_argument("--chromium", required=True)
    p.add_argument("--artifacts-dir", type=Path, required=True)
    a = p.parse_args(); base = a.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    actor = "11111111-1111-4111-8111-111111111111"
    key = "11111111-1111-4111-8111-111111111120"
    oid = "123e4567-e89b-42d3-a456-426614174000"
    slot = "delivery360-order-creation-review-v1:" + actor
    checks, reads, writes, errors, screens = [], [], [], [], []
    cases = ("superadmin", "gerente", "operador", "missing", "denied", "contradictory", "invalid-key", "pending", "legacy")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"])
        for width in (320, 390):
            for case in cases:
                role = {"gerente": "GERENTE", "operador": "OPERADOR"}.get(case, "SUPERADMIN")
                raw = json.dumps(dict(version=2, owner=actor, request_key=key)) if case == "pending" else json.dumps(dict(version=1, owner=actor, nonce=key)) if case == "legacy" else None
                c = browser.new_context(viewport=dict(width=width, height=844), locale="es-VE", reduced_motion="reduce", service_workers="block")
                c.set_default_timeout(15000); c.set_default_navigation_timeout(90000)
                c.add_cookies([dict(name="auth-token", value="synthetic208", url=base)])
                c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic208');localStorage.setItem('refresh_token','refresh208');")
                if raw is not None: c.add_init_script("sessionStorage.setItem(" + json.dumps(slot) + "," + json.dumps(raw) + ")")
                c.route_web_socket("**/*", lambda ws: None)
                start = len(reads)
                def route(r):
                    q = r.request; u = urlparse(q.url); path = u.path.rstrip("/")
                    h = {"access-control-allow-origin": base, "access-control-allow-headers": "authorization,content-type", "access-control-allow-methods": "GET,OPTIONS"}
                    if q.method == "OPTIONS": r.fulfill(status=204, headers=h)
                    elif q.method not in ("GET", "OPTIONS"):
                        writes.append(dict(method=q.method, path=path)); r.abort()
                    elif path.endswith(("/auth/me", "/users/me")):
                        r.fulfill(json=dict(id=actor, role=role, is_active=True, email="lookup208@example.test", first_name="Prueba", last_name="Local"), headers=h)
                    elif path == "/api/v1/orders/creation-requests/" + key:
                        reads.append(dict(width=width, case=case, method="GET", path=path))
                        if case in ("missing", "denied"): r.fulfill(status=404 if case == "missing" else 403, json=dict(detail="private208"), headers=h)
                        else:
                            value = dict(version=1, actor_id=actor, request_key=key, order_id=oid, created_at="2026-12-21T00:00:00Z", pricing=dict(version=1, revision=1, currency="USD", subtotal="0.30", delivery_fee="0.20", total="0.60" if case == "contradictory" else "0.50"))
                            r.fulfill(json=value, headers=h)
                    elif path.startswith("/api/v1/") or u.netloc != urlparse(base).netloc: r.fulfill(json=dict(items=[], unread_count=0), headers=h)
                    else: r.continue_()
                c.route("**/*", route)
                page = c.new_page(); page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(base + "/manager/operations/orders/new", wait_until="domcontentloaded")
                page.get_by_role("button", name="Buscar creación por clave", exact=True).click()
                d = page.get_by_role("dialog", name="Consultar creación de orden", exact=True)
                assert len(reads) == start
                expect(d.get_by_label("Clave de creación a consultar", exact=True)).to_have_value("")
                d.get_by_label("Clave de creación a consultar", exact=True).fill("bad" if case == "invalid-key" else key)
                d.get_by_role("button", name="Consultar creación", exact=True).evaluate("b=>{b.click();b.click();}")
                if case in ("missing", "denied", "contradictory", "invalid-key"):
                    expect(d.get_by_role("alert")).to_be_visible()
                    expect(d.get_by_role("status", name="Creación original verificada")).to_have_count(0)
                    expect(d.get_by_role("button", name="Ver estado actual de la orden", exact=True)).to_have_count(0)
                    if case == "missing": expect(d).to_contain_text("no demuestra")
                else:
                    s = d.get_by_role("status", name="Creación original verificada")
                    expect(s).to_contain_text(oid); expect(s).to_contain_text("0,30"); expect(s).to_contain_text("0,20"); expect(s).to_contain_text("0,50")
                    expect(s).to_contain_text("20/12/26"); expect(s).to_contain_text("No confirma un cobro")
                    s.get_by_text("USD 0,50", exact=True).scroll_into_view_if_needed()
                expect(d).not_to_contain_text("private208")
                assert len(reads) - start == (0 if case == "invalid-key" else 1)
                assert page.evaluate("k=>sessionStorage.getItem(k)", slot) == raw
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                for b in d.locator("button").all(): assert b.evaluate("e=>{const r=e.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight;}")
                filename = f"creation-lookup-{case}-{width}.png"
                page.screenshot(path=str(a.artifacts_dir / filename), animations="disabled"); screens.append(filename)
                d.get_by_role("button", name="Cerrar consulta", exact=True).click()
                if case == "pending": expect(page.get_by_label("Clave de creación conservada", exact=True)).to_have_value(key)
                if case == "legacy": expect(page.get_by_label("Clave de creación conservada", exact=True)).to_have_count(0)
                assert page.evaluate("k=>sessionStorage.getItem(k)", slot) == raw
                checks.append(f"{width}: {case}; actor-owned explicit creation GET and unchanged reminder")
                c.close()
        browser.close()
    assert len(checks) == 18 and len(reads) == 16 and not writes and not errors
    (a.artifacts_dir / "results.json").write_text(json.dumps(dict(checks=checks, reads=reads, writes=writes, page_errors=errors, screenshots=screens, synthetic_api=True, real_business_writes=0), indent=2) + "\n")
    print("PASS18 creation lookup cases,16 explicit GET,zero POST and unchanged reminders")

if __name__ == "__main__": main()
