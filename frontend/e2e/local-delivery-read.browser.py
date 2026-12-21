"""Read actual delivery pages/details, without business writes or fixtures."""

import argparse, json, re, sys, time
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery, FINANCIAL_TABLES
from scripts.local_read_benchmark import verify_target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--artifacts-dir", required=True, type=Path)
    parser.add_argument("--wait-request-window", action="store_true")
    args = parser.parse_args()
    tool = Recovery()
    verify_target(tool)
    if args.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    protected = FINANCIAL_TABLES | {
        "riders",
        "shifts",
        "check_in_out",
        "notification_logs",
        "notification_preferences",
        "shift_creation_receipts",
        "order_creation_receipts",
        "zone_deletion_receipts",
    }
    before = {k: v for k, v in tool.source_tables().items() if k in protected}
    assert len(before) == 27
    accounts = json.loads(local_test.ACCOUNTS.read_text())
    base = "http://localhost:" + str(tool.source["web_port"])
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    checks = []
    reads = []
    errors = []
    rejected = []
    proofs = []
    order_proofs = []
    order_page_proofs = []
    operator_catalog_proofs = []

    def passed(t):
        checks.append(t)
        print("passed:", t, flush=True)

    def mobile(page, button, name):
        for width in (390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            page.wait_for_function(
                "document.querySelector('aside').getBoundingClientRect().right<=1"
            )
            button.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
            assert button.evaluate(
                "e=>{const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.x>=0&&r.right<=innerWidth+1&&(t===e||e.contains(t));}"
            )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            page.screenshot(
                path=str(args.artifacts_dir / (name + "-" + str(width) + ".png")),
                full_page=True,
                animations="disabled",
            )

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=args.chromium,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            for role, home, path in [
                ("OPERADOR", "/operator", "/operator/deliveries"),
                ("GERENTE", "/manager", "/manager/operations/deliveries"),
            ]:
                context = browser.new_context(
                    viewport={"width": 1440, "height": 1100},
                    timezone_id="Asia/Tokyo",
                    service_workers="block",
                )
                state = {}

                def guard(route):
                    q = route.request
                    p = urlparse(q.url)
                    api_path = p.path.removeprefix("/api/v1")
                    if p.path.startswith("/api/v1/"):
                        if q.method not in ("GET", "OPTIONS") and not (
                            q.method == "POST"
                            and api_path in ("/auth/login", "/auth/refresh")
                        ):
                            rejected.append(
                                {"role": role, "method": q.method, "path": api_path}
                            )
                            route.abort()
                            return
                        if q.method == "GET" and api_path == "/deliveries/page":
                            response = route.fetch(max_redirects=0, max_retries=0)
                            assert response.status == 200
                            data = response.json()
                            query = parse_qs(p.query)
                            assert (
                                data["offset"] == int(query["offset"][0])
                                and data["limit"] == int(query["limit"][0])
                                and isinstance(data["total"], int)
                                and data["total"] >= len(data["items"])
                                and data["items"]
                            )
                            state["page"] = data
                            reads.append(
                                {
                                    "role": role,
                                    "path": api_path,
                                    "status": 200,
                                    "total": data["total"],
                                    "offset": data["offset"],
                                    "limit": data["limit"],
                                }
                            )
                            route.fulfill(response=response)
                            return
                        if q.method == "GET" and role == "OPERADOR" and api_path == "/orders/page":
                            response = route.fetch(max_redirects=0, max_retries=0)
                            assert response.status == 200
                            data = response.json()
                            query = parse_qs(p.query)
                            assert data["limit"] == int(query["limit"][0])
                            assert data["offset"] == int(query["offset"][0])
                            assert len(data["items"]) == min(data["limit"], max(0, data["total"] - data["offset"]))
                            assert len({r["id"] for r in data["items"]}) == len(data["items"])
                            state["operator_catalog"] = data
                            state["operator_catalog_query"] = query
                            reads.append({"role": role, "path": api_path, "status": 200,
                                          "actual_operator_catalog": True, "offset": data["offset"], "limit": data["limit"]})
                            route.fulfill(response=response)
                            return
                        if (
                            q.method == "GET"
                            and role == "OPERADOR"
                            and re.fullmatch("/deliveries/[0-9a-f-]{36}", api_path)
                        ):
                            response = route.fetch(max_redirects=0, max_retries=0)
                            assert response.status == 200
                            data = response.json()
                            assert (
                                data["id"] == api_path.rsplit("/", 1)[1]
                                and data["order_id"] == state["selected"]["order_id"]
                            )
                            state["detail"] = data
                            reads.append(
                                {
                                    "role": role,
                                    "path": api_path,
                                    "status": 200,
                                    "identity_bound": True,
                                }
                            )
                            route.fulfill(response=response)
                            return
                        if (
                            q.method == "GET"
                            and role in ("OPERADOR", "GERENTE")
                            and api_path
                            == "/orders/"
                            + state.get("selected", {}).get("order_id", "")
                        ):
                            response = route.fetch(max_redirects=0, max_retries=0)
                            assert response.status == 200
                            data = response.json()
                            assert data["id"] == state["selected"]["order_id"]
                            if data.get("delivery"):
                                assert data["delivery"]["order_id"] == data["id"]
                            state["order"] = data
                            reads.append(
                                {
                                    "role": role,
                                    "path": api_path,
                                    "status": 200,
                                    "order_identity_bound": True,
                                }
                            )
                            route.fulfill(response=response)
                            return
                        route.continue_()
                        return
                    if p.netloc != urlparse(base).netloc:
                        route.abort()
                        return
                    route.continue_()

                context.route("**/*", guard)
                page = context.new_page()
                page.on("pageerror", lambda e: errors.append("browser_exception"))
                page.goto(base + "/login", wait_until="domcontentloaded")
                page.locator("input[type=email]").fill(accounts[role]["email"])
                page.locator("input[type=password]").fill(accounts[role]["password"])
                page.get_by_role(
                    "button", name=re.compile("Iniciar sesi", re.I)
                ).click()
                page.wait_for_url(base + home, timeout=30000)
                token = page.evaluate("localStorage.getItem('access_token')")
                api_base = (
                    "http://localhost:" + str(tool.source["api_port"]) + "/api/v1"
                )

                if role == "OPERADOR":
                    page.goto(base + "/operator/orders", wait_until="domcontentloaded")
                    catalog = page.get_by_role("region", name="Consulta confirmada", exact=True)
                    expect(catalog).to_contain_text("órdenes en la consulta")
                    catalog_data = state["operator_catalog"]
                    assert catalog_data["items"] and catalog_data["offset"] == 0
                    expect(page.get_by_role("article")).to_have_count(len(catalog_data["items"]))
                    selected_order = catalog_data["items"][0]
                    oid = selected_order["id"]
                    reference = selected_order.get("external_id") or oid[:8]
                    page.get_by_label("Búsqueda en el servidor", exact=True).fill(oid)
                    expect(catalog).to_contain_text("Búsqueda consultada: Sin búsqueda")
                    page.get_by_label("Estado en el servidor", exact=True).select_option(selected_order["status"])
                    page.get_by_role("button", name="Consultar filtros", exact=True).click()
                    expect(catalog).to_contain_text("1 orden en la consulta")
                    expect(page.get_by_role("article")).to_have_count(1)
                    assert state["operator_catalog_query"]["search"] == [oid]
                    assert state["operator_catalog_query"]["status"] == [selected_order["status"]]
                    assert state["operator_catalog"]["items"][0]["id"] == oid
                    passed("OPERADOR: actual orders catalog uses server pages and explicit search/status with identity-bound results")
                    mobile(page, page.get_by_role("button", name="Actualizar", exact=True), "operator-order-catalog")
                    passed("OPERADOR: actual orders catalog controls fit 320/390px without horizontal overflow")
                    state["selected"] = {"order_id": oid}
                    page.get_by_role("button", name="Ver detalle " + reference, exact=True).click()
                    page.wait_for_url(base + "/operator/orders/" + oid)
                    expect(page.get_by_role("region", name="Orden consultada", exact=True)).to_contain_text(oid)
                    assert state["order"]["id"] == oid
                    operator_catalog_proofs.append({"order_id": oid, "server_search_matches_id": True,
                                                   "server_status_matches": True, "detail_identity_bound": True,
                                                   "mobile_widths": [320,390]})
                    passed("OPERADOR: actual catalog navigation opens the verified server order without business writes")

                def order_page(offset=0, extra=""):
                    response = page.request.get(
                        api_base + "/orders/page?limit=2&offset=" + str(offset) + extra,
                        headers={"Authorization": "Bearer " + token},
                        max_redirects=0,
                    )
                    assert response.status == 200
                    data = response.json()
                    assert (
                        data["limit"] == 2
                        and data["offset"] == offset
                        and isinstance(data["total"], int)
                        and data["total"] >= 0
                    )
                    assert len(data["items"]) == min(2, max(0, data["total"] - offset))
                    for item in data["items"]:
                        if item.get("delivery"):
                            assert item["delivery"]["order_id"] == item["id"]
                        if item.get("pricing"):
                            assert item["currency"] == "USD" and isinstance(
                                item["pricing"]["total"], str
                            )
                    return data

                first = order_page()
                second = order_page(2)
                assert (
                    first["total"] == second["total"]
                    and first["items"]
                    and not (
                        set(r["id"] for r in first["items"])
                        & set(r["id"] for r in second["items"])
                    )
                )
                assert order_page() == first
                unassigned = order_page(extra="&unassigned=true")
                assert all(r["assigned_rider_id"] is None for r in unassigned["items"])
                beyond = order_page(first["total"] + 100)
                assert beyond["items"] == [] and beyond["total"] == first["total"]
                order_page_proofs.append(
                    {
                        "role": role,
                        "total": first["total"],
                        "page_size": 2,
                        "disjoint_pages": True,
                        "filtered_unassigned": True,
                        "empty_page_count_preserved": True,
                        "linked_order_identity": True,
                    }
                )
                passed(
                    role
                    + ": actual order server pages preserve total, stable repeat, identities, disjoint rows, assignment filters and out-of-range metadata without writes"
                )
                page.goto(base + path, wait_until="domcontentloaded")
                confirmed = page.get_by_role(
                    "region", name="Consulta de entregas confirmada", exact=True
                )
                expect(confirmed).to_be_visible()
                assert state.get("page")
                chosen = state["page"]["items"][0]
                row = page.get_by_role(
                    "row", name="Entrega " + chosen["id"], exact=True
                )
                expect(row).to_be_visible()
                link = row.get_by_role("link")
                expected = (
                    "/operator/deliveries/" + chosen["id"]
                    if role == "OPERADOR"
                    else "/manager/operations/orders/" + chosen["order_id"]
                )
                expect(link).to_have_attribute("href", expected)
                passed(
                    role
                    + ": real paged metadata and identity-bound destination match the authorized API"
                )
                mobile(
                    page,
                    page.get_by_role("button", name="Actualizar consulta", exact=True),
                    role.lower() + "-catalog",
                )
                passed(
                    role
                    + ": actual catalog refresh and page-local table stay within 320/390px"
                )
                if role == "OPERADOR":
                    state["selected"] = chosen
                    page.goto(base + expected, wait_until="domcontentloaded")
                    detail = page.get_by_role(
                        "region", name="Entrega consultada", exact=True
                    )
                    expect(detail).to_contain_text(chosen["id"])
                    expect(detail).to_contain_text(chosen["order_id"])
                    assert state["detail"]["id"] == chosen["id"]
                    button = page.get_by_role(
                        "button", name="Actualizar entrega", exact=True
                    )
                    mobile(page, button, "operator-detail")
                    button.click()
                    expect(button).to_be_enabled()
                    expect(detail).to_contain_text(chosen["id"])
                    proofs.append(
                        {
                            "role": role,
                            "delivery_id": chosen["id"],
                            "order_id": chosen["order_id"],
                            "detail_matches_page": True,
                        }
                    )
                    passed(
                        "OPERADOR: canonical detail and explicit refresh preserve delivery/order identities with real API and usable mobile controls"
                    )
                    page.goto(
                        base + "/operator/orders/" + chosen["order_id"],
                        wait_until="domcontentloaded",
                    )
                    order = page.get_by_role(
                        "region", name="Orden consultada", exact=True
                    )
                    expect(order).to_contain_text(chosen["order_id"])
                    linked = state["order"].get("delivery")
                    link = order.get_by_role(
                        "link", name="Ver entrega vinculada", exact=True
                    )
                    if linked:
                        expect(link).to_have_attribute(
                            "href", "/operator/deliveries/" + linked["id"]
                        )
                    else:
                        expect(link).to_have_count(0)
                    expect(
                        page.get_by_role("link", name="Ver Perfil", exact=True)
                    ).to_have_count(0)
                    passed(
                        "OPERADOR: actual order detail preserves linked delivery identity and has no missing profile navigation"
                    )
                    button = page.get_by_role(
                        "button", name="Actualizar orden", exact=True
                    )
                    mobile(page, button, "operator-order")
                    button.click()
                    expect(button).to_be_enabled()
                    expect(order).to_contain_text(chosen["order_id"])
                    order_proofs.append(
                        {
                            "order_id": chosen["order_id"],
                            "delivery_id": (
                                state["order"]["delivery"]["id"]
                                if state["order"].get("delivery")
                                else None
                            ),
                            "identity_bound": True,
                        }
                    )
                    passed(
                        "OPERADOR: order detail read and explicit refresh work at 320/390px without business writes"
                    )
                if role == "GERENTE":
                    state["selected"] = chosen
                    page.goto(
                        base + "/manager/operations/orders/" + chosen["order_id"],
                        wait_until="domcontentloaded",
                    )
                    order = page.get_by_role(
                        "region", name="Orden consultada", exact=True
                    )
                    expect(order).to_contain_text(chosen["order_id"])
                    expect(
                        page.get_by_role(
                            "region",
                            name="Gestión verificada de asignación",
                            exact=True,
                        )
                    ).to_be_visible()
                    price = page.get_by_role(
                        "region", name="Precio registrado de la orden", exact=True
                    )
                    expect(price).to_be_visible()
                    assert state["order"]["id"] == chosen["order_id"]
                    passed(
                        "GERENTE: private manager order detail and exact price read use the actual linked order without requiring a rider catalog write"
                    )
                    button = page.get_by_role(
                        "button", name="Actualizar orden", exact=True
                    )
                    expect(button).to_be_enabled()
                    mobile(page, button, "manager-order")
                    button.click()
                    expect(button).to_be_enabled()
                    expect(order).to_contain_text(chosen["order_id"])
                    order_proofs.append(
                        {
                            "order_id": chosen["order_id"],
                            "role": "GERENTE",
                            "identity_bound": True,
                        }
                    )
                    passed(
                        "GERENTE: manager read, financial sections and assignment controls fit 320/390px with no business mutation"
                    )
                context.close()
            browser.close()
    finally:
        after = {k: v for k, v in tool.source_tables().items() if k in protected}
        assert before == after, "Original protected delivery data changed"
    assert not rejected and not errors and len(proofs) == 1
    passed(
        "zero business writes or fixtures; all 27 original protected tables remain identical"
    )
    (args.artifacts_dir / "results.json").write_text(
        json.dumps(
            {
                "real_api": True,
                "verified_roles": ["OPERADOR", "GERENTE"],
                "device_timezone": "Asia/Tokyo",
                "checks": checks,
                "reads": reads,
                "detail_proofs": proofs,
                "order_proofs": order_proofs,
                "order_page_proofs": order_page_proofs,
                "operator_catalog_proofs": operator_catalog_proofs,
                "rejected_mutations": rejected,
                "page_errors": errors,
                "no_business_writes": True,
                "no_fixtures": True,
                "original_protected_data_unchanged": True,
                "protected_tables": sorted(before),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
