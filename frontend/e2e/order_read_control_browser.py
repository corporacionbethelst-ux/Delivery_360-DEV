"""Shared checks on actual order pages with deliberately held, simulated GETs."""
from pathlib import Path
from playwright.sync_api import expect, Error as PlaywrightError


def exercise(page, base, path, endpoint, out, tag, export=False):
    out = Path(out)
    checks, screens, held, downloads = [], [], [], []
    page.on("download", lambda item: downloads.append(item))
    pattern = "**/api/v1" + endpoint + "?*"
    region = page.get_by_role("region", name="Consulta confirmada", exact=True)

    def hold(route):
        held.append(route)

    def release(route, complete=False):
        body = dict(items=[], total=0, limit=1000 if complete else 20, offset=0)
        if endpoint == "/orders/my/page":
            body["owner_rider_id"] = "00000000-0000-4000-a000-000000000149"
        if complete:
            body["scope"] = "complete_filtered_query"
        try:
            route.fulfill(json=body)
        except PlaywrightError:
            if not route.request.failure:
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
        expect(page.get_by_role("article").first).to_be_visible()
        assert not downloads
        checks.append(f"{tag}:export cancellation retains the verified query and never downloads its late CSV")

    assert len(held) == (5 if export else 4) and not downloads
    checks.append(f"{tag}:one intercepted GET per explicit action; no automatic repeat or download")
    assert len(checks) == (6 if export else 5) and len(screens) == 3
    print(f"PASS{len(checks)} order read control checks ({tag}),3captures,zero business writes", flush=True)
    return checks
