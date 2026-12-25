"""Private422 feedback, preserved filters and explicit recovery in both fleet views."""

import argparse
import importlib.util
import json
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect

expect.set_options(timeout=20000)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:3072")
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    a = p.parse_args()
    base = a.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location(
        "fleet_ui", Path(__file__).with_name("fleet-read-cancellation.browser.py")
    )
    ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ui)
    checks = []
    screens = []
    errors = []
    writes = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for kind, v in ui.VIEWS.items():
            for role in ["SUPERADMIN", "GERENTE"]:
                for width in [320, 390, 1280]:
                    tag = f"{kind}-{role}-{width}"
                    actor = str(uuid4())
                    state = dict(reads=0, invalid=False)
                    c = browser.new_context(
                        viewport=dict(width=width, height=844),
                        locale="es-VE",
                        reduced_motion="reduce",
                        service_workers="block",
                    )
                    c.set_default_timeout(20000)
                    c.add_cookies(
                        [dict(name="auth-token", value="synthetic292", url=base)]
                    )
                    c.add_init_script(
                        "if(location.origin==="
                        + json.dumps(base)
                        + "){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic292');localStorage.setItem('refresh_token','refresh292');}"
                    )
                    c.route_web_socket("**/*", lambda _: None)
                    page = c.new_page()
                    page.on("pageerror", lambda e: errors.append(str(e)))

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
                        elif path == v["endpoint"]:
                            state["reads"] += 1
                            if state["invalid"]:
                                state["invalid"] = False
                                route.fulfill(
                                    status=422,
                                    json={"detail": "PRIVATE-QUERY-CONTENTS"},
                                    headers=h,
                                )
                            else:
                                route.fulfill(json=ui.fixture(kind), headers=h)
                        elif path.endswith(("/auth/me", "/users/me")):
                            route.fulfill(
                                json=dict(
                                    id=actor,
                                    role=role,
                                    is_active=True,
                                    email="query@example.test",
                                    first_name="Prueba",
                                    last_name="Filtros",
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
                    page.goto(base + v["route"], wait_until="domcontentloaded")
                    expect(
                        page.get_by_role("heading", name=v["heading"], exact=True)
                    ).to_be_visible()
                    page.get_by_label(v["field"], exact=True).fill("D292-FILTER")
                    assert state["reads"] == 0
                    ui.click(page, v["query"])
                    expect(page.get_by_test_id(v["total"])).to_have_text("0")
                    assert state["reads"] == 1
                    checks.append(tag + ":valid lookup remains explicit")
                    page.get_by_label(v["field"], exact=True).fill("D292-REVIEW")
                    expect(page.get_by_test_id(v["total"])).to_have_count(0)
                    state["invalid"] = True
                    ui.click(page, v["query"])
                    dialog = page.get_by_role("dialog", name=v["dialog"], exact=True)
                    expect(dialog).to_be_visible()
                    expect(dialog).to_contain_text("filtros o paginación")
                    expect(
                        page.get_by_text("PRIVATE-QUERY-CONTENTS", exact=True)
                    ).to_have_count(0)
                    expect(
                        page.get_by_role(
                            "button", name="Descargar resumen JSON", exact=True
                        )
                    ).to_have_count(0)
                    assert state["reads"] == 2 and page.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth"
                    )
                    name = f"query-error-{tag}.png"
                    page.screenshot(
                        path=str(a.artifacts_dir / name), animations="disabled"
                    )
                    screens.append(name)
                    checks.append(
                        tag
                        + ":invalid query clears prior data and uses private central feedback"
                    )
                    ui.click(page, "Entendido")
                    expect(page.get_by_label(v["field"], exact=True)).to_have_value(
                        "D292-REVIEW"
                    )
                    assert state["reads"] == 2
                    ui.click(page, v["query"])
                    expect(page.get_by_test_id(v["total"])).to_have_text("0")
                    assert state["reads"] == 3
                    page.get_by_test_id(v["total"]).evaluate(
                        "e=>e.scrollIntoView({block:'center',behavior:'instant'})"
                    )
                    name = f"recovered-{tag}.png"
                    page.screenshot(
                        path=str(a.artifacts_dir / name), animations="disabled"
                    )
                    screens.append(name)
                    checks.append(
                        tag
                        + ":filters survive and only explicit retry reloads a valid snapshot"
                    )
                    page.evaluate(
                        "localStorage.removeItem('refresh_token');localStorage.removeItem('access_token');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:null}));"
                    )
                    expect(
                        page.get_by_role(
                            "button", name="Descargar resumen JSON", exact=True
                        )
                    ).to_have_count(0)
                    checks.append(
                        tag + ":credential withdrawal removes private export controls"
                    )
                    c.close()
        browser.close()
    assert len(checks) == 48 and len(screens) == 24 and not errors and not writes
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                page_errors=errors,
                business_writes=writes,
                synthetic_api=True,
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS48 private query feedback checks,24captures,zero business writes")


if __name__ == "__main__":
    main()
