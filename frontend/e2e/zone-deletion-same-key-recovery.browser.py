"""Explicit same-key recovery of an uncertain deletion; synthetic APIs only."""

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
    cases = ("retry-confirmed", "retry-uncertain", "retry-denied", "retry-conflict", "journal-changed", "lookup-failed", "lookup-contradictory", "cancel-review", "restored-confirmed")
    observed_journals = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for width in (320, 390):
            for case in cases:
                state = {"key": fixed, "looked": False}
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
                                stage="retry" if state["looked"] else "initial",
                            )
                        )
                        if state["looked"]:
                            saved=page.evaluate("actor=>JSON.parse(sessionStorage.getItem('delivery360:pending-zone-deletion:v1:'+actor))",actor)
                            assert saved==record and saved['requestKey']==key
                            observed_journals.append(dict(width=width,case=case,record=saved))
                            if case in ('retry-confirmed','restored-confirmed'):r.fulfill(json=receipt(),headers=h)
                            elif case=='retry-denied':r.fulfill(status=403,json=dict(detail='private denial'),headers=h)
                            elif case=='retry-conflict':r.fulfill(status=409,json=dict(detail=dict(code='ZONE_METADATA_CONFLICT',message='private conflict')),headers=h)
                            else:r.abort('failed')
                        else:r.abort('failed')
                    elif (
                        path == "/api/v1/zones/deletion-requests/" + state["key"]
                        and q.method == "GET"
                    ):
                        reads.append(
                            dict(width=width, case=case, method="GET", path=path)
                        )
                        state['looked']=True
                        if case=='lookup-failed':r.fulfill(status=500,json=dict(detail='private failure'),headers=h)
                        elif case=='lookup-contradictory':r.fulfill(json=dict(receipt(),request_key=other),headers=h)
                        else:r.fulfill(status=404,json=dict(detail='private missing'),headers=h)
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
                record=dict(version=1,actorId=actor,zoneId=zone,requestKey=fixed,metadataRevision='a'*64)
                if case=='restored-confirmed':
                    page.evaluate("row=>sessionStorage.setItem('delivery360:pending-zone-deletion:v1:'+row.actorId,JSON.stringify(row))",record)
                    page.reload(wait_until='domcontentloaded')
                    expect(page.get_by_role('dialog',name='Revisar resultado pendiente',exact=True)).to_be_visible()
                    assert len(writes)==nw
                else:
                    page.get_by_role('button',name='Eliminar zona Centro',exact=True).click()
                    d=page.get_by_role('dialog',name='Eliminar Zona',exact=True)
                    record['requestKey']=d.get_by_label('Clave del comprobante',exact=True).input_value()
                    d.get_by_role('button',name='Sí, eliminar',exact=True).click()
                    expect(page.get_by_role('dialog',name='Revisar resultado pendiente',exact=True)).to_be_visible()
                    assert len(writes)-nw==1
                d=page.get_by_role('dialog',name='Revisar resultado pendiente',exact=True)
                expect(d.get_by_role('button',name='Revisar reenvío con la misma clave',exact=True)).to_have_count(0)
                before=len(writes);d.get_by_role('button',name='Consultar comprobante',exact=True).click()
                if case in ('lookup-failed','lookup-contradictory'):
                    expect(d).to_contain_text('No se pudo confirmar el comprobante')
                    expect(d.get_by_role('button',name='Revisar reenvío con la misma clave',exact=True)).to_have_count(0)
                    assert len(writes)==before
                else:
                    expect(d).to_contain_text('La solicitud podría seguir en curso')
                    assert len(writes)==before
                    d.get_by_role('button',name='Revisar reenvío con la misma clave',exact=True).click()
                    d=page.get_by_role('dialog',name='Confirmar reenvío de solicitud',exact=True)
                    expect(d).to_contain_text('misma cuenta, clave y revisión originales')
                    expect(d.get_by_label('Clave del comprobante',exact=True)).to_have_value(record['requestKey'])
                    assert len(writes)==before
                    if case=='retry-confirmed':
                        expect(d).to_contain_text('puede eliminar la zona y liberar a sus repartidores ahora')
                        for b in d.locator('button').all():assert b.evaluate('e=>{const r=e.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight;}')
                        file=f'zone-same-key-review-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file)
                    if case=='cancel-review':
                        d.get_by_role('button',name='Cancelar reenvío',exact=True).click()
                        expect(page.get_by_role('dialog')).to_have_count(0)
                        page.reload(wait_until='domcontentloaded')
                        d=page.get_by_role('dialog',name='Revisar resultado pendiente',exact=True)
                        expect(d).to_contain_text('Se recuperó una solicitud pendiente')
                        expect(d.get_by_role('button',name='Revisar reenvío con la misma clave',exact=True)).to_have_count(0)
                        assert len(writes)==before
                    else:
                        if case=='journal-changed':
                            page.evaluate("row=>sessionStorage.setItem('delivery360:pending-zone-deletion:v1:'+row.actorId,JSON.stringify(row))",dict(record,requestKey=other))
                        d.get_by_role('button',name='Sí, reenviar con la misma clave',exact=True).evaluate('b=>{b.click();b.click()}')
                        if case in ('retry-confirmed','restored-confirmed'):
                            d=page.get_by_role('dialog',name='Resultado confirmado',exact=True);expect(d).to_contain_text('El comprobante confirma la eliminación de esta zona')
                            assert len(writes)-before==1
                        elif case=='retry-denied':
                            d=page.get_by_role('dialog',name='Revisar acceso',exact=True);expect(d).to_contain_text('El acceso no permite continuar')
                            expect(d.get_by_label('Clave del comprobante',exact=True)).to_have_count(0)
                            assert len(writes)-before==1
                        else:
                            d=page.get_by_role('dialog',name='Revisar resultado pendiente',exact=True)
                            expect(d).to_contain_text('El registro pendiente no permite' if case=='journal-changed' else 'No se pudo confirmar el reenvío')
                            expect(d.get_by_role('button',name='Revisar reenvío con la misma clave',exact=True)).to_have_count(0)
                            assert len(writes)-before==(0 if case=='journal-changed' else 1)
                saved=page.evaluate("actor=>sessionStorage.getItem('delivery360:pending-zone-deletion:v1:'+actor)",actor)
                if case in ('retry-confirmed','restored-confirmed'):assert saved is None
                else:assert json.loads(saved)==(dict(record,requestKey=other) if case=='journal-changed' else record)
                assert len(reads)-nr==1
                own=writes[nw:];assert all(w['key']==record['requestKey'] for w in own)
                assert len(own)==(1 if case=='restored-confirmed' else 2 if case in ('retry-confirmed','retry-uncertain','retry-denied','retry-conflict') else 1)
                expect(d).not_to_contain_text('private')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                for b in d.locator('button').all():assert b.evaluate('e=>{const r=e.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight;}')
                file=f'zone-same-key-{case}-{width}.png';page.screenshot(path=str(a.artifacts_dir/file),animations='disabled');screens.append(file)
                checks.append(f'{width}: {case}; explicit lookup and confirmation, same actor/key/zone/revision, journal guarded and no automatic replay')
                c.close()
        browser.close()
    assert len(checks)==18 and len(screens)==20 and len(writes)==26 and len(reads)==18 and len(observed_journals)==10 and not errors and not rejected
    (a.artifacts_dir/'results.json').write_text(json.dumps(dict(checks=checks,writes=writes,reads=reads,screenshots=screens,page_errors=errors,rejected_writes=rejected,synthetic_api=True,real_business_writes=0,journals_before_retry=observed_journals),indent=2)+'\n')
    print('PASS:18 same-key scenarios;26 simulated POST including10 explicit retries;18 explicit GET;zero new keys or automatic replay')

if __name__=='__main__':main()
