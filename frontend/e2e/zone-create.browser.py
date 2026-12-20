"""Zone creation, manual review and read-only access against a synthetic API."""

import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3072")
    parser.add_argument("--chromium", required=True)
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    checks, writes, reads, financial_reads, errors, rejected, screenshots = (
        [],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    seed_id = "123e4567-e89b-42d3-a456-426614174000"
    created_id = "123e4567-e89b-42d3-a456-426614174001"
    seed = dict(
        id=seed_id,
        name="Centro",
        metadata_revision="a" * 64,
        code="CTR",
        estimated_time_min=30,
        is_priority=False,
        is_active=True,
        color_hex="#6b7280",
        description=None,
        center_lat=None,
        center_lng=None,
        riders_count=0,
        active_orders_count=0,
        delivery_fee_base=0,
        cost_per_km=0,
        bonus_multiplier=1,
        created_at="2026-01-01T00:00:00Z",
    )

    def tariff(zone_id):
        return dict(
            version=1,
            scope="zone_usd_tariff",
            zone_id=zone_id,
            revision=0,
            currency=None,
            base_usd=None,
            per_km_usd=None,
            updated_at=None,
            updated_by=None,
            application="zone_configuration_only",
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        for width in (320, 390):
            for scenario in (
                "lost",
                "success-read-failure",
                "malformed",
                "rejected",
                "denied",
                "readonly",
                "bad-catalog",
            ):
                state = dict(rows=[dict(seed)], catalog_reads=0)
                context = browser.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                )
                context.set_default_timeout(15000)
                context.add_cookies(
                    [dict(name="auth-token", value="synthetic197", url=base)]
                )
                context.add_init_script(
                    "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic197');localStorage.setItem('refresh_token','synthetic-refresh197');"
                )
                context.route_web_socket("**/*", lambda socket: None)
                before_writes, before_reads = len(writes), len(reads)

                def intercept(route):
                    request = route.request
                    target = urlparse(request.url)
                    path = target.path.rstrip("/")
                    headers = {
                        "access-control-allow-origin": base,
                        "access-control-allow-headers": "authorization,content-type",
                        "access-control-allow-methods": "GET,POST,OPTIONS",
                    }
                    if request.method == "OPTIONS":
                        route.fulfill(status=204, headers=headers)
                    elif path == "/api/v1/zones":
                        if request.method == "GET":
                            reads.append(
                                dict(
                                    width=width,
                                    scenario=scenario,
                                    method="GET",
                                    path=path,
                                )
                            )
                            state["catalog_reads"] += 1
                            assert parse_qs(target.query) == {
                                "limit": ["100"],
                                "page": ["1"],
                            }
                            if (
                                scenario == "success-read-failure"
                                and state["catalog_reads"] > 1
                            ):
                                route.fulfill(
                                    status=500,
                                    json=dict(detail="private catalog diagnostic"),
                                    headers=headers,
                                )
                            elif scenario == "bad-catalog":
                                route.fulfill(
                                    json=(
                                        [{**seed, "name": None}]
                                        if state["catalog_reads"] == 1
                                        else []
                                    ),
                                    headers=headers,
                                )
                            else:
                                route.fulfill(json=state["rows"], headers=headers)
                        elif request.method == "POST":
                            data = request.post_data_json
                            assert data == dict(
                                name="Zona 197",
                                code="ZONA X",
                                estimated_time_min=45,
                                is_priority=True,
                                is_active=True,
                                color_hex="#a855f7",
                            )
                            writes.append(
                                dict(
                                    width=width,
                                    scenario=scenario,
                                    method="POST",
                                    path=path,
                                    payload=data,
                                )
                            )
                            record = {**seed, **data, "id": created_id}
                            if scenario in ("rejected", "denied"):
                                route.fulfill(
                                    status=400 if scenario == "rejected" else 403,
                                    json=dict(detail="private remote diagnostic"),
                                    headers=headers,
                                )
                            else:
                                state["rows"] = [seed, record]
                                if scenario == "lost":
                                    route.abort("failed")
                                else:
                                    route.fulfill(
                                        status=201,
                                        json={
                                            **record,
                                            **(
                                                {"code": "UNRELATED"}
                                                if scenario == "malformed"
                                                else {}
                                            ),
                                        },
                                        headers=headers,
                                    )
                        else:
                            rejected.append(dict(method=request.method, path=path))
                            route.abort()
                    elif path == "/api/v1/zones/" + seed_id and request.method == "GET":
                        reads.append(
                            dict(
                                width=width, scenario=scenario, method="GET", path=path
                            )
                        )
                        route.fulfill(json=seed, headers=headers)
                    elif (
                        path == "/api/v1/zones/tariffs/exact"
                        and request.method == "GET"
                    ):
                        ids = parse_qs(target.query)["zone_ids"]
                        route.fulfill(
                            json=dict(
                                version=1,
                                scope="zone_usd_tariffs",
                                items=[tariff(zone_id) for zone_id in ids],
                            ),
                            headers=headers,
                        )
                    elif (
                        path == "/api/v1/zones/" + seed_id + "/tariff/exact"
                        and request.method == "GET"
                    ):
                        financial_reads.append(
                            dict(width=width, scenario=scenario, path=path)
                        )
                        route.fulfill(json=tariff(seed_id), headers=headers)
                    elif (
                        path == "/api/v1/zones/" + seed_id + "/bonus-factor/exact"
                        and request.method == "GET"
                    ):
                        financial_reads.append(
                            dict(width=width, scenario=scenario, path=path)
                        )
                        route.fulfill(
                            json=dict(
                                version=1,
                                scope="zone_bonus_factor",
                                zone_id=seed_id,
                                revision=0,
                                factor=None,
                                legacy_factor="1.0",
                                unit="dimensionless",
                                updated_at=None,
                                updated_by=None,
                                application="prospective_delivery_bonus",
                            ),
                            headers=headers,
                        )
                    elif (
                        path.endswith(("/auth/me", "/users/me"))
                        and request.method == "GET"
                    ):
                        route.fulfill(
                            json=dict(
                                id="11111111-1111-4111-8111-111111111111",
                                role=(
                                    "OPERADOR" if scenario == "readonly" else "GERENTE"
                                ),
                                is_active=True,
                                email="zones@example.test",
                                first_name="Prueba",
                                last_name="Local",
                            ),
                            headers=headers,
                        )
                    elif (
                        path.startswith("/api/v1/")
                        or target.netloc != urlparse(base).netloc
                    ):
                        if request.method != "GET":
                            rejected.append(dict(method=request.method, path=path))
                            route.abort()
                        else:
                            route.fulfill(
                                json=(
                                    []
                                    if "alerts" in path
                                    else dict(items=[], unread_count=0)
                                ),
                                headers=headers,
                            )
                    else:
                        route.continue_()

                context.route("**/*", intercept)
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base + "/manager/fleet/zones", wait_until="domcontentloaded")

                def screenshot(name, modal=False):
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth"
                    ), "horizontal overflow"
                    if modal:
                        page.wait_for_function(
                            """() => {const d=document.querySelector('[role="dialog"]');if(!d)return false;const r=d.getBoundingClientRect();return Math.abs(r.x+r.width/2-innerWidth/2)<1 && Math.abs(r.y+r.height/2-innerHeight/2)<1;}""",
                            timeout=3000,
                        )
                        dialog = page.get_by_role("dialog")
                        box = dialog.bounding_box()
                        assert (
                            box
                            and box["x"] >= 0
                            and box["y"] >= 0
                            and box["x"] + box["width"] <= width + 1
                            and box["y"] + box["height"] <= 845
                        )
                        for button in dialog.locator(
                            "[data-zone-create-actions] button"
                        ).all():
                            assert button.evaluate(
                                "el => {const r=el.getBoundingClientRect();const n=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return !!n && (n===el || el.contains(n));}"
                            )
                    filename = f"zone-create-{name}-{width}.png"
                    page.screenshot(
                        path=str(args.artifacts_dir / filename), animations="disabled"
                    )
                    screenshots.append(filename)

                if scenario == "bad-catalog":
                    expect(
                        page.get_by_text("Consulta no confirmada", exact=True)
                    ).to_be_visible()
                    expect(
                        page.get_by_text("No se encontraron zonas", exact=True)
                    ).to_have_count(0)
                    screenshot("catalog-rejected")
                    page.get_by_role("button", name="Reintentar", exact=True).click()
                    expect(
                        page.get_by_text("No se encontraron zonas", exact=True)
                    ).to_be_visible()
                    assert (
                        len(writes) == before_writes and len(reads) - before_reads == 2
                    )
                else:
                    expect(
                        page.get_by_role("article", name="Zona Centro", exact=True)
                    ).to_be_visible()
                    if scenario == "readonly":
                        expect(
                            page.get_by_role("button", name="Nueva Zona", exact=True)
                        ).to_have_count(0)
                        expect(
                            page.get_by_role(
                                "button", name="Eliminar zona Centro", exact=True
                            )
                        ).to_have_count(0)
                        page.get_by_role("button", name="Consultar", exact=True).click()
                        expect(
                            page.get_by_role(
                                "heading", name="Consultar Zona: Centro", exact=True
                            )
                        ).to_be_visible()
                        expect(
                            page.get_by_label("Nombre de la Zona *", exact=True)
                        ).to_be_disabled()
                        expect(
                            page.get_by_role(
                                "button", name="Guardar Cambios", exact=True
                            )
                        ).to_have_count(0)
                        expect(
                            page.get_by_role("button", name="Eliminar Zona", exact=True)
                        ).to_have_count(0)
                        for name in [
                            "Consultar tarifas actuales",
                            "Consultar factor actual",
                        ]:
                            button = page.get_by_role("button", name=name, exact=True)
                            expect(button).to_be_enabled()
                            button.click()
                        screenshot("operator-readonly")
                        assert (
                            len(writes) == before_writes
                            and len(reads) - before_reads == 2
                        )
                    else:
                        page.get_by_role(
                            "button", name="Nueva Zona", exact=True
                        ).click()
                        dialog = page.get_by_role("dialog")
                        dialog.get_by_label("Nombre *", exact=True).fill(" Zona 197 ")
                        dialog.get_by_label("Código *", exact=True).fill(" zona x ")
                        dialog.get_by_label(
                            "Tiempo estimado (minutos)", exact=True
                        ).fill("45")
                        dialog.get_by_label("Zona Prioritaria", exact=True).click()
                        dialog.get_by_role(
                            "button", name="Color Violeta", exact=True
                        ).click()
                        expect(
                            dialog.get_by_label("Tarifa Base", exact=True)
                        ).to_have_count(0)
                        if scenario == "lost":
                            screenshot("form", modal=True)
                        dialog.get_by_role(
                            "button", name="Crear Zona", exact=True
                        ).evaluate("button => {button.click();button.click();}")
                        if scenario == "success-read-failure":
                            expect(
                                dialog.get_by_role(
                                    "heading", name="Zona registrada", exact=True
                                )
                            ).to_be_visible()
                            assert (
                                state["catalog_reads"] == 1
                            ), "creation must not automatically reload"
                            dialog.get_by_role(
                                "button", name="Actualizar catálogo", exact=True
                            ).click()
                            expect(
                                dialog.get_by_text(
                                    "No se pudo actualizar el catálogo. El registro continúa confirmado; puedes volver a consultar sin repetirlo.",
                                    exact=True,
                                )
                            ).to_be_visible()
                            expect(
                                dialog.get_by_role(
                                    "heading", name="Zona registrada", exact=True
                                )
                            ).to_be_visible()
                            expect(
                                dialog.get_by_role(
                                    "button", name="Crear Zona", exact=True
                                )
                            ).to_have_count(0)
                            screenshot("confirmed-read-failure", modal=True)
                            assert len(reads) - before_reads == 2
                        elif scenario in ("lost", "malformed"):
                            expect(
                                dialog.get_by_role(
                                    "heading",
                                    name="Revisar resultado del registro",
                                    exact=True,
                                )
                            ).to_be_visible()
                            expect(dialog).to_contain_text("ZONA X")
                            expect(
                                dialog.get_by_role(
                                    "button", name="Crear Zona", exact=True
                                )
                            ).to_have_count(0)
                            screenshot(scenario, modal=True)
                            dialog.get_by_role(
                                "button",
                                name="Revisar catálogo manualmente",
                                exact=True,
                            ).click()
                            if scenario == "lost":
                                page.get_by_role(
                                    "button", name="Actualizar", exact=True
                                ).click()
                                expect(
                                    page.get_by_role(
                                        "article", name="Zona Zona 197", exact=True
                                    )
                                ).to_be_visible()
                            page.get_by_role(
                                "button", name="Revisar alta pendiente", exact=True
                            ).click()
                            expect(page.get_by_role("dialog")).to_contain_text(
                                "Encontrarlo no confirma quién lo creó"
                            )
                            expect(
                                page.get_by_text(
                                    "Zona registrada correctamente.", exact=True
                                )
                            ).to_have_count(0)
                            assert len(reads) - before_reads == (
                                2 if scenario == "lost" else 1
                            )
                        elif scenario == "rejected":
                            expect(dialog.get_by_role("alert")).to_contain_text(
                                "El código puede estar registrado"
                            )
                            assert dialog.get_by_role("alert").evaluate(
                                "el => {const r=el.getBoundingClientRect(),p=el.parentElement.getBoundingClientRect();return r.top>=p.top && r.bottom<=p.bottom;}"
                            ), "rejection must remain in the visible scroll area"
                            expect(
                                dialog.get_by_label("Código *", exact=True)
                            ).to_have_value("ZONA X")
                            expect(
                                dialog.get_by_role(
                                    "button", name="Crear Zona", exact=True
                                )
                            ).to_be_enabled()
                            screenshot("validation-rejected", modal=True)
                            assert len(reads) - before_reads == 1
                        else:
                            expect(
                                dialog.get_by_role(
                                    "heading", name="Revisar acceso", exact=True
                                )
                            ).to_be_visible()
                            expect(
                                dialog.get_by_label("Nombre *", exact=True)
                            ).to_have_count(0)
                            expect(dialog).not_to_contain_text("ZONA X")
                            screenshot("access-denied", modal=True)
                            assert len(reads) - before_reads == 1
                        expect(page.get_by_role("dialog")).not_to_contain_text(
                            "private"
                        )
                        assert len(writes) - before_writes == 1
                checks.append(
                    f"{width}: {scenario}; bounded operational writes, independent reads and private recovery"
                )
                context.close()
        browser.close()
    assert (
        len(checks) == 14
        and len(writes) == 10
        and len(reads) == 22
        and len(screenshots) == 16
    )
    assert not errors and not rejected
    report = dict(
        checks=checks,
        writes=writes,
        reads=reads,
        financial_reads=financial_reads,
        page_errors=errors,
        rejected_writes=rejected,
        screenshots=screenshots,
        synthetic_api=True,
        real_business_writes=0,
    )
    (args.artifacts_dir / "results.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    print(
        "PASS: 14 zone scenarios, 10 synthetic POST, 22 explicit operational GET, 16 screenshots; no financial writes"
    )


if __name__ == "__main__":
    main()
