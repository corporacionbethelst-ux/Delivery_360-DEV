"""Shared checks on actual order pages with deliberately held, simulated GETs."""
from pathlib import Path
from playwright.sync_api import expect, Error as PlaywrightError


def exercise(page, base, path, endpoint, out, tag, export=False):
    out = Path(out)
    checks, screens, held, downloads = [], [], [], []
    released = set()
    page.on("download", lambda item: downloads.append(item))
    pattern = "**/api/v1" + endpoint + "?*"
    region = page.get_by_role("region", name="Consulta confirmada", exact=True)

    def hold(route):
        held.append(route)

    def release(route, complete=False):
        # Exactly one harness reply attempt per held request. Chromium may have
        # already retired it after an explicit cancellation or the read deadline.
        assert route not in released, "The harness must not reply twice"
        released.add(route)
        body = dict(items=[], total=0, limit=1000 if complete else 20, offset=0)
        if endpoint == "/orders/my/page":
            body["owner_rider_id"] = "00000000-0000-4000-a000-000000000149"
        if complete:
            body["scope"] = "complete_filtered_query"
        try:
            route.fulfill(json=body)
        except PlaywrightError as error:
            # Playwright can report terminal handling before request.failure is
            # observable. Do not confuse that expected cancellation with a
            # second allowed response; unexpected transport errors still fail.
            already_retired = str(error) == "Route.fulfill: Route is already handled!"
            if not route.request.failure and not already_retired:
                raise

    def ready():
        expect(page.get_by_role("button", name="Actualizar", exact=True)).to_be_enabled()
        expect(page.get_by_role("button", name="Cancelar consulta", exact=True)).to_have_count(0)
        expect(page.get_by_role("article").first).to_be_visible()

    def start_hold():
        before = len(held)
        page.route(pattern, hold)
        page.get_by_role("button", name="Actualizar", exact=True).click()
        expect(page.get_by_role("button", name="Cancelar consulta", exact=True)).to_be_visible()
        for _ in range(100):
            if len(held) > before:
                break
            page.wait_for_timeout(25)
        assert len(held) == before + 1
        return held[-1]

    page.goto(base + path, wait_until="domcontentloaded")
    ready()
    for width in (320, 390):
        page.set_viewport_size(dict(width=width, height=844))
        before_rows = page.get_by_role("article").evaluate_all("els=>els.map(e=>e.getAttribute(\"aria-label\"))")
        request = start_hold()
        cancel = page.get_by_role("button", name="Cancelar consulta", exact=True)
        cancel.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
        assert cancel.evaluate("e=>{const r=e.getBoundingClientRect(),h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.height>=44&&r.left>=0&&r.right<=innerWidth+1&&(h===e||e.contains(h));}")
        name = f"order-read-pending-{tag}-{width}.png"
        page.screenshot(path=str(out / name), animations="disabled")
        screens.append(name)
        cancel.click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(page.get_by_role("button", name="Reintentar", exact=True)).to_be_enabled()
        assert page.get_by_role("article").evaluate_all("els=>els.map(e=>e.getAttribute(\"aria-label\"))") == before_rows
        page.unroute(pattern, hold)
        page.get_by_role("button", name="Reintentar", exact=True).click()
        ready()
        release(request)
        expect(page.get_by_role("article").first).to_be_visible()
        assert page.get_by_role("article").evaluate_all("els=>els.map(e=>e.getAttribute(\"aria-label\"))") == before_rows
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        checks.append(f"{tag}:{width}:cancel unlocks explicit recovery; late response cannot erase confirmed rows")

    page.set_viewport_size(dict(width=320, height=844))
    request = start_hold()
    modal = page.get_by_role("dialog", name="Revisa la consulta de órdenes", exact=True)
    expect(modal).to_contain_text("30 segundos", timeout=40000)
    assert len(held) == 3
    box = modal.bounding_box()
    assert box and abs(box["x"] + box["width"] / 2 - 160) < 2
    name = f"order-read-timeout-{tag}-320.png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    modal.get_by_role("button", name="Cerrar", exact=True).click()
    page.unroute(pattern, hold)
    page.get_by_role("button", name="Reintentar", exact=True).click()
    ready()
    release(request)
    checks.append(f"{tag}:30second deadline retires the held GET and requires explicit recovery")

    request = start_hold()
    page.unroute(pattern, hold)
    page.goto(base + path, wait_until="domcontentloaded")
    ready()
    # Navigation already closes the old intercepted route in Playwright.
    # Its transport signal is asserted separately by the hook unmount tests;
    # do not attempt to fulfill that closed route a second time.
    expect(page.get_by_role("article").first).to_be_visible()
    assert page.url == base + path
    checks.append(f"{tag}:leaving the mounted page retires its pending GET")

    if export:
        export_pattern = "**/api/v1/orders/export-snapshot*"
        page.route(export_pattern, hold)
        page.get_by_role("button", name="Exportar consulta", exact=True).click()
        expect(page.get_by_text("Preparando exportación de órdenes…", exact=True)).to_be_visible()
        for _ in range(100):
            if len(held) == 5:
                break
            page.wait_for_timeout(25)
        assert len(held) == 5
        page.get_by_role("button", name="Cancelar consulta", exact=True).click()
        expect(page.get_by_role("button", name="Exportar consulta", exact=True)).to_be_enabled()
        page.unroute(export_pattern, hold)
        release(held[-1], complete=True)
        page.wait_for_timeout(200)
        expect(page.get_by_role("article").first).to_be_visible()
        assert not downloads
        checks.append(f"{tag}:export cancellation retains the verified query and never downloads its late CSV")

    assert len(released) == (4 if export else 3)
    assert len(held) == (5 if export else 4) and not downloads
    checks.append(f"{tag}:one intercepted GET per explicit action; no automatic repeat or download")
    assert len(checks) == (6 if export else 5) and len(screens) == 3
    print(f"PASS{len(checks)} order read control checks ({tag}),3captures,zero business writes", flush=True)
    return checks


