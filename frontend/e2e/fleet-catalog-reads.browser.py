"""Read-only fleet catalogs: cancellation, total deadline, roles and session withdrawal."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect, Error as PlaywrightError

VIEWS = {
    "riders": dict(
        route="/manager/fleet/riders",
        endpoint="/api/v1/riders",
        heading="Gestión de Repartidores",
    ),
    "vehicles": dict(
        route="/manager/fleet/vehicles",
        endpoint="/api/v1/vehicles",
        heading="Flota de Vehículos",
    ),
    "zones": dict(
        route="/manager/fleet/zones",
        endpoint="/api/v1/zones",
        heading="Zonas de Reparto",
    ),
}


def click(page, name):
    button = page.get_by_role("button", name=name, exact=True)
    button.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
    button.click()


def release(route, synthetic):
    try:
        if synthetic:
            route.fulfill(json=[])
        else:
            route.continue_()
    except PlaywrightError:
        if not route.request.failure:
            raise


def wait_reads(page, state, count):
    for _ in range(100):
        if state["reads"] >= count:
            break
        page.wait_for_timeout(50)
    assert state["reads"] == count, state["reads"]


def _exercise(page, base, out, kind, role, width, state):
    view = VIEWS[kind]
    tag = f"{kind}-{role}-{width}"
    checks, screens = [], []
    state["phase"] = "bootstrap"
    state["deadline_clock_started"] = False
    with page.expect_request(
        lambda request: request.method == "GET"
        and urlparse(request.url).path.rstrip("/") == view["endpoint"]
    ) as initial_request:
        page.goto(base + view["route"], wait_until="domcontentloaded")
    assert initial_request.value.method == "GET"
    heading = page.get_by_role("heading", name=view["heading"], exact=True)
    expect(heading).to_be_visible()
    heading_box = heading.bounding_box()
    assert heading_box and heading_box["width"] >= 120, heading_box
    expect(
        page.get_by_role("button", name="Cancelar consulta", exact=True)
    ).to_be_visible()
    wait_reads(page, state, 1)
    cancel_box = page.get_by_role("button", name="Cancelar consulta", exact=True).bounding_box()
    assert cancel_box
    assert (
        cancel_box["x"] >= heading_box["x"] + heading_box["width"]
        or cancel_box["x"] + cancel_box["width"] <= heading_box["x"]
        or cancel_box["y"] >= heading_box["y"] + heading_box["height"]
        or cancel_box["y"] + cancel_box["height"] <= heading_box["y"]
    ), (heading_box, cancel_box)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    name = f"pending-{tag}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    checks.append(
        tag + ":one initial automatic read is cancellable without business writes"
    )
    click(page, "Cancelar consulta")
    expect(page.get_by_role("button", name="Actualizar", exact=True)).to_be_enabled()
    expect(
        page.get_by_role("button", name="Cancelar consulta", exact=True)
    ).to_have_count(0)
    assert state["reads"] == 1
    label = {"riders": "repartidores", "vehicles": "vehículos", "zones": "zonas"}[kind]
    expect(
        page.get_by_text(
            f"Consulta de {label} no confirmada. Pulsa Actualizar para consultar.",
            exact=True,
        )
    ).to_be_visible()
    checks.append(
        tag
        + ":manual cancellation releases UI without retry or claiming an empty confirmed catalog"
    )
    state["hold"] = False
    click(page, "Actualizar")
    wait_reads(page, state, 2)
    expect(
        page.get_by_role("button", name="Cancelar consulta", exact=True)
    ).to_have_count(0)
    for route in state["held"]:
        release(route, state["synthetic"])
    state["held"].clear()
    expect(page.get_by_role("button", name="Actualizar", exact=True)).to_be_enabled()
    checks.append(
        tag
        + ":explicit replacement completes and retired transport cannot keep UI locked"
    )
    state["phase"] = "deadline"
    page.clock.install()
    state["deadline_clock_started"] = True
    state["hold"] = True
    click(page, "Actualizar")
    wait_reads(page, state, 3)
    page.clock.fast_forward(30001)
    dialog = page.get_by_role("alertdialog")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_text("superó los 30 segundos", exact=False)).to_be_visible()
    expect(
        page.get_by_role("button", name="Cancelar consulta", exact=True)
    ).to_have_count(0)
    assert state["reads"] == 3
    name = f"timeout-{tag}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    click(page, "Entendido")
    checks.append(
        tag + ":30second total deadline reports centrally without automatic retry"
    )
    state["hold"] = False
    click(page, "Actualizar")
    wait_reads(page, state, 4)
    expect(
        page.get_by_role("button", name="Cancelar consulta", exact=True)
    ).to_have_count(0)
    for route in state["held"]:
        release(route, state["synthetic"])
    state["held"].clear()
    if kind == "vehicles":
        expect(
            page.get_by_role("button", name="Registrar Vehículo", exact=True)
        ).to_have_count(0 if role == "OPERADOR" else 1)
        expect(
            page.get_by_role("link", name="Inventario completo y totales", exact=True)
        ).to_have_count(0 if role == "OPERADOR" else 1)
        if role == "OPERADOR":
            expect(
                page.get_by_role("button", name="Acciones de vehículo", exact=False)
            ).to_have_count(0)
        checks.append(
            tag
            + ":Operator retains reads and only management roles receive write controls"
        )
    page.evaluate(
        "localStorage.removeItem('refresh_token');localStorage.removeItem('access_token');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:null}));"
    )
    expect(page.get_by_role("heading", name=view["heading"], exact=True)).to_have_count(
        0
    )
    expect(
        page.get_by_role("button", name="Cancelar consulta", exact=True)
    ).to_have_count(0)
    checks.append(tag + ":credential withdrawal removes the complete private catalog")
    return dict(checks=checks, screenshots=screens)


def exercise(page, base, out, kind, role, width, state):
    try:
        return _exercise(page, base, out, kind, role, width, state)
    except Exception as error:
        # Preserve diagnostics without recording storage, tokens or response bodies.
        tag = f"{kind}-{role}-{width}"
        try:
            data = dict(
                case=tag,
                error_type=type(error).__name__,
                phase=state.get("phase"),
                deadline_clock_started=state.get("deadline_clock_started", False),
                path=urlparse(page.url).path,
                reads=state["reads"],
                document=page.evaluate(
                    """() => ({ready:document.readyState,visibility:document.visibilityState,headings:[...document.querySelectorAll('h1')].map(e=>({width:e.getBoundingClientRect().width,height:e.getBoundingClientRect().height,visibility:getComputedStyle(e).visibility,display:getComputedStyle(e).display,hiddenAncestor:!!e.closest('[hidden]'),ariaHiddenAncestor:!!e.closest('[aria-hidden="true"]')}))})"""
                ),
            )
            (out / f"failure-{tag}.json").write_text(json.dumps(data, indent=2) + "\n")
            page.screenshot(path=str(out / f"failure-{tag}.png"), animations="disabled")
        except Exception:
            pass
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3072")
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    checks, screens, errors, writes = [], [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        for kind in VIEWS:
            for role in ["SUPERADMIN", "GERENTE", "OPERADOR"]:
                for width in [320, 1280]:
                    context = browser.new_context(
                        viewport=dict(width=width, height=844),
                        locale="es-VE",
                        reduced_motion="reduce",
                        service_workers="block",
                    )
                    context.set_default_timeout(20000)
                    actor = str(uuid4())
                    context.add_cookies(
                        [dict(name="auth-token", value="catalog294", url=base)]
                    )
                    context.add_init_script(
                        "if(location.origin==="
                        + json.dumps(base)
                        + "){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','catalog294');localStorage.setItem('refresh_token','refresh294');}"
                    )
                    context.route_web_socket("**/*", lambda _: None)
                    page = context.new_page()
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    state = dict(reads=0, hold=True, held=[], synthetic=True)

                    def handler(route):
                        request = route.request
                        url = urlparse(request.url)
                        path = url.path.rstrip("/")
                        headers = {
                            "access-control-allow-origin": base,
                            "access-control-allow-headers": "authorization,content-type",
                            "access-control-allow-methods": "GET,OPTIONS",
                        }
                        if request.method == "OPTIONS":
                            route.fulfill(status=204, headers=headers)
                        elif request.method != "GET":
                            writes.append(dict(method=request.method, path=path))
                            route.abort()
                        elif path == VIEWS[kind]["endpoint"]:
                            state["reads"] += 1
                            if state["hold"]:
                                state["held"].append(route)
                            else:
                                route.fulfill(json=[], headers=headers)
                        elif path.endswith(("/auth/me", "/users/me")):
                            route.fulfill(
                                json=dict(
                                    id=actor,
                                    role=role,
                                    is_active=True,
                                    email="catalog@example.test",
                                    first_name="Prueba",
                                    last_name="Catálogo",
                                ),
                                headers=headers,
                            )
                        elif (
                            path.startswith("/api/v1/")
                            or url.netloc != urlparse(base).netloc
                        ):
                            route.fulfill(
                                json=dict(items=[], unread_count=0), headers=headers
                            )
                        else:
                            route.continue_()

                    context.route("**/*", handler)
                    result = exercise(
                        page, base, args.artifacts_dir, kind, role, width, state
                    )
                    checks += result["checks"]
                    screens += result["screenshots"]
                    context.close()
        browser.close()
    assert len(checks) == 96 and len(screens) == 36 and not errors and not writes
    (args.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                page_errors=errors,
                business_writes=writes,
                synthetic_api=True,
                deadline_seconds=30,
                simulated_browser_clock=True,
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS96 fleet catalog checks,36captures,zero business writes")


if __name__ == "__main__":
    main()
