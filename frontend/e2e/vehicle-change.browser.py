"""Original administrative edits recover after lost responses; no automatic replay."""

import argparse, json
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID, uuid4
from playwright.sync_api import sync_playwright, expect

expect.set_options(timeout=20000)


def route(vehicle):
    return "/manager/fleet/vehicles/" + vehicle + "/administrative"


def click(page, name):
    target = page.get_by_role("button", name=name, exact=True)
    target.evaluate("e=>e.scrollIntoView({block:'center'})")
    target.click()


def bounded(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    d = page.get_by_role("dialog")
    if d.count():
        for b in d.locator("button").all():
            b.scroll_into_view_if_needed()
            assert b.evaluate(
                "e=>{let r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight}"
            )


def exercise(page, base, out, actor, vehicle, role, width, state):
    checks = []
    screens = []
    downloads = []
    prefix = f"{role}-{width}"
    page.goto(base + route(vehicle), wait_until="domcontentloaded")
    expect(
        page.get_by_role(
            "heading", name="Edición administrativa verificable", exact=True
        )
    ).to_be_visible()
    assert not state["posts"] and not state["lookups"] and not state["reads"]
    click(page, "Consultar ficha actual para edición")
    expect(
        page.get_by_role("region", name="Ficha actual consultada", exact=True)
    ).to_be_visible()
    page.get_by_label("Modificar color", exact=True).check()
    page.get_by_label("Valor de color", exact=True).fill("Red")
    click(page, "Revisar cambio con clave nueva")
    expect(
        page.get_by_role("dialog", name="Confirmar cambio administrativo", exact=True)
    ).to_be_visible()
    assert not state["posts"]
    bounded(page)
    checks.append(
        prefix + ":read selection and central review precede every confirmed edit"
    )
    click(page, "Confirmar envío del cambio")
    d = page.get_by_role("dialog", name="Revisar cambio administrativo", exact=True)
    expect(d).to_be_visible()
    assert len(state["posts"]) == 1 and state["reserved_before_post"]
    bounded(page)
    name = f"uncertain-{prefix}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    d.get_by_role("button", name="Entendido", exact=True).click()
    first = state["receipts"][0]
    key = first["request_key"]
    checks.append(
        prefix + ":lost POST acknowledgement preserves a key reserved before send"
    )
    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_test_id("vehicle-change-key")).to_have_text(key)
    assert (
        len(state["posts"]) == 1 and len(state["reads"]) == 1 and not state["lookups"]
    )
    click(page, "Consultar comprobante del cambio")
    original = page.get_by_test_id("vehicle-change-receipt")
    expect(original).to_contain_text("Blue")
    expect(original).to_contain_text("Red")
    assert len(state["posts"]) == len(state["lookups"]) == 1
    original.locator("h2").scroll_into_view_if_needed()
    name = f"original-{prefix}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    bounded(page)
    checks.append(
        prefix
        + ":fresh page explicitly retrieves original before and after without replay"
    )
    # Close the informative receipt notice through its public control before
    # operating on a control underneath its bottom-right position.
    notice = page.get_by_text(
        "Comprobante original consultado sin reenviar el cambio.", exact=True
    )
    if notice.count() and notice.is_visible():
        notice.locator("xpath=ancestor::li[@data-sonner-toast][1]").locator(
            "button[data-close-button]"
        ).click()
        expect(notice).not_to_be_visible()
    click(page, "Preparar otro cambio administrativo")
    click(page, "Retirar clave del cambio confirmado")
    expect(original).to_have_count(0)
    expect(
        page.get_by_role("region", name="Ficha actual consultada", exact=True)
    ).to_have_count(0)
    assert len(state["posts"]) == len(state["reads"]) == len(state["lookups"]) == 1
    checks.append(
        prefix
        + ":verified local retirement retains server history and requires a new current read"
    )
    click(page, "Consultar ficha actual para edición")
    expect(
        page.get_by_role("region", name="Ficha actual consultada", exact=True)
    ).to_be_visible()
    page.get_by_label("Modificar notas", exact=True).check()
    page.get_by_label("Valor de notas", exact=True).fill("NOTE_AFTER_270")
    click(page, "Revisar cambio con clave nueva")
    click(page, "Confirmar envío del cambio")
    expect(d).to_be_visible()
    d.get_by_role("button", name="Entendido", exact=True).click()
    assert len(state["posts"]) == 2 and len(state["receipts"]) == 2
    second = state["receipts"][1]
    assert first["request_key"] != second["request_key"]
    click(page, "Revisar archivo de referencia local")
    archive = page.get_by_role(
        "dialog", name="Archivar referencia sin comprobante", exact=True
    )
    expect(archive).to_be_visible()
    assert archive.get_by_role(
        "button", name="Archivar solo referencia local", exact=True
    ).is_disabled()
    with page.expect_download() as event:
        click(page, "Preparar archivo privado de referencia")
    dl = event.value
    assert dl.failure() is None
    name = f"change-key-{prefix}.json"
    dl.save_as(out / name)
    raw = (out / name).read_text()
    file = json.loads(raw)
    assert file == dict(
        schema="delivery360.vehicle-change-key",
        version=1,
        actor_id=actor,
        request_key=second["request_key"],
        vehicle_id=vehicle,
        expected_revision=second["original"]["expected_revision"],
    )
    assert "NOTE_AFTER_270" not in raw and "Blue" not in raw and "Red" not in raw
    downloads.append(name)
    page.get_by_role(
        "checkbox",
        name="He guardado el archivo y revisado el resultado con un responsable.",
        exact=True,
    ).check()
    bounded(page)
    name = f"archive-{prefix}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    click(page, "Archivar solo referencia local")
    expect(page.get_by_test_id("vehicle-change-key")).to_have_count(0)
    assert len(state["posts"]) == 2 and len(state["lookups"]) == 1
    checks.append(
        prefix
        + ":reviewed archival requires minimal private file and explicit acknowledgement without cancelling"
    )
    page.get_by_label("Clave de cambio a consultar", exact=True).fill(
        file["request_key"]
    )
    click(page, "Consultar comprobante del cambio")
    expect(original).to_contain_text("NOTE_AFTER_270")
    expect(page.get_by_test_id("vehicle-change-key")).to_have_count(0)
    assert len(state["posts"]) == len(state["lookups"]) == 2
    checks.append(
        prefix
        + ":archived reference manually queries its own original without reserving or replaying"
    )
    page.evaluate(
        "localStorage.removeItem('refresh_token');localStorage.removeItem('access_token');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:null}));"
    )
    expect(original).to_have_count(0)
    expect(page.get_by_test_id("vehicle-change-key")).to_have_count(0)
    checks.append(
        prefix + ":credential withdrawal hides original administrative changes"
    )
    return dict(checks=checks, screenshots=screens, downloads=downloads)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:3072")
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    a = p.parse_args()
    base = a.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    checks = []
    screens = []
    downloads = []
    errors = []
    rejected = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for role in ["SUPERADMIN", "GERENTE"]:
            for width in [320, 390, 1280]:
                actor = str(uuid4())
                vehicle = str(uuid4())
                state = dict(
                    posts=[],
                    lookups=[],
                    reads=[],
                    receipts=[],
                    reserved_before_post=False,
                )
                before = dict(
                    model="Model",
                    color="Blue",
                    year=2026,
                    insurance_expiry=None,
                    notes="Before",
                )
                current = dict(
                    id=vehicle,
                    plate="T270TEST",
                    type="MOTO",
                    status="ACTIVO",
                    revision="a" * 64,
                    edit_revision="a" * 64,
                    rider_id=None,
                    rider_profile_id=None,
                    rider_name=None,
                    created_at="2026-12-24T00:00:00Z",
                    updated_at=None,
                    **before,
                )
                c = browser.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                    accept_downloads=True,
                )
                c.set_default_timeout(20000)
                c.add_cookies([dict(name="auth-token", value="synthetic270", url=base)])
                c.add_init_script(
                    "if(location.origin === "
                    + json.dumps(base)
                    + "){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic270');localStorage.setItem('refresh_token','refresh270');}"
                )
                c.route_web_socket("**/*", lambda _: None)
                page = c.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))

                def handler(r):
                    q = r.request
                    u = urlparse(q.url)
                    path = u.path.rstrip("/")
                    h = {
                        "access-control-allow-origin": base,
                        "access-control-allow-headers": "authorization,content-type,idempotency-key",
                        "access-control-allow-methods": "GET,POST,OPTIONS",
                    }
                    if q.method == "OPTIONS":
                        r.fulfill(status=204, headers=h)
                    elif (
                        q.method == "POST"
                        and path == f"/api/v1/vehicles/{vehicle}/changes"
                    ):
                        key = str(UUID(q.headers["idempotency-key"]))
                        body = q.post_data_json
                        stored = page.evaluate(
                            "v=>JSON.parse(sessionStorage.getItem('delivery360.vehicle-change.v1:'+v.actor+':'+v.vehicle))",
                            dict(actor=actor, vehicle=vehicle),
                        )
                        state["reserved_before_post"] = (
                            stored["request_key"] == key
                            and stored["expected_revision"] == body["expected_revision"]
                        )
                        assert state["reserved_before_post"]
                        assert (
                            set(body) == {"expected_revision", "changes"}
                            and body["expected_revision"] == current["edit_revision"]
                        )
                        assert body["changes"] == (
                            {"color": "Red"}
                            if not state["posts"]
                            else {"notes": "NOTE_AFTER_270"}
                        )
                        old = {k: current[k] for k in before}
                        state["posts"].append(dict(key=key, body=body))
                        current.update(body["changes"])
                        current["edit_revision"] = (
                            "b" if len(state["posts"]) == 1 else "c"
                        ) * 64
                        new = {k: current[k] for k in before}
                        state["receipts"].append(
                            dict(
                                version=1,
                                actor_id=actor,
                                request_key=key,
                                vehicle_id=vehicle,
                                created_at="2026-12-24T00:00:00.123456Z",
                                original=dict(
                                    expected_revision=body["expected_revision"],
                                    result_revision=current["edit_revision"],
                                    changes=body["changes"],
                                    before=old,
                                    after=new,
                                ),
                                current_state_verified=False,
                            )
                        )
                        r.abort("failed")
                    elif q.method == "GET" and path == f"/api/v1/vehicles/{vehicle}":
                        state["reads"].append(path)
                        r.fulfill(json=current, headers=h)
                    elif q.method == "GET" and path.startswith(
                        "/api/v1/vehicles/changes/"
                    ):
                        key = path.rsplit("/", 1)[-1]
                        state["lookups"].append(key)
                        value = next(
                            x for x in state["receipts"] if x["request_key"] == key
                        )
                        r.fulfill(json=value, headers=h)
                    elif q.method not in ("GET", "OPTIONS"):
                        rejected.append(dict(method=q.method, path=path))
                        r.abort()
                    elif path.endswith(("/auth/me", "/users/me")):
                        r.fulfill(
                            json=dict(
                                id=actor,
                                role=role,
                                is_active=True,
                                email="change@example.test",
                                first_name="Prueba",
                                last_name="Cambio",
                            ),
                            headers=h,
                        )
                    elif (
                        path.startswith("/api/v1/") or u.netloc != urlparse(base).netloc
                    ):
                        r.fulfill(json=dict(items=[], unread_count=0), headers=h)
                    else:
                        r.continue_()

                c.route("**/*", handler)
                result = exercise(
                    page, base, a.artifacts_dir, actor, vehicle, role, width, state
                )
                checks += result["checks"]
                screens += result["screenshots"]
                downloads += result["downloads"]
                c.close()
        browser.close()
    assert (
        len(checks) == 42
        and len(screens) == 18
        and len(downloads) == 6
        and not errors
        and not rejected
    )
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                downloads=downloads,
                page_errors=errors,
                rejected_writes=rejected,
                synthetic_api=True,
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS42 administrative receipt checks,18captures,6minimal keyfiles")


if __name__ == "__main__":
    main()
