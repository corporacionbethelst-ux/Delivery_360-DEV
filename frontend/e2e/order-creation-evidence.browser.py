"""Download real browser files with intercepted APIs; preserve original receipts and reminders."""
import argparse, json, hashlib
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:3072")
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    a = p.parse_args(); base = a.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    actor = "11111111-1111-4111-8111-111111111111"; key = "abcdefab-cdef-4abc-8abc-abcdefabcdef"
    oid = "123e4567-e89b-42d3-a456-426614174000"; slot = "delivery360-order-creation-review-v1:" + actor
    checks, reads, writes, errors, files, screens = [], [], [], [], [], []
    cases = ("superadmin-lookup", "gerente-lookup", "operador-lookup", "superadmin-confirmed", "gerente-confirmed", "operador-confirmed", "created", "failure", "pending", "legacy", "missing", "contradictory")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"])
        for width in (320, 390):
            for case in cases:
                role = "GERENTE" if case.startswith("gerente") else "OPERADOR" if case.startswith("operador") else "SUPERADMIN"
                confirmed = case.endswith("confirmed")
                raw = json.dumps(dict(version=2, owner=actor, request_key=key)) if confirmed or case == "pending" else json.dumps(dict(version=1, owner=actor, nonce=key)) if case == "legacy" else None
                receipt = dict(version=1, actor_id=actor, request_key=key, order_id=oid, created_at="2026-12-21T00:00:00.123456Z", pricing=dict(version=1, revision=1, currency="USD", subtotal="0.30", delivery_fee="0.20", total="0.50"))
                c = browser.new_context(viewport=dict(width=width, height=844), locale="es-VE", reduced_motion="reduce", service_workers="block", accept_downloads=True)
                c.set_default_timeout(15000); c.set_default_navigation_timeout(90000)
                c.add_cookies([dict(name="auth-token", value="synthetic209", url=base)])
                c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic209');localStorage.setItem('refresh_token','refresh209');")
                if raw is not None: c.add_init_script("sessionStorage.setItem(" + json.dumps(slot) + "," + json.dumps(raw) + ")")
                if case == "failure": c.add_init_script("const real=URL.createObjectURL.bind(URL);let first=true;URL.createObjectURL=b=>{if(first){first=false;throw Error('private209');}return real(b)}")
                c.route_web_socket("**/*", lambda ws: None)
                start_reads, start_writes = len(reads), len(writes)
                def route(r):
                    nonlocal receipt
                    q = r.request; u = urlparse(q.url); path = u.path.rstrip("/")
                    h = {"access-control-allow-origin": base, "access-control-allow-headers": "authorization,content-type", "access-control-allow-methods": "GET,POST,OPTIONS"}
                    if q.method == "OPTIONS": r.fulfill(status=204, headers=h)
                    elif path.endswith(("/auth/me", "/users/me")):
                        r.fulfill(json=dict(id=actor, role=role, is_active=True, email="evidence209@example.test", first_name="Prueba", last_name="Local"), headers=h)
                    elif path.startswith("/api/v1/orders/creation-requests/"):
                        if q.method == "POST":
                            assert case == "created"; body = q.post_data_json
                            assert body["subtotal"] == "0.30" and body["delivery_fee"] == "0.20" and body["total"] == "0.50"
                            receipt = {**receipt, "request_key": path.rsplit("/", 1)[1]}
                            writes.append(dict(case=case, width=width, method="POST", path=path, simulated=True)); r.fulfill(status=201, json=receipt, headers=h)
                        else:
                            assert q.method == "GET" and path.endswith(key); reads.append(dict(case=case, width=width, method="GET", path=path))
                            if case == "missing": r.fulfill(status=404, json=dict(detail="private209"), headers=h)
                            elif case == "contradictory": r.fulfill(json={**receipt, "pricing": {**receipt["pricing"], "total": "0.60"}}, headers=h)
                            else: r.fulfill(json=receipt, headers=h)
                    elif q.method not in ("GET", "OPTIONS"): raise AssertionError("unexpected write")
                    elif path.startswith("/api/v1/") or u.netloc != urlparse(base).netloc: r.fulfill(json=dict(items=[], unread_count=0), headers=h)
                    else: r.continue_()
                c.route("**/*", route); page = c.new_page(); page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(base + "/manager/operations/orders/new", wait_until="domcontentloaded")
                assert len(reads) == start_reads and len(writes) == start_writes
                if confirmed:
                    page.get_by_role("button", name="Consultar comprobante", exact=True).click()
                    root = page.get_by_role("region", name="Creación confirmada de orden", exact=True)
                elif case == "created":
                    for placeholder, value in [("Ej: Juan Pérez", "Cliente 209"), ("Nombre y teléfono", "Contacto 209"), ("Calle, Número, Local", "Origen 209"), ("Calle, Número, Apartamento", "Destino 209"), ("Nombre del producto", "Producto exacto")]: page.get_by_placeholder(placeholder, exact=True).fill(value)
                    for i, value in enumerate(("3", "0.10", "0.20")): page.get_by_role("spinbutton").nth(i).fill(value)
                    page.get_by_role("button", name="Crear Orden", exact=True).click()
                    page.get_by_role("dialog", name="Confirmar nueva orden", exact=True).get_by_role("button", name="Confirmar y crear orden", exact=True).click()
                    root = page.get_by_role("region", name="Creación confirmada de orden", exact=True)
                else:
                    page.get_by_role("button", name="Buscar creación por clave", exact=True).click()
                    root = page.get_by_role("dialog", name="Consultar creación de orden", exact=True)
                    root.get_by_label("Clave de creación a consultar", exact=True).fill(key)
                    root.get_by_role("button", name="Consultar creación", exact=True).click()
                if case in ("missing", "contradictory"):
                    expect(root.get_by_role("alert")).to_be_visible(); expect(root.get_by_role("button", name="Descargar comprobante de creación", exact=True)).to_have_count(0)
                else:
                    b = root.get_by_role("button", name="Descargar comprobante de creación", exact=True); expect(b).to_be_visible(); b.scroll_into_view_if_needed()
                    marker = page.evaluate("k=>sessionStorage.getItem(k)", slot)
                    http_before = (len(reads), len(writes))
                    if case == "failure":
                        b.click(); d = page.get_by_role("dialog", name="No se pudo preparar la copia", exact=True)
                        expect(d).to_be_visible(); expect(d).not_to_contain_text("private209")
                        filename = f"creation-evidence-failure-dialog-{width}.png"; page.screenshot(path=str(a.artifacts_dir / filename), animations="disabled"); screens.append(filename)
                        d.get_by_role("button", name="Entendido", exact=True).click()
                    with page.expect_download() as event: b.click()
                    download = event.value; assert download.suggested_filename == "delivery360-comprobante-creacion-" + receipt["request_key"] + ".json"
                    name = f"creation-{case}-{width}.json"; target = a.artifacts_dir / name; download.save_as(target); contents = target.read_bytes()
                    assert json.loads(contents) == dict(format="delivery360.order-creation-receipt", version=1, receipt=receipt)
                    assert (len(reads), len(writes)) == http_before and page.evaluate("k=>sessionStorage.getItem(k)", slot) == marker
                    assert not any(text in contents.decode() for text in ("access_token", "refresh_token", "Cliente 209", "Contacto 209"))
                    files.append(dict(case=case, width=width, filename=name, suggested_filename=download.suggested_filename, sha256=hashlib.sha256(contents).hexdigest(), receipt=receipt, extra_http=0))
                assert len(writes) - start_writes == (1 if case == "created" else 0)
                assert len(reads) - start_reads == (0 if case == "created" else 1)
                if case != "created": assert page.evaluate("k=>sessionStorage.getItem(k)", slot) == raw
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                file = f"creation-evidence-{case}-{width}.png"; page.screenshot(path=str(a.artifacts_dir / file), animations="disabled"); screens.append(file)
                checks.append(f"{width}: {case}; original receipt evidence without extra HTTP or reminder changes"); c.close()
        browser.close()
    assert len(checks) == 24 and len(files) == 20 and len(reads) == 22 and len(writes) == 2 and not errors
    (a.artifacts_dir / "results.json").write_text(json.dumps(dict(checks=checks, files=files, reads=reads, writes=writes, page_errors=errors, screenshots=screens, synthetic_api=True, real_business_writes=0), indent=2) + "\n")
    print("PASS24 creation evidence cases,20 exact JSON files,zero download HTTP or reminder changes")

if __name__ == "__main__": main()