def exercise_wait(page, base, path, endpoint, out, tag, export=False):
    """Cross-origin XHR must read exposed hints; expiry never triggers another GET."""
    out = Path(out)
    checks, screens, calls, exports, downloads = [], [], [], [], []
    pattern = "**/api/v1" + endpoint + "?*"
    export_pattern = "**/api/v1/orders/export-snapshot*"
    state = dict(mode="pass", export_mode="pass")
    page.on("download", lambda item: downloads.append(item))

    def intercept(route, complete=False):
        request = route.request
        headers = {
            "access-control-allow-origin": base,
            "access-control-allow-headers": "authorization,content-type",
            "access-control-allow-methods": "GET,OPTIONS",
            "access-control-expose-headers": "Retry-After,Date",
        }
        if request.method == "OPTIONS":
            route.fulfill(status=204, headers=headers)
            return
        assert request.method == "GET"
        target = exports if complete else calls
        mode = state["export_mode" if complete else "mode"]
        target.append(mode)
        if mode == "pass":
            route.fallback()
            return
        headers["Retry-After"] = "5" if mode == "delta" else (
            "Fri, 01 Jan 2027 00:00:05 GMT" if mode == "date" else "PRIVATE_HINT")
        headers["Date"] = "Fri, 01 Jan 2027 00:00:00 GMT"
        route.fulfill(status=429 if mode == "delta" else 503,
                      json={"detail": "PRIVATE_WAIT_PAYLOAD"}, headers=headers)

    def page_intercept(route):
        intercept(route)

    def export_intercept(route):
        intercept(route, complete=True)

    def ready():
        expect(page.get_by_role("button", name="Actualizar", exact=True)).to_be_enabled()
        expect(page.get_by_role("article").first).to_be_visible()

    page.goto(base + path, wait_until="domcontentloaded")
    ready()
    page.route(pattern, page_intercept)
    if export:
        page.route(export_pattern, export_intercept)
    pause = page.get_by_role("region", name="Pausa de consulta de órdenes", exact=True)
    modal = page.get_by_role("dialog", name="Revisa la consulta de órdenes", exact=True)

    for mode, width in (("delta", 320), ("date", 390)):
        page.set_viewport_size(dict(width=width, height=844))
        state["mode"] = mode
        count = len(calls)
        before = page.get_by_role("article").evaluate_all("els=>els.map(e=>e.getAttribute('aria-label'))")
        page.get_by_role("button", name="Actualizar", exact=True).click()
        expect(modal).to_be_visible()
        expect(modal).not_to_contain_text("PRIVATE")
        modal.get_by_role("button", name="Cerrar", exact=True).click()
        expect(pause).to_be_visible()
        expect(pause).to_contain_text("no se repetirá automáticamente")
        expect(page.get_by_role("button", name="Reintentar", exact=True)).to_be_disabled()
        expect(page.get_by_role("button", name="Actualizar", exact=True)).to_be_disabled()
        expect(page.get_by_role("button", name="Cancelar consulta", exact=True)).to_have_count(0)
        assert page.get_by_role("article").evaluate_all("els=>els.map(e=>e.getAttribute('aria-label'))") == before
        assert len(calls) == count + 1
        pause.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        name = f"order-wait-{tag}-{mode}-{width}.png"
        page.screenshot(path=str(out / name), animations="disabled")
        screens.append(name)
        state["mode"] = "pass"
        expect(pause).to_have_count(0, timeout=8000)
        page.wait_for_timeout(200)
        assert len(calls) == count + 1
        expect(page.get_by_role("button", name="Reintentar", exact=True)).to_be_enabled()
        page.get_by_role("button", name="Reintentar", exact=True).click()
        ready()
        assert len(calls) == count + 2 and calls[-1] == "pass"
        checks.append(f"{tag}:{mode}:exposed hint pauses reads, keeps rows and requires explicit retry after expiry")

    state["mode"] = "invalid"
    count = len(calls)
    page.get_by_role("button", name="Actualizar", exact=True).click()
    expect(modal).to_be_visible()
    expect(modal).not_to_contain_text("PRIVATE")
    modal.get_by_role("button", name="Cerrar", exact=True).click()
    expect(pause).to_have_count(0)
    expect(page.get_by_role("button", name="Reintentar", exact=True)).to_be_enabled()
    state["mode"] = "pass"
    page.get_by_role("button", name="Reintentar", exact=True).click()
    ready()
    assert len(calls) == count + 2
    checks.append(f"{tag}:invalid503 hint stays private and never invents a wait or an automatic retry")

    if export:
        page.get_by_label("Buscar órdenes", exact=True).fill("CATALOG-1027")
        page.get_by_role("button", name="Consultar filtros", exact=True).click()
        ready()
        expect(page.get_by_role("article")).to_have_count(1)
        state["export_mode"] = "delta"
        page.get_by_role("button", name="Exportar consulta", exact=True).click()
        expect(modal).to_be_visible()
        modal.get_by_role("button", name="Cerrar", exact=True).click()
        expect(pause).to_be_visible()
        expect(page.get_by_role("button", name="Exportar consulta", exact=True)).to_be_disabled()
        expect(page.get_by_role("article")).to_have_count(1)
        assert len(exports) == 1 and not downloads
        name = f"order-wait-{tag}-export-390.png"
        page.screenshot(path=str(out / name), animations="disabled")
        screens.append(name)
        state["export_mode"] = "pass"
        expect(pause).to_have_count(0, timeout=8000)
        page.wait_for_timeout(200)
        assert len(exports) == 1 and not downloads
        with page.expect_download() as item:
            page.get_by_role("button", name="Exportar consulta", exact=True).click()
        item.value.save_as(out / "order-wait-explicit-export.csv")
        assert len(exports) == 2 and len(downloads) == 1
        checks.append(f"{tag}:export429 preserves its query, never downloads on expiry and completes only on explicit retry")

    page.unroute(pattern, page_intercept)
    if export:
        page.unroute(export_pattern, export_intercept)
    assert len(checks) == (4 if export else 3) and len(screens) == (3 if export else 2)
    print(f"PASS{len(checks)} order wait checks ({tag}),{len(screens)}captures,zero automatic retries", flush=True)
    return checks
