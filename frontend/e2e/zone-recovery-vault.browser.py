"""Explicit browser vault recovery with native IndexedDB; synthetic APIs only."""

import argparse, json
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID
from playwright.sync_api import sync_playwright, expect


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:3072")
    p.add_argument("--chromium", required=True)
    p.add_argument("--artifacts-dir", type=Path, required=True)
    a = p.parse_args()
    base = a.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    actor = "abcdef01-abcd-4abc-8abc-abcdef012345"
    zone = "123e4567-e89b-42d3-a456-426614174000"
    other = "123e4567-e89b-42d3-a456-426614174002"
    fixed = "11111111-1111-4111-8111-111111111120"
    seed = dict(
        id=zone,
        name="Centro",
        code="CTR",
        metadata_revision="a" * 64,
        description=None,
        estimated_time_min=30,
        is_active=True,
        is_priority=False,
        color_hex="#a855f7",
        center_lat=None,
        center_lng=None,
        riders_count=0,
        active_orders_count=0,
        delivery_fee_base=0,
        cost_per_km=0,
        bonus_multiplier=1,
        created_at="2026-01-01T00:00:00Z",
    )
    checks = []
    writes = []
    reads = []
    screens = []
    errors = []
    rejected = []
    cases = ("recover-confirmed", "recover-missing", "recover-contradictory", "retire-confirmed", "retire-missing", "retire-contradictory", "vault-occupied", "vault-unavailable", "vault-corrupt", "vault-foreign", "vault-concurrent", "vault-remove-changed")
    downloads = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for width in (320, 390):
            for case in cases:
                state = {"key": fixed}
                nw = len(writes)
                nr = len(reads)
                c = browser.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                )
                c.set_default_timeout(15000)
                c.set_default_navigation_timeout(90000)
                c.add_cookies([dict(name="auth-token", value="synthetic202", url=base)])
                c.add_init_script(
                    "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic202');localStorage.setItem('refresh_token','refresh202');"
                )
                c.route_web_socket("**/*", lambda ws: None)

                def receipt():
                    return dict(
                        version=1,
                        actor_id=actor,
                        request_key=state["key"],
                        zone_id=zone,
                        metadata_revision="a" * 64,
                        created_at="2026-12-21T00:00:00Z",
                        result=dict(
                            id=zone,
                            message="Zona eliminada exitosamente",
                            metadata_revision="a" * 64,
                        ),
                    )

                def route(r):
                    q = r.request
                    u = urlparse(q.url)
                    path = u.path.rstrip("/")
                    h = {
                        "access-control-allow-origin": base,
                        "access-control-allow-headers": "authorization,content-type,if-match",
                        "access-control-allow-methods": "GET,POST,OPTIONS",
                    }
                    if q.method == "OPTIONS":
                        r.fulfill(status=204, headers=h)
                    elif path.endswith(("/users/me", "/auth/me")) and q.method == "GET":
                        r.fulfill(
                            json=dict(
                                id=actor,
                                role="GERENTE",
                                is_active=True,
                                email="receipt202@example.test",
                                first_name="Prueba",
                                last_name="Local",
                            ),
                            headers=h,
                        )
                    elif path == "/api/v1/zones" and q.method == "GET":
                        r.fulfill(json=[seed], headers=h)
                    elif path == "/api/v1/zones/tariffs/exact" and q.method == "GET":
                        r.fulfill(
                            json=[
                                dict(
                                    version=1,
                                    scope="zone_usd_tariff",
                                    zone_id=zone,
                                    revision=0,
                                    currency=None,
                                    base_usd=None,
                                    per_km_usd=None,
                                    updated_at=None,
                                    updated_by=None,
                                    application="zone_configuration_only",
                                )
                            ],
                            headers=h,
                        )
                    elif (
                        path.startswith("/api/v1/zones/" + zone + "/deletion-requests/")
                        and q.method == "POST"
                    ):
                        key = path.rsplit("/", 1)[1]
                        assert (
                            str(UUID(key)) == key
                            and UUID(key).version == 4
                            and q.headers.get("if-match") == '"' + "a" * 64 + '"'
                            and q.post_data is None
                        )
                        state["key"] = key
                        writes.append(
                            dict(
                                width=width,
                                case=case,
                                method="POST",
                                path=path,
                                key=key,
                            )
                        )
                        if case == "delete-confirmed":
                            r.fulfill(json=receipt(), headers=h)
                        else:
                            r.abort("failed")
                    elif (
                        path == "/api/v1/zones/deletion-requests/" + state["key"]
                        and q.method == "GET"
                    ):
                        reads.append(
                            dict(width=width, case=case, method="GET", path=path)
                        )
                        value = receipt()
                        if case.endswith("missing"):
                            r.fulfill(
                                status=404,
                                json=dict(detail="private missing"),
                                headers=h,
                            )
                        elif case == "lookup-denied":
                            r.fulfill(
                                status=403,
                                json=dict(detail="private denied"),
                                headers=h,
                            )
                        else:
                            if case.endswith("contradictory"):
                                value["actor_id"] = other
                            if case == "recover-other-key":
                                value["request_key"] = other
                            r.fulfill(json=value, headers=h)
                    elif (
                        path.startswith("/api/v1/") or u.netloc != urlparse(base).netloc
                    ):
                        if q.method not in ("GET", "OPTIONS"):
                            rejected.append(dict(method=q.method, path=path))
                            r.abort()
                        else:
                            r.fulfill(json=dict(items=[], unread_count=0), headers=h)
                    else:
                        r.continue_()

                c.route("**/*", route)
                page = c.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(base + "/manager/fleet/zones", wait_until="domcontentloaded")
                expect(
                    page.get_by_role("article", name="Zona Centro", exact=True)
                ).to_be_visible()
                record = dict(version=1, actorId=actor, zoneId=zone, requestKey=fixed, metadataRevision="a"*64)
                def put(row):
                    page.evaluate("""({actor,raw})=>new Promise((resolve,reject)=>{
                      const r=indexedDB.open('delivery360-zone-recovery-v1',1);
                      r.onupgradeneeded=()=>r.result.createObjectStore('pending');
                      r.onerror=()=>reject(Error('fixture open'));r.onsuccess=()=>{
                        const db=r.result,t=db.transaction('pending','readwrite');
                        t.objectStore('pending').put(raw,actor.toLowerCase());
                        t.oncomplete=()=>{db.close();resolve(true)};t.onabort=()=>reject(Error('fixture abort'));
                      };})""",dict(actor=actor,raw=json.dumps(row)))
                def stored(p=None):
                    p = p or page
                    return p.evaluate("""actor=>new Promise((resolve,reject)=>{
                      const r=indexedDB.open('delivery360-zone-recovery-v1',1);
                      r.onupgradeneeded=()=>r.result.createObjectStore('pending');
                      r.onerror=()=>reject(Error('fixture open'));r.onsuccess=()=>{
                        const db=r.result,t=db.transaction('pending','readonly'),q=t.objectStore('pending').get(actor.toLowerCase());
                        t.oncomplete=()=>{db.close();resolve(q.result===undefined?null:JSON.parse(q.result))};
                      };})""",actor)
                def vault(p=None): return (p or page).get_by_role('dialog',name='Copia local de solicitud pendiente',exact=True)
                def read_copy():
                    page.get_by_role('button',name='Recuperar copia de este navegador',exact=True).click()
                    d=vault();d.get_by_role('button',name='Leer copia local',exact=True).click();return d
                def pending(p,row):
                    p.evaluate("row=>sessionStorage.setItem('delivery360:pending-zone-deletion:v1:'+row.actorId,JSON.stringify(row))",row)
                    p.reload(wait_until='domcontentloaded')
                    expect(p.get_by_role('dialog',name='Revisar resultado pendiente',exact=True)).to_be_visible()
                if case.startswith('recover-') or case in ('vault-occupied','vault-unavailable'):
                    page.get_by_role('button',name='Eliminar zona Centro',exact=True).click()
                    d=page.get_by_role('dialog',name='Eliminar Zona',exact=True)
                    record['requestKey']=d.get_by_label('Clave del comprobante',exact=True).input_value()
                    d.get_by_role('button',name='Sí, eliminar',exact=True).click()
                    expect(page.get_by_role('heading',name='Revisar resultado pendiente',exact=True)).to_be_visible()
                    if case=='vault-occupied':put(dict(record,requestKey=other))
                    if case=='vault-unavailable':
                        page.evaluate("()=>{window.vaultOriginal=indexedDB;Object.defineProperty(window,'indexedDB',{configurable:true,get(){throw Error('private quota')}})}")
                    page.get_by_role('button',name='Conservar copia en este navegador',exact=True).click()
                    d=vault();d.get_by_role('button',name='Conservar copia local',exact=True).evaluate('b=>{b.click();b.click()}')
                    if case.startswith('recover-'):
                        expect(d).to_contain_text('Copia conservada en este navegador')
                        assert stored()==record and len(writes)-nw==1 and len(reads)==nr
                        page.close();page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
                        page.goto(base+'/manager/fleet/zones',wait_until='domcontentloaded')
                        expect(page.get_by_role('article',name='Zona Centro',exact=True)).to_be_visible()
                        expect(page.get_by_role('dialog')).to_have_count(0)
                        assert page.evaluate('()=>sessionStorage.length')==0
                        d=read_copy();expect(d).to_contain_text('Copia leída')
                        assert len(reads)==nr and stored(page)==record
                        d.get_by_role('button',name='Recuperar en esta pestaña',exact=True).click()
                        d=page.get_by_role('dialog',name='Revisar resultado pendiente',exact=True)
                        expect(d.get_by_label('Clave del comprobante',exact=True)).to_have_value(record['requestKey'])
                        assert len(writes)-nw==1 and len(reads)==nr
                        d.get_by_role('button',name='Consultar comprobante',exact=True).evaluate('b=>{b.click();b.click()}')
                        if case=='recover-confirmed':
                            d=page.get_by_role('dialog',name='Resultado confirmado',exact=True);expect(d).to_be_visible()
                        else:expect(d).to_contain_text('La solicitud podría seguir en curso' if case.endswith('missing') else 'No se pudo confirmar el comprobante')
                        assert len(writes)-nw==1 and len(reads)-nr==1 and stored(page)==record
                    else:
                        expect(d.get_by_role('alert')).to_contain_text('no se reemplaza')
                        assert page.evaluate("actor=>JSON.parse(sessionStorage.getItem('delivery360:pending-zone-deletion:v1:'+actor))",actor)==record
                        if case=='vault-unavailable':
                            page.evaluate("()=>Object.defineProperty(window,'indexedDB',{configurable:true,value:window.vaultOriginal})")
                            assert stored() is None
                        else:assert stored()==dict(record,requestKey=other)
                        assert len(writes)-nw==1 and len(reads)==nr
                elif case=='vault-concurrent':
                    pending(page,record)
                    second=c.new_page();second.on('pageerror',lambda e:errors.append(str(e)))
                    second.goto(base+'/manager/fleet/zones',wait_until='domcontentloaded')
                    expect(second.get_by_role('article',name='Zona Centro',exact=True)).to_be_visible()
                    other_record=dict(record,requestKey=other);pending(second,other_record)
                    for p in (page,second):p.get_by_role('button',name='Conservar copia en este navegador',exact=True).click()
                    when=page.evaluate('Date.now()+1000')
                    for p in (page,second):vault(p).get_by_role('button',name='Conservar copia local',exact=True).evaluate('(b,when)=>setTimeout(()=>b.click(),Math.max(0,when-Date.now()))',when)
                    for p in (page,second):expect(vault(p)).to_contain_text(__import__('re').compile('Copia conservada en este navegador|No se pudo completar'))
                    winner=stored();assert winner in (record,other_record)
                    assert sum(vault(p).get_by_text('Copia conservada en este navegador',exact=False).count() for p in (page,second))==1
                    assert sum(vault(p).get_by_role('alert').count() for p in (page,second))==1
                    assert len(writes)==nw and len(reads)==nr
                    second.close();d=vault()
                else:
                    value=dict(record,token='private extra') if case=='vault-corrupt' else dict(record,actorId=other) if case=='vault-foreign' else record
                    put(value)
                    if case=='retire-confirmed':
                        pending(page,dict(record,requestKey=other))
                        page.get_by_role('dialog',name='Revisar resultado pendiente',exact=True).get_by_role('button',name='Entendido',exact=True).click()
                    d=read_copy()
                    if case in ('vault-corrupt','vault-foreign'):
                        expect(d.get_by_role('alert')).to_contain_text('no se reemplaza');assert stored()==value
                        assert len(writes)==nw and len(reads)==nr
                    else:
                        expect(d).to_contain_text('Copia leída')
                        expect(d.get_by_role('button',name='Retirar copia local verificada',exact=True)).to_have_count(0)
                        assert len(reads)==nr
                        d.get_by_role('button',name='Verificar comprobante de la copia',exact=True).evaluate('b=>{b.click();b.click()}')
                        if case.endswith('missing') or case.endswith('contradictory'):
                            expect(d.get_by_role('alert')).to_be_visible()
                            expect(d.get_by_role('button',name='Retirar copia local verificada',exact=True)).to_have_count(0)
                            assert stored()==record
                        else:
                            expect(d).to_contain_text('El comprobante confirma esta eliminación')
                            preserved=dict(record,requestKey=other)
                            page.evaluate("row=>sessionStorage.setItem('delivery360:pending-zone-deletion:v1:'+row.actorId,JSON.stringify(row))",preserved)
                            if case=='vault-remove-changed':put(preserved)
                            d.get_by_role('button',name='Retirar copia local verificada',exact=True).click()
                            if case=='vault-remove-changed':
                                expect(d.get_by_role('alert')).to_be_visible();assert stored()==preserved
                            else:expect(d).to_contain_text('Copia local retirada');assert stored() is None
                            assert page.evaluate("actor=>JSON.parse(sessionStorage.getItem('delivery360:pending-zone-deletion:v1:'+actor))",actor)==preserved
                        assert len(reads)-nr==1 and len(writes)==nw
                expect(d).not_to_contain_text('private')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                for b in d.locator('button').all():
                    assert b.evaluate('e=>{const r=e.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight;}')
                    assert b.evaluate('e=>{const r=e.getBoundingClientRect();return [...e.querySelectorAll("span,svg")].every(n=>[...n.getClientRects()].every(x=>x.left>=r.left&&x.right<=r.right&&x.top>=r.top&&x.bottom<=r.bottom));}')
                file=f'zone-vault-{case}-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file)
                checks.append(f'{width}: {case}; native IndexedDB, explicit account recovery, verified exact removal and zero replay')
                c.close()
        browser.close()
    assert len(checks)==24 and len(writes)==10 and len(reads)==14 and not errors and not rejected
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,writes=writes,reads=reads,screenshots=screens,page_errors=errors,rejected_writes=rejected,synthetic_api=True,real_business_writes=0,native_indexeddb=True),indent=2)+'\n')
    print('PASS:24 native IndexedDB scenarios;10 simulated POST;14 explicit GET;tab closure, two-tab reservations and exact verified removal')

if __name__=='__main__':main()
