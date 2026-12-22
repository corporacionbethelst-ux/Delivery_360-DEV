"""Actual local files and explicit lookup with intercepted APIs; no business writes."""
import argparse, hashlib, json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:3072"); p.add_argument("--chromium", default="/usr/bin/chromium"); p.add_argument("--artifacts-dir", type=Path, required=True)
    a = p.parse_args(); base = a.base_url.rstrip("/"); assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    actor = "11111111-1111-4111-8111-111111111111"; key = "abcdefab-cdef-4abc-8abc-abcdefabcdef"; other = "123e4567-e89b-42d3-a456-426614174000"
    slot = "delivery360-order-creation-review-v1:" + actor; raw = json.dumps(dict(version=2, owner=actor, request_key=key))
    reference = dict(format="delivery360.order-creation-lookup", version=1, actor_id=actor, request_key=key)
    cases = ("superadmin", "gerente", "operador", "pending", "legacy", "foreign", "receipt", "invalid", "oversize", "cancel", "replaced", "download-failure", "read-failure")
    checks, reads, writes, errors, downloads, screens = [], [], [], [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"])
        for width in (320, 390):
            for case in cases:
                role = {"gerente":"GERENTE", "operador":"OPERADOR"}.get(case, "SUPERADMIN")
                c = browser.new_context(viewport=dict(width=width, height=844), locale="es-VE", reduced_motion="reduce", service_workers="block", accept_downloads=True)
                c.set_default_timeout(15000); c.set_default_navigation_timeout(90000)
                c.add_cookies([dict(name="auth-token", value="synthetic210", url=base)])
                c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic210');localStorage.setItem('refresh_token','refresh210');")
                if case == "download-failure": c.add_init_script("const create=URL.createObjectURL.bind(URL);let first=true;URL.createObjectURL=b=>{if(first){first=false;throw Error('private210');}return create(b)}")
                if case == "read-failure": c.add_init_script("File.prototype.text=()=>Promise.reject(Error('private210'))")
                c.route_web_socket("**/*", lambda ws: None)
                def route(r):
                    q = r.request; u = urlparse(q.url); path = u.path.rstrip("/"); h = {"access-control-allow-origin":base,"access-control-allow-headers":"authorization,content-type","access-control-allow-methods":"GET,OPTIONS"}
                    if q.method == "OPTIONS": r.fulfill(status=204, headers=h)
                    elif q.method != "GET": writes.append(dict(method=q.method,path=path)); r.abort()
                    elif path.endswith(("/auth/me","/users/me")): r.fulfill(json=dict(id=actor,role=role,is_active=True,email="files210@example.test",first_name="Prueba",last_name="Local"),headers=h)
                    elif path == "/api/v1/orders/creation-requests/"+key:
                        reads.append(dict(case=case,width=width,method="GET",path=path));r.fulfill(json=dict(version=1,actor_id=actor,request_key=key,order_id=other,created_at="2026-12-21T00:00:00Z",pricing=dict(version=1,revision=1,currency="USD",subtotal="0.30",delivery_fee="0.20",total="0.50")),headers=h)
                    elif path.startswith("/api/v1/") or u.netloc != urlparse(base).netloc: r.fulfill(json=dict(items=[],unread_count=0),headers=h)
                    else: r.continue_()
                c.route("**/*",route);page=c.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(base+"/manager/operations/orders/new",wait_until="domcontentloaded")
                before_reads=len(reads)
                exporting=case in ("superadmin","gerente","operador","replaced","download-failure")
                initial = raw if exporting else json.dumps(dict(version=2,owner=actor,request_key=other)) if case=="pending" else json.dumps(dict(version=1,owner=actor,nonce=other)) if case=="legacy" else None
                if initial is not None:
                    page.evaluate("v=>sessionStorage.setItem(v[0],v[1])",[slot,initial]);page.reload(wait_until="domcontentloaded")
                if exporting:
                    b=page.get_by_role("button",name="Guardar clave para consultar",exact=True);expect(b).to_be_visible()
                    if case=="replaced":
                        changed=raw.replace(key,other);page.evaluate("v=>sessionStorage.setItem(v[0],v[1])",[slot,changed]);b.click()
                        d=page.get_by_role("dialog",name="No se pudo guardar la clave",exact=True);expect(d).not_to_contain_text("private210")
                        assert page.evaluate("k=>sessionStorage.getItem(k)",slot)==changed
                        file=f"lookup-file-{case}-{width}.png";page.screenshot(path=str(a.artifacts_dir/file),animations="disabled");screens.append(file)
                        assert len(reads)==before_reads;checks.append(f"{width}: {case}; changed reminder never exported or overwritten");c.close();continue
                    if case=="download-failure":
                        b.click();d=page.get_by_role("dialog",name="No se pudo guardar la clave",exact=True);expect(d).not_to_contain_text("private210")
                        file=f"lookup-file-download-error-{width}.png";page.screenshot(path=str(a.artifacts_dir/file),animations="disabled");screens.append(file);d.get_by_role("button",name="Entendido",exact=True).click()
                    with page.expect_download() as event:b.click()
                    item=event.value;assert item.suggested_filename==f"delivery360-clave-creacion-{key}.json";target=a.artifacts_dir/f"lookup-key-{case}-{width}.json";item.save_as(target);data=target.read_bytes();assert json.loads(data)==reference
                    downloads.append(dict(case=case,width=width,file=target.name,filename=item.suggested_filename,sha256=hashlib.sha256(data).hexdigest()))
                    assert page.evaluate("k=>sessionStorage.getItem(k)",slot)==raw and len(reads)==before_reads
                    page.evaluate("k=>sessionStorage.removeItem(k)",slot);page.reload(wait_until="domcontentloaded");initial=None
                if case=="legacy":expect(page.get_by_role("button",name="Guardar clave para consultar",exact=True)).to_have_count(0)
                page.get_by_role("button",name="Buscar creación por clave",exact=True).click();outer=page.get_by_role("dialog",name="Consultar creación de orden",exact=True)
                outer.get_by_role("button",name="Cargar archivo de clave",exact=True).click();d=page.get_by_role("dialog",name="Usar archivo de clave",exact=True)
                contents=json.dumps(reference)
                if case=="foreign":contents=json.dumps({**reference,"actor_id":other})
                if case=="receipt":contents=json.dumps({**reference,"format":"delivery360.order-creation-receipt"})
                if case=="invalid":contents="private210 invalid JSON"
                if case=="oversize":contents="x"*4097
                d.get_by_label("Archivo de clave de creación",exact=True).set_input_files(dict(name="clave.json",mimeType="application/json",buffer=contents.encode()))
                if case in ("foreign","receipt","invalid","oversize","read-failure"):
                    expect(d.get_by_role("alert")).to_be_visible();expect(d).not_to_contain_text("private210");expect(d.get_by_role("button",name="Usar clave para consultar",exact=True)).to_be_disabled()
                else:
                    expect(d.get_by_role("status",name="Clave de archivo leída")).to_contain_text(key);assert len(reads)==before_reads
                    if case=="superadmin":
                        file=f"lookup-file-preview-{width}.png";page.screenshot(path=str(a.artifacts_dir/file),animations="disabled");screens.append(file)
                    if case=="cancel":
                        d.get_by_role("button",name="Cerrar archivo",exact=True).click();expect(outer.get_by_label("Clave de creación a consultar",exact=True)).to_have_value("")
                    else:
                        d.get_by_role("button",name="Usar clave para consultar",exact=True).click();expect(outer.get_by_label("Clave de creación a consultar",exact=True)).to_have_value(key)
                        assert len(reads)==before_reads and page.evaluate("k=>sessionStorage.getItem(k)",slot)==initial
                        outer.get_by_role("button",name="Consultar creación",exact=True).click();result=outer.get_by_role("status",name="Creación original verificada");expect(result).to_contain_text("USD 0,50");expect(result).to_contain_text("No confirma un cobro");result.get_by_text("USD 0,50",exact=True).scroll_into_view_if_needed()
                assert page.evaluate("k=>sessionStorage.getItem(k)",slot)==initial and page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                assert len(reads)-before_reads==(1 if case in ("superadmin","gerente","operador","pending","legacy","download-failure") else 0)
                file=f"lookup-file-{case}-{width}.png";page.screenshot(path=str(a.artifacts_dir/file),animations="disabled");screens.append(file)
                checks.append(f"{width}: {case}; file never creates, queries or replaces a reminder implicitly");c.close()
        browser.close()
    assert len(checks)==26 and len(downloads)==8 and len(reads)==12 and not writes and not errors
    (a.artifacts_dir/"results.json").write_text(json.dumps(dict(checks=checks,downloads=downloads,reads=reads,writes=writes,page_errors=errors,screenshots=screens,synthetic_api=True,real_business_writes=0),indent=2)+"\n")
    print("PASS26 lookup file cases,8minimalfiles,12explicitGET,zeroPOST and unchanged reminders")

if __name__=="__main__":main()
