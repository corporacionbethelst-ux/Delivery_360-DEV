"""Explicit portable recovery after closing the original tab; synthetic APIs only."""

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
    cases = ("file-confirmed", "file-missing", "file-contradictory", "file-foreign", "file-corrupt", "file-oversized", "file-occupied", "file-unavailable")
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
                            if case == "file-contradictory":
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
                if case in ("file-confirmed", "file-missing", "file-contradictory"):
                    page.get_by_role("button", name="Eliminar zona Centro", exact=True).click()
                    d = page.get_by_role("dialog")
                    key = d.get_by_label("Clave del comprobante", exact=True).input_value()
                    d.get_by_role("button", name="Sí, eliminar", exact=True).click()
                    expect(d.get_by_role("heading", name="Revisar resultado pendiente", exact=True)).to_be_visible()
                    with page.expect_download() as info:
                        d.get_by_role("button", name="Guardar archivo de recuperación", exact=True).click()
                    download = info.value
                    assert download.suggested_filename == "delivery360-solicitud-pendiente.json"
                    file = a.artifacts_dir / f"recovery-{case}-{width}.json"
                    download.save_as(str(file))
                    record["requestKey"] = key
                    assert json.loads(file.read_text()) == record
                    downloads.append(dict(width=width, case=case, filename=file.name, original_tab_closed=True))
                    assert len(writes)-nw == 1 and len(reads) == nr
                    page.close()
                    page = c.new_page()
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.goto(base + "/manager/fleet/zones", wait_until="domcontentloaded")
                    expect(page.get_by_role("article", name="Zona Centro", exact=True)).to_be_visible()
                    assert page.evaluate("actor=>sessionStorage.getItem('delivery360:pending-zone-deletion:v1:'+actor)", actor) is None
                    expect(page.get_by_role("dialog")).to_have_count(0)
                page.get_by_role("button", name="Recuperar solicitud desde archivo", exact=True).click()
                d = page.get_by_role("dialog")
                raw = json.dumps(record)
                if case in ("file-confirmed", "file-missing", "file-contradictory"):
                    raw = json.dumps(dict(record, actorId=actor.upper()))
                if case == "file-foreign": raw = json.dumps(dict(record, actorId=other))
                if case == "file-corrupt": raw = json.dumps(dict(record, token="private diagnostic"))
                if case == "file-oversized": raw = "x"*1025
                if case == "file-occupied":
                    page.evaluate("row=>sessionStorage.setItem('delivery360:pending-zone-deletion:v1:'+row.actorId,JSON.stringify(row))", dict(record,requestKey=other))
                if case == "file-unavailable":
                    page.evaluate("()=>{const old=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k.startsWith('delivery360:pending-zone-deletion:'))throw Error('private quota');return old.call(this,k,v);};}")
                d.get_by_label("Archivo de recuperación", exact=True).set_input_files(dict(name="recovery.json",mimeType="application/json",buffer=raw.encode()))
                if case in ("file-confirmed", "file-missing", "file-contradictory"):
                    d = page.get_by_role("dialog")
                    expect(d).to_contain_text("Se recuperó una solicitud pendiente")
                    expect(d.get_by_label("Clave del comprobante", exact=True)).to_have_value(record["requestKey"])
                    assert len(writes)-nw == 1 and len(reads) == nr
                    d.get_by_role("button", name="Consultar comprobante", exact=True).evaluate("b=>{b.click();b.click();}")
                    if case == "file-confirmed":
                        expect(d).to_contain_text("El comprobante confirma")
                        assert page.evaluate("actor=>sessionStorage.getItem('delivery360:pending-zone-deletion:v1:'+actor)", actor) is None
                    else:
                        expect(d).to_contain_text("La solicitud podría seguir en curso" if case == "file-missing" else "No se pudo confirmar el comprobante")
                        assert page.evaluate("actor=>JSON.parse(sessionStorage.getItem('delivery360:pending-zone-deletion:v1:'+actor))", actor) == record
                    assert len(writes)-nw == 1 and len(reads)-nr == 1
                else:
                    expect(d.get_by_role("alert")).to_contain_text("hasta 1 KB" if case == "file-oversized" else "no se reemplaza ni reenvía")
                    saved = page.evaluate("actor=>sessionStorage.getItem('delivery360:pending-zone-deletion:v1:'+actor)", actor)
                    if case == "file-occupied": assert json.loads(saved) == dict(record,requestKey=other)
                    else: assert saved is None
                    assert len(writes) == nw and len(reads) == nr
                expect(d).not_to_contain_text("private")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                for b in d.locator("button").all():
                    assert b.evaluate(
                        "e=>{const r=e.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight;}"
                    )
                file = f"zone-file-{case}-{width}.png"
                page.screenshot(path=str(a.artifacts_dir / file), animations="disabled")
                screens.append(file)
                checks.append(
                    f"{width}: {case}; portable identity, explicit actor-owned lookup and zero replay"
                )
                c.close()
        browser.close()
    assert (
        len(checks) == 16
        and len(writes) == 6
        and len(reads) == 6
        and len(downloads) == 6
        and not errors
        and not rejected
    )
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                writes=writes,
                reads=reads,
                screenshots=screens,
                page_errors=errors,
                rejected_writes=rejected,
                synthetic_api=True,
                downloads=downloads,
                real_business_writes=0,
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS:16 file scenarios,6 downloads surviving tab closure,6 keyed POST,6 explicit GET,zero replay")


if __name__ == "__main__":
    main()
