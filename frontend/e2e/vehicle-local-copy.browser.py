"""Real IndexedDB: private vehicle keys across browser restarts, explicit lookup and racing tabs."""

import argparse, json, tempfile
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

# New persistent-context assertions share the same bounded20s budget as actions.
expect.set_options(timeout=20000)

ROUTE = "/manager/fleet/vehicles/registration"
DB = "delivery360-vehicle-lookup-v1"


def dialog(page):
    return page.get_by_role(
        "dialog", name="Copia local de clave del vehículo", exact=True
    )


def click(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def seed(page, actor, key):
    page.evaluate(
        "v=>sessionStorage.setItem('delivery360.vehicle-creation.v1:'+v.actor_id,JSON.stringify(v))",
        dict(
            schema="delivery360.vehicle-creation-key",
            version=1,
            actor_id=actor,
            request_key=key,
        ),
    )


def bounded(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    for b in dialog(page).locator("button").all():
        b.scroll_into_view_if_needed()
        assert b.evaluate(
            "e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight}"
        )


def copied(page, actor):
    return page.evaluate(
        """async ({actor,name})=>{if(!(await indexedDB.databases()).some(x=>x.name===name))return null;return new Promise((ok,no)=>{const q=indexedDB.open(name,1);q.onerror=()=>no(Error('storage'));q.onsuccess=()=>{const d=q.result;const t=d.transaction('keys','readonly');const r=t.objectStore('keys').get(actor);r.onsuccess=()=>{const v=r.result;t.oncomplete=()=>{d.close();ok(v===undefined?null:JSON.parse(v));}}}})}""",
        dict(actor=actor, name=DB),
    )


def exercise(start, restart, base, out, actor, role, width, key, receipt, reads):
    checks = []
    screens = []
    prefix = f"{role}-{width}"
    c = start()
    page = c.new_page()
    page.goto(base + ROUTE, wait_until="domcontentloaded")
    try:
        expect(
            page.get_by_role(
                "heading", name="Registrar vehículo con comprobante", exact=True
            )
        ).to_be_visible()
    except Exception:
        page.screenshot(
            path=str(out / f"entry-error-{prefix}.png"), animations="disabled"
        )
        print(f"Entry did not become ready: {role}-{width}; {page.url}", flush=True)
        raise
    seed(page, actor, key)
    page.reload(wait_until="domcontentloaded")
    assert not reads
    click(page, "Conservar clave del vehículo en este navegador")
    assert copied(page, actor) is None
    click(page, "Conservar clave local del vehículo")
    expect(
        dialog(page).get_by_text(
            "Clave conservada en este navegador para esta cuenta. No confirma que el vehículo exista.",
            exact=True,
        )
    ).to_be_visible()
    stored = copied(page, actor)
    assert stored == dict(
        schema="delivery360.vehicle-creation-key",
        version=1,
        actor_id=actor,
        request_key=key,
    )
    bounded(page)
    name = f"saved-{prefix}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    checks.append(prefix + ":explicit transaction stores minimal identity only")
    click(page, "Conservar clave local del vehículo")
    expect(dialog(page).get_by_role("alert")).to_be_visible()
    assert copied(page, actor) == stored
    name = f"occupied-{prefix}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    click(page, "Cerrar copia del vehículo")
    checks.append(prefix + ":occupied slot is preserved with private central error")
    page.close()
    c = restart()
    page = c.new_page()
    page.goto(base + ROUTE, wait_until="domcontentloaded")
    expect(
        page.get_by_role(
            "heading", name="Registrar vehículo con comprobante", exact=True
        )
    ).to_be_visible()
    assert page.evaluate("sessionStorage.length") == 0
    assert not reads
    click(page, "Recuperar clave del vehículo de este navegador")
    assert (
        dialog(page).get_by_role("status", name="Clave local de vehículo leída").count()
        == 0
    )
    click(page, "Leer clave local del vehículo")
    expect(
        dialog(page).get_by_role("status", name="Clave local de vehículo leída")
    ).to_have_text(key)
    bounded(page)
    name = f"loaded-{prefix}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    assert not reads
    checks.append(
        prefix
        + ":real browser restart preserves copy without session reminder or implicit lookup"
    )
    click(page, "Aplicar clave local del vehículo")
    expect(page.get_by_test_id("vehicle-creation-key")).to_have_text(key)
    expect(page.get_by_label("Placa", exact=True)).to_have_value("")
    assert not reads
    checks.append(prefix + ":explicit application only prepares the original key")
    click(page, "Consultar comprobante del vehículo")
    expect(page.get_by_test_id("vehicle-creation-receipt")).to_contain_text(
        receipt["original"]["plate"]
    )
    assert len(reads) == 1
    checks.append(prefix + ":separate GET recovers original receipt without POST")
    click(page, "Revisar copia local del vehículo")
    assert copied(page, actor) == stored
    click(page, "Leer clave local del vehículo")
    click(page, "Retirar copia local verificada del vehículo")
    expect(
        dialog(page).get_by_text(
            "Copia local retirada. El comprobante del servidor y el recordatorio de la pestaña se conservan.",
            exact=True,
        )
    ).to_be_visible()
    assert copied(page, actor) is None
    assert len(reads) == 1
    click(page, "Cerrar copia del vehículo")
    expect(page.get_by_test_id("vehicle-creation-key")).to_have_text(key)
    expect(page.get_by_test_id("vehicle-creation-receipt")).to_contain_text(
        receipt["original"]["plate"]
    )
    checks.append(
        prefix + ":verified retirement keeps tab reminder and server original"
    )
    page.evaluate(
        "localStorage.removeItem('refresh_token');localStorage.removeItem('access_token');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:null}));"
    )
    expect(page.get_by_test_id("vehicle-creation-receipt")).to_have_count(0)
    expect(page.get_by_test_id("vehicle-creation-key")).to_have_count(0)
    checks.append(prefix + ":credential withdrawal hides original and local controls")
    page.close()
    return dict(checks=checks, screenshots=screens)


def race(context, base, actor, key):
    first = context.new_page()
    first.goto(base + ROUTE, wait_until="domcontentloaded")
    seed(first, actor, key)
    first.reload(wait_until="domcontentloaded")
    click(first, "Conservar clave del vehículo en este navegador")
    with first.expect_popup() as event:
        first.evaluate(
            "url=>{window.vehicleCompetitor=window.open(url,'vehicle-copy-competitor');}",
            base + ROUTE,
        )
    second = event.value
    second.wait_for_load_state("domcontentloaded")
    other = str(uuid4())
    seed(second, actor, other)
    second.reload(wait_until="domcontentloaded")
    click(second, "Conservar clave del vehículo en este navegador")
    # Both application handlers run synchronously before either IndexedDB open can finish.
    first.evaluate(
        """()=>{const button=d=>[...d.querySelectorAll('[role="dialog"] button')].find(b=>b.textContent.trim()==='Conservar clave local del vehículo');button(document).click();button(window.vehicleCompetitor.document).click();}"""
    )
    for page in [first, second]:
        expect(
            dialog(page).get_by_role(
                "button", name="Conservar clave local del vehículo", exact=True
            )
        ).to_be_enabled()
    stored = copied(first, actor)
    assert stored["request_key"] in [key, other]
    assert (
        sum(dialog(page).get_by_role("alert").count() for page in [first, second]) == 1
    )
    for page in [first, second]:
        page.close()
    return [
        "two independent UI writers start before either storage open completes",
        "one racing copy wins and the occupied loser cannot overwrite it",
    ]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:3072")
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    a = p.parse_args()
    base = a.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    private = Path.cwd() / ".local-test"
    private.mkdir(exist_ok=True)
    checks = []
    screens = []
    errors = []
    writes = []
    with sync_playwright() as pw:
        for role in ["SUPERADMIN", "GERENTE"]:
            for width in [320, 390, 1280]:
                actor = str(uuid4())
                key = str(uuid4())
                reads = []
                r = dict(
                    version=1,
                    actor_id=actor,
                    request_key=key,
                    vehicle_id=str(uuid4()),
                    created_at="2026-12-24T00:00:00Z",
                    current_state_verified=False,
                    original=dict(
                        plate="V251",
                        type="MOTO",
                        model="Model",
                        color="Blue",
                        year=2026,
                        insurance_expiry=None,
                        notes=None,
                    ),
                )
                live = [None]
                with tempfile.TemporaryDirectory(
                    prefix="vehicle-key-", dir=private
                ) as profile:

                    def attach(c):
                        c.add_cookies(
                            [dict(name="auth-token", value="synthetic260", url=base)]
                        )
                        c.set_default_timeout(20000)
                        c.add_init_script(
                            (
                                "if(location.origin === "
                                + json.dumps(base)
                                + "){"
                                + (
                                    "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic260');localStorage.setItem('refresh_token','refresh260');"
                                )
                                + "}"
                            )
                        )
                        c.route_web_socket("**/*", lambda _: None)
                        c.on(
                            "page",
                            lambda page: page.on(
                                "pageerror", lambda e: errors.append(str(e))
                            ),
                        )

                        def route(route):
                            q = route.request
                            u = urlparse(q.url)
                            path = u.path.rstrip("/")
                            h = {
                                "access-control-allow-origin": base,
                                "access-control-allow-headers": "authorization,content-type",
                                "access-control-allow-methods": "GET,OPTIONS",
                            }
                            if q.method == "OPTIONS":
                                route.fulfill(status=204, headers=h)
                            elif q.method != "GET":
                                writes.append(dict(method=q.method, path=path))
                                route.abort()
                            elif path.startswith("/api/v1/vehicles/creation/"):
                                assert path.endswith(key)
                                reads.append(path)
                                route.fulfill(json=r, headers=h)
                            elif path.endswith(("/auth/me", "/users/me")):
                                route.fulfill(
                                    json=dict(
                                        id=actor,
                                        role=role,
                                        is_active=True,
                                        email="vehicle-copy@example.test",
                                        first_name="Prueba",
                                        last_name="Copia",
                                    ),
                                    headers=h,
                                )
                            elif (
                                path.startswith("/api/v1/")
                                or u.netloc != urlparse(base).netloc
                            ):
                                route.fulfill(
                                    json=dict(items=[], unread_count=0), headers=h
                                )
                            else:
                                route.continue_()

                        c.route("**/*", route)

                    def start():
                        live[0] = pw.chromium.launch_persistent_context(
                            profile,
                            executable_path=a.chromium,
                            args=["--no-sandbox", "--disable-dev-shm-usage"],
                            viewport=dict(width=width, height=844),
                            locale="es-VE",
                            reduced_motion="reduce",
                            service_workers="block",
                            accept_downloads=True,
                        )
                        attach(live[0])
                        return live[0]

                    def restart():
                        live[0].close()
                        return start()

                    try:
                        result = exercise(
                            start,
                            restart,
                            base,
                            a.artifacts_dir,
                            actor,
                            role,
                            width,
                            key,
                            r,
                            reads,
                        )
                        print(f"PASS restart/lookup {role}-{width}", flush=True)
                        checks += result["checks"]
                        screens += result["screenshots"]
                        checks += [
                            f"{role}-{width}:" + item
                            for item in race(live[0], base, actor, key)
                        ]
                        live[0].close()
                        live[0] = None
                    finally:
                        if live[0]:
                            live[0].close()
    assert len(checks) == 54 and len(screens) == 18 and not errors and not writes
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                page_errors=errors,
                business_writes=writes,
                synthetic_api=True,
                real_indexeddb=True,
                persistent_browser_restart=True,
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS54 real IndexedDB browser checks,18captures,no business writes")


if __name__ == "__main__":
    main()
