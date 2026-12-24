"""Complete inventory totals, explicit keyset reads, private summaries and faults."""

import argparse, csv, io, json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect

expect.set_options(timeout=20000)
ROUTE = "/manager/fleet/riders/directory"


def click(page, name):
    target = page.get_by_role("button", name=name, exact=True)
    target.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
    target.click()


def exercise(page, base, out, role, width, state, prefix):
    checks = []
    screens = []
    downloads = []
    tag = f"{role}-{width}"
    page.goto(base + ROUTE, wait_until="domcontentloaded")
    expect(
        page.get_by_role(
            "heading", name="Directorio operativo de repartidores", exact=True
        )
    ).to_be_visible()
    assert not state["reads"]
    page.get_by_label("Buscar por nombre", exact=True).fill(prefix)
    assert not state["reads"]
    checks.append(tag + ":filters require explicit query without automatic reads")
    click(page, "Consultar directorio completo")
    expect(page.get_by_test_id("directory-count-total")).to_have_text("51")
    expect(
        page.get_by_text(
            "50 filas en esta página · 51 repartidores en toda la selección.",
            exact=True,
        )
    ).to_be_visible()
    assert len(state["reads"]) == 1
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.get_by_test_id("directory-count-total").evaluate(
        "e=>e.scrollIntoView({block:'center',behavior:'instant'})"
    )
    name = f"counts-{tag}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    checks.append(tag + ":full selection totals remain51 while first page contains50")
    click(page, "Página siguiente")
    expect(
        page.get_by_text(
            "1 filas en esta página · 51 repartidores en toda la selección.", exact=True
        )
    ).to_be_visible()
    expect(page.get_by_test_id("directory-count-total")).to_have_text("51")
    expect(page.get_by_text("Estado: Sin dato", exact=True)).to_be_visible()
    expect(page.get_by_text("Conexión: Sin dato", exact=True)).to_be_visible()
    expect(page.get_by_text("Cuenta: Sin dato", exact=True)).to_be_visible()
    expect(page.get_by_text("Sin fecha de alta registrada", exact=True)).to_be_visible()
    assert len(state["reads"]) == 2
    checks.append(tag + ":explicit next page uses cursor and preserves complete totals")
    for fmt in ["JSON", "CSV"]:
        with page.expect_download() as event:
            click(page, "Descargar resumen " + fmt)
        dl = event.value
        assert dl.failure() is None
        name = f"summary-{tag}.{fmt.lower()}"
        dl.save_as(out / name)
        raw = (out / name).read_text(encoding="utf-8-sig")
        assert (
            prefix not in raw
            and "PRIVATE" not in raw
            and "cursor" not in raw
            and "full_name" not in raw
        )
        if fmt == "JSON":
            d = json.loads(raw)
            assert (
                d["counts"]["total"] == 51
                and d["returned_rows"] == 1
                and not d["page_has_more"]
                and not d["identities_included"]
                and not d["acceptance_verified"]
                and not d["current_state_verified"]
            )
            assert d["filters"]["search_applied"]
        else:
            rows = list(csv.DictReader(io.StringIO(raw)))
            assert (
                len(rows) == 1
                and rows[0]["total"] == "51"
                and rows[0]["filas_pagina"] == "1"
                and rows[0]["incluye_identidades"] == "false"
                and rows[0]["busqueda_aplicada"] == "true"
            )
        downloads.append(name)
    assert len(state["reads"]) == 2
    checks.append(
        tag + ":JSON and CSV summaries exclude identities and do not fetch again"
    )
    page.get_by_label("Buscar por nombre", exact=True).fill(prefix + "missing")
    expect(page.get_by_test_id("directory-count-total")).to_have_count(0)
    state["fail_next"] = True
    click(page, "Consultar directorio completo")
    dialog = page.get_by_role(
        "dialog", name="Revisar consulta de directorio", exact=True
    )
    expect(dialog).to_be_visible()
    assert len(state["reads"]) == 3
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    name = f"error-{tag}.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    click(page, "Entendido")
    expect(page.get_by_test_id("directory-count-total")).to_have_count(0)
    checks.append(
        tag
        + ":changed filters retire old results and a transport fault uses a central modal"
    )
    page.evaluate(
        "localStorage.removeItem('refresh_token');localStorage.removeItem('access_token');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:null}));"
    )
    expect(
        page.get_by_role("button", name="Descargar resumen JSON", exact=True)
    ).to_have_count(0)
    checks.append(tag + ":credential withdrawal leaves no old export controls")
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
    writes = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for role in ["SUPERADMIN", "GERENTE"]:
            for width in [320, 390, 1280]:
                actor = str(uuid4())
                prefix = "D290PRIVATE"
                state = dict(reads=[], fail_next=False)
                c = b.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                    accept_downloads=True,
                )
                c.set_default_timeout(20000)
                c.add_cookies([dict(name="auth-token", value="synthetic290", url=base)])
                c.add_init_script(
                    "if(location.origin === "
                    + json.dumps(base)
                    + "){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic290');localStorage.setItem('refresh_token','refresh290');}"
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
                        "access-control-allow-headers": "authorization,content-type",
                        "access-control-allow-methods": "GET,OPTIONS",
                    }
                    if q.method == "OPTIONS":
                        r.fulfill(status=204, headers=h)
                    elif q.method != "GET":
                        writes.append(dict(method=q.method, path=path))
                        r.abort()
                    elif path == "/api/v1/riders/directory":
                        params = parse_qs(u.query)
                        state["reads"].append(params)
                        if state["fail_next"]:
                            state["fail_next"] = False
                            r.fulfill(
                                status=503,
                                json={"detail": "synthetic read fault"},
                                headers=h,
                            )
                            return
                        assert params["search"] == [prefix] and params["limit"] == [
                            "50"
                        ]
                        second = "cursor" in params
                        items = [
                            dict(
                                id=str(uuid4()),
                                full_name=prefix + str(i),
                                status=None if second else "ACTIVO",
                                is_online=None if second else True,
                                account_active=None if second else True,
                                order_linked=False,
                                company_linked=False,
                                undated=second,
                            )
                            for i in range(1 if second else 50)
                        ]
                        r.fulfill(
                            json=dict(
                                version=1,
                                snapshot_scope="single_statement_per_page",
                                generated_at="2026-12-24T00:00:00Z",
                                filters=dict(
                                    status=None,
                                    online=None,
                                    account_active=None,
                                    search_applied=True,
                                ),
                                counts=dict(
                                    total=51,
                                    active=50,
                                    pending=0,
                                    inactive=0,
                                    busy=0,
                                    suspended=0,
                                    status_unknown=1,
                                    online=50,
                                    online_unknown=1,
                                    accounts_active=50,
                                    accounts_unknown=1,
                                    order_linked=0,
                                    company_linked=0,
                                    undated=1,
                                ),
                                limit=50,
                                items=items,
                                next_cursor=None if second else "cursor290",
                            ),
                            headers=h,
                        )
                    elif path.endswith(("/auth/me", "/users/me")):
                        r.fulfill(
                            json=dict(
                                id=actor,
                                role=role,
                                is_active=True,
                                email="directory@example.test",
                                first_name="Prueba",
                                last_name="Directorio",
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
                d = exercise(page, base, a.artifacts_dir, role, width, state, prefix)
                checks += d["checks"]
                screens += d["screenshots"]
                downloads += d["downloads"]
                c.close()
        b.close()
    assert (
        len(checks) == 36
        and len(screens) == 12
        and len(downloads) == 12
        and not errors
        and not writes
    )
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                downloads=downloads,
                page_errors=errors,
                business_writes=writes,
                synthetic_api=True,
            ),
            indent=2,
        )
        + "\n"
    )
    print("PASS36 rider directory browser checks,12captures,12private summaries")


if __name__ == "__main__":
    main()
