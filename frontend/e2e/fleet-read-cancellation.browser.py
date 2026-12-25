"""Explicit cancellation, bounded wait and retry on both fleet read screens."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect, Error as PlaywrightError

VIEWS = {
    "riders": dict(
        route="/manager/fleet/riders/directory",
        endpoint="/api/v1/riders/directory",
        heading="Directorio operativo de repartidores",
        query="Consultar directorio completo",
        field="Buscar por nombre",
        total="directory-count-total",
        dialog="Revisar consulta de directorio",
    ),
    "vehicles": dict(
        route="/manager/fleet/vehicles/inventory",
        endpoint="/api/v1/vehicles/inventory",
        heading="Inventario de vehículos verificable",
        query="Consultar inventario completo",
        field="Buscar placa o modelo",
        total="count-total",
        dialog="Revisar consulta de inventario",
    ),
}
PREFIX = "D291-NO-MATCH-CANCELLATION"


def click(page, name):
    button = page.get_by_role("button", name=name, exact=True)
    button.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
    button.click()


def release(route, response=None):
    try:
        if response is None:
            route.continue_()
        else:
            route.fulfill(json=response)
    except PlaywrightError:
        # An intentionally cancelled browser request may already be gone.
        if not route.request.failure:
            raise


def fixture(kind):
    counts = (
        [
            "total",
            "active",
            "pending",
            "inactive",
            "busy",
            "suspended",
            "status_unknown",
            "online",
            "online_unknown",
            "accounts_active",
            "accounts_unknown",
            "order_linked",
            "company_linked",
            "undated",
        ]
        if kind == "riders"
        else [
            "total",
            "active",
            "maintenance",
            "inactive",
            "available",
            "insurance_expired",
            "insurance_missing",
        ]
    )
    filters = (
        dict(status=None, online=None, account_active=None, search_applied=True)
        if kind == "riders"
        else dict(type=None, status=None, available_only=False, search_applied=True)
    )
    return dict(
        version=1,
        snapshot_scope="single_statement_per_page",
        generated_at="2026-12-25T00:00:00Z",
        filters=filters,
        counts=dict.fromkeys(counts, 0),
        limit=50,
        items=[],
        next_cursor=None,
    )


def exercise(page, base, out, kind, role, width, state):
    v = VIEWS[kind]
    tag = f"{kind}-{role}-{width}"
    checks = []
    screens = []
    page.goto(base + v["route"], wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name=v["heading"], exact=True)).to_be_visible()
    page.get_by_label(v["field"], exact=True).fill(PREFIX)
    assert state["reads"] == 0
    state["hold"] = True
    click(page, v["query"])
    expect(
        page.get_by_role("button", name="Cancelar consulta", exact=True)
    ).to_be_visible()
    # The pending UI may paint before Playwright dispatches the intercepted request.
    # Wait only for that event; an extra request still fails the exact assertion.
    for _ in range(100):
        if state["reads"] >= 1:
            break
        page.wait_for_timeout(50)
    assert state["reads"] == 1, f"expected one intercepted read, got {state['reads']}"
    name = f"pending-{tag}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    click(page, "Cancelar consulta")
    expect(page.get_by_role("button", name=v["query"], exact=True)).to_be_enabled()
    expect(page.get_by_label(v["field"], exact=True)).to_be_enabled()
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(
        page.get_by_role("button", name="Descargar resumen JSON", exact=True)
    ).to_have_count(0)
    assert state["reads"] == 1
    checks.append(
        tag
        + ":manual cancellation unlocks filters and query without automatic retry or export"
    )
    state["hold"] = False
    click(page, v["query"])
    expect(page.get_by_test_id(v["total"])).to_have_text("0")
    assert state["reads"] == 2
    for route in state["held"]:
        release(route, fixture(kind) if state["synthetic"] else None)
    state["held"].clear()
    expect(page.get_by_test_id(v["total"])).to_have_text("0")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    checks.append(
        tag
        + ":explicit retry succeeds and cancelled transport cannot replace its result"
    )
    if width == 320:
        state["hold"] = True
        click(page, v["query"])
        dialog = page.get_by_role("dialog", name=v["dialog"], exact=True)
        expect(dialog).to_be_visible(timeout=45000)
        assert state["reads"] == 3
        name = f"timeout-{tag}.png"
        page.screenshot(path=str(out / name), animations="disabled")
        screens.append(name)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        click(page, "Entendido")
        state["hold"] = False
        click(page, v["query"])
        expect(page.get_by_test_id(v["total"])).to_have_text("0")
        assert state["reads"] == 4
        for route in state["held"]:
            release(route, fixture(kind) if state["synthetic"] else None)
        state["held"].clear()
        checks.append(
            tag
            + ":30second total deadline reports centrally and only explicit retry reads again"
        )
    page.evaluate(
        "localStorage.removeItem('refresh_token');localStorage.removeItem('access_token');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:null}));"
    )
    expect(
        page.get_by_role("button", name="Descargar resumen JSON", exact=True)
    ).to_have_count(0)
    checks.append(
        tag + ":credential withdrawal removes private results and export controls"
    )
    return dict(checks=checks, screenshots=screens)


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
    errors = []
    writes = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for kind in VIEWS:
            for role in ["SUPERADMIN", "GERENTE"]:
                for width in [320, 390, 1280]:
                    c = browser.new_context(
                        viewport=dict(width=width, height=844),
                        locale="es-VE",
                        reduced_motion="reduce",
                        service_workers="block",
                    )
                    c.set_default_timeout(20000)
                    actor = str(uuid4())
                    c.add_cookies(
                        [dict(name="auth-token", value="synthetic291", url=base)]
                    )
                    c.add_init_script(
                        "if(location.origin==="
                        + json.dumps(base)
                        + "){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic291');localStorage.setItem('refresh_token','refresh291');}"
                    )
                    c.route_web_socket("**/*", lambda _: None)
                    page = c.new_page()
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    state = dict(reads=0, hold=False, held=[], synthetic=True)

                    def handler(route):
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
                        elif path == VIEWS[kind]["endpoint"]:
                            state["reads"] += 1
                            if state["hold"]:
                                state["held"].append(route)
                            else:
                                route.fulfill(json=fixture(kind), headers=h)
                        elif path.endswith(("/auth/me", "/users/me")):
                            route.fulfill(
                                json=dict(
                                    id=actor,
                                    role=role,
                                    is_active=True,
                                    email="cancellation@example.test",
                                    first_name="Prueba",
                                    last_name="Consulta",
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

                    c.route("**/*", handler)
                    result = exercise(
                        page, base, a.artifacts_dir, kind, role, width, state
                    )
                    checks += result["checks"]
                    screens += result["screenshots"]
                    c.close()
        browser.close()
    assert len(checks) == 40 and len(screens) == 16 and not errors and not writes
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                page_errors=errors,
                business_writes=writes,
                synthetic_api=True,
                deadline_seconds=30,
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS40 fleet cancellation checks,16captures,zero business writes")


if __name__ == "__main__":
    main()
