"""Operational zone edits and deletions using only intercepted synthetic APIs."""

import argparse
import json
from pathlib import Path
from uuid import UUID
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright, expect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3072")
    parser.add_argument("--chromium", required=True)
    parser.add_argument("--artifacts-dir", type=Path, required=True)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    ident = "123e4567-e89b-42d3-a456-426614174000"
    other = "123e4567-e89b-42d3-a456-426614174002"
    seed = dict(
        id=ident,
        name="Centro",
        metadata_revision="a" * 64,
        code="CTR",
        description=None,
        estimated_time_min=30,
        is_active=True,
        is_priority=False,
        color_hex="#6b7280",
        center_lat=None,
        center_lng=None,
        riders_count=0,
        active_orders_count=0,
        delivery_fee_base=0,
        cost_per_km=0,
        bonus_multiplier=1,
        created_at="2026-01-01T00:00:00Z",
    )
    payload = dict(
        name="Centro 198",
        code="Z 198",
        description="nueva nota",
        estimated_time_min=45,
        is_active=False,
        is_priority=True,
        color_hex="#a855f7",
        center_lat=0,
        center_lng=None,
    )
    checks, writes, reads, errors, rejected, screenshots = [], [], [], [], [], []
    cases = (
        "update-lost",
        "update-success-read-failure",
        "update-mismatch",
        "update-rejected",
        "update-denied",
        "delete-detail-lost-404",
        "delete-detail-success",
        "delete-catalog-success-read-failure",
        "delete-catalog-lost-found",
        "read-invalid",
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
            for scenario in cases:
                state = dict(
                    record=dict(seed), detail_reads=0, catalog_reads=0, deleted=False
                )
                before_writes, before_reads = len(writes), len(reads)
                catalog = "catalog" in scenario
                context = browser.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                )
                context.set_default_timeout(15000)
                context.add_cookies(
                    [dict(name="auth-token", value="synthetic198", url=base)]
                )
                context.add_init_script(
                    "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic198');localStorage.setItem('refresh_token','refresh198');"
                )
                context.route_web_socket("**/*", lambda socket: None)

                def intercept(route):
                    request = route.request
                    target = urlparse(request.url)
                    path = target.path.rstrip("/")
                    headers = {
                        "access-control-allow-origin": base,
                        "access-control-allow-headers": "authorization,content-type",
                        "access-control-allow-methods": "GET,PATCH,POST,DELETE,OPTIONS",
                    }
                    if request.method == "OPTIONS":
                        route.fulfill(status=204, headers=headers)
                    elif path == "/api/v1/zones" and request.method == "GET":
                        assert parse_qs(target.query) == {
                            "limit": ["100"],
                            "page": ["1"],
                        }
                        reads.append(
                            dict(
                                width=width, scenario=scenario, path=path, method="GET"
                            )
                        )
                        state["catalog_reads"] += 1
                        if (
                            scenario == "delete-catalog-success-read-failure"
                            and state["catalog_reads"] > 1
                        ):
                            route.fulfill(
                                status=503,
                                json=dict(detail="private catalog diagnostic"),
                                headers=headers,
                            )
                        else:
                            route.fulfill(
                                json=[
                                    state["record"],
                                    {
                                        **seed,
                                        "id": other,
                                        "name": "Norte",
                                        "code": "NOR",
                                    },
                                ],
                                headers=headers,
                            )
                    elif path in ("/api/v1/zones/" + ident, "/api/v1/zones/" + ident + "/metadata") or path.startswith("/api/v1/zones/" + ident + "/deletion-requests/"):
                        if request.method == "GET":
                            reads.append(
                                dict(
                                    width=width,
                                    scenario=scenario,
                                    path=path,
                                    method="GET",
                                )
                            )
                            state["detail_reads"] += 1
                            if state["deleted"]:
                                route.fulfill(
                                    status=404,
                                    json=dict(detail="private missing record"),
                                    headers=headers,
                                )
                            elif (
                                scenario == "update-success-read-failure"
                                and state["detail_reads"] > 1
                            ):
                                route.fulfill(
                                    status=500,
                                    json=dict(detail="private read failure"),
                                    headers=headers,
                                )
                            else:
                                route.fulfill(
                                    json={
                                        **state["record"],
                                        **(
                                            {"id": other}
                                            if scenario == "read-invalid"
                                            and state["detail_reads"] == 1
                                            else {}
                                        ),
                                    },
                                    headers=headers,
                                )
                        elif request.method == "PATCH":
                            assert path.endswith("/metadata") and request.headers.get("if-match") == '"' + "a" * 64 + '"'
                            data = request.post_data_json
                            assert data == payload, (data, payload)
                            writes.append(
                                dict(
                                    width=width,
                                    scenario=scenario,
                                    path=path,
                                    method="PATCH",
                                    payload=data,
                                )
                            )
                            if scenario in ("update-rejected", "update-denied"):
                                route.fulfill(
                                    status=(
                                        400 if scenario == "update-rejected" else 403
                                    ),
                                    json=dict(detail="private mutation diagnostic"),
                                    headers=headers,
                                )
                            else:
                                state["record"] = {**seed, **data}
                                if scenario == "update-lost":
                                    state["record"]["name"] = "Observado después"
                                    route.abort("failed")
                                else:
                                    route.fulfill(
                                        json={
                                            **state["record"],
                                            **(
                                                {"code": "UNRELATED"}
                                                if scenario == "update-mismatch"
                                                else {}
                                            ),
                                        },
                                        headers=headers,
                                    )
                        elif request.method == "POST":
                            key = path.rsplit("/", 1)[1]
                            assert str(UUID(key)) == key and UUID(key).version == 4
                            assert path == "/api/v1/zones/" + ident + "/deletion-requests/" + key and request.headers.get("if-match") == '"' + "a" * 64 + '"'
                            assert request.post_data is None
                            writes.append(
                                dict(
                                    width=width,
                                    scenario=scenario,
                                    path=path,
                                    method="POST",
                                )
                            )
                            state["deleted"] = scenario != "delete-catalog-lost-found"
                            if "lost" in scenario:
                                route.abort("failed")
                            else:
                                route.fulfill(
                                    json=dict(version=1, request_key=key, actor_id="11111111-1111-4111-8111-111111111111", zone_id=ident, metadata_revision="a" * 64, created_at="2026-12-21T00:00:00Z", result=dict(id=ident, message="Zona eliminada exitosamente", metadata_revision="a" * 64)),
                                    headers=headers,
                                )
                        else:
                            rejected.append(dict(method=request.method, path=path))
                            route.abort()
                    elif (
                        path == "/api/v1/zones/tariffs/exact"
                        and request.method == "GET"
                    ):
                        route.fulfill(
                            json=dict(
                                version=1,
                                scope="zone_usd_tariffs",
                                items=[
                                    tariff(v)
                                    for v in parse_qs(target.query)["zone_ids"]
                                ],
                            ),
                            headers=headers,
                        )
                    elif (
                        path == "/api/v1/zones/" + ident + "/tariff/exact"
                        and request.method == "GET"
                    ):
                        route.fulfill(json=tariff(ident), headers=headers)
                    elif (
                        path == "/api/v1/zones/" + ident + "/bonus-factor/exact"
                        and request.method == "GET"
                    ):
                        route.fulfill(
                            json=dict(
                                version=1,
                                scope="zone_bonus_factor",
                                zone_id=ident,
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
                        path.endswith(("/users/me", "/auth/me"))
                        and request.method == "GET"
                    ):
                        route.fulfill(
                            json=dict(
                                id="11111111-1111-4111-8111-111111111111",
                                role="GERENTE",
                                is_active=True,
                                email="zone198@example.test",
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
                page.goto(
                    base + "/manager/fleet/zones" + ("" if catalog else "/" + ident),
                    wait_until="domcontentloaded",
                )

                def capture(label, modal=True):
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth"
                    )
                    if modal:
                        page.wait_for_function(
                            """() => {const d=document.querySelector('[role="dialog"]');if(!d)return false;const r=d.getBoundingClientRect();return Math.abs(r.x+r.width/2-innerWidth/2)<1&&Math.abs(r.y+r.height/2-innerHeight/2)<1;}""",
                            timeout=3000,
                        )
                        dialog = page.get_by_role("dialog")
                        rect = dialog.bounding_box()
                        assert (
                            rect
                            and rect["x"] >= 0
                            and rect["y"] >= 0
                            and rect["x"] + rect["width"] <= width + 1
                            and rect["y"] + rect["height"] <= 845
                        )
                        expect(dialog).not_to_contain_text("private")
                        for button in dialog.locator(
                            "[data-zone-mutation-actions] button"
                        ).all():
                            assert button.evaluate(
                                "el=>{const r=el.getBoundingClientRect(),n=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return !!n&&(n===el||el.contains(n));}"
                            )
                    filename = f"zone-mutation-{label}-{width}.png"
                    page.screenshot(
                        path=str(args.artifacts_dir / filename), animations="disabled"
                    )
                    screenshots.append(filename)

                if scenario == "read-invalid":
                    expect(page.get_by_role("dialog")).to_contain_text(
                        "No se pudo cargar una ficha válida de zona"
                    )
                    expect(
                        page.get_by_role("button", name="Guardar Cambios", exact=True)
                    ).to_have_count(0)
                    capture(scenario)
                    page.get_by_role("button", name="Entendido", exact=True).click()
                    page.get_by_role(
                        "button", name="Recargar ficha", exact=True
                    ).click()
                    expect(
                        page.get_by_label("Nombre de la Zona *", exact=True)
                    ).to_have_value("Centro")
                    assert (
                        len(writes) == before_writes and len(reads) - before_reads == 2
                    )
                else:
                    if catalog:
                        expect(
                            page.get_by_role("article", name="Zona Centro", exact=True)
                        ).to_be_visible()
                    else:
                        expect(
                            page.get_by_label("Nombre de la Zona *", exact=True)
                        ).to_have_value("Centro")
                    if scenario.startswith("update"):
                        for name, value in [
                            ("Nombre de la Zona *", " Centro 198 "),
                            ("Código Corto *", " z 198 "),
                            ("Descripción Operativa", " nueva nota "),
                            ("Tiempo Est. (min)", "45"),
                            ("Color Identificativo", "#a855f7"),
                            ("Latitud", "0"),
                        ]:
                            page.get_by_label(name, exact=True).fill(value)
                        page.get_by_label("Zona Activa", exact=True).click()
                        page.get_by_label("Prioritaria", exact=True).click()
                        if scenario == "update-lost":
                            capture("edit-form", modal=False)
                        page.get_by_role(
                            "button", name="Guardar Cambios", exact=True
                        ).evaluate("b=>{b.click();b.click();}")
                    else:
                        page.get_by_role(
                            "button",
                            name="Eliminar zona Centro" if catalog else "Eliminar Zona",
                            exact=True,
                        ).click()
                        page.get_by_role(
                            "button",
                            name="Sí, eliminar" if catalog else "Sí, eliminar zona",
                            exact=True,
                        ).evaluate("b=>{b.click();b.click();}")
                    dialog = page.get_by_role("dialog")
                    if "lost" in scenario or scenario == "update-mismatch":
                        expect(
                            dialog.get_by_role(
                                "heading",
                                name="Revisar resultado pendiente",
                                exact=True,
                            )
                        ).to_be_visible()
                        expect(dialog).to_contain_text(ident)
                        dialog.get_by_role(
                            "button", name="Entendido", exact=True
                        ).click()
                        if catalog:
                            expect(
                                page.get_by_role(
                                    "button", name="Nueva Zona", exact=True
                                )
                            ).to_be_disabled()
                            expect(
                                page.get_by_role(
                                    "button", name="Eliminar zona Norte", exact=True
                                )
                            ).to_be_disabled()
                        else:
                            expect(
                                page.get_by_role(
                                    "button", name="Guardar Cambios", exact=True
                                )
                            ).to_be_disabled()
                        page.get_by_role(
                            "button",
                            name=(
                                "Revisar eliminación pendiente"
                                if catalog
                                else "Revisar operación de zona"
                            ),
                            exact=True,
                        ).click()
                        if "lost" in scenario:
                            dialog.get_by_role(
                                "button", name="Consultar ficha actual", exact=True
                            ).click()
                            expect(dialog).to_contain_text(
                                "La ficha no está disponible en esta consulta"
                                if "404" in scenario
                                else "Ficha consultada. Lo observado no demuestra"
                            )
                        expect(dialog).not_to_contain_text("correctamente.")
                        expect(
                            dialog.get_by_role(
                                "button", name="Sí, eliminar zona", exact=True
                            )
                        ).to_have_count(0)
                    elif "success" in scenario:
                        expect(
                            dialog.get_by_role(
                                "heading", name="Resultado confirmado", exact=True
                            )
                        ).to_be_visible()
                        assert (
                            len(reads) - before_reads == 1
                        ), "acknowledgement must not trigger a business GET"
                        if "read-failure" in scenario:
                            dialog.get_by_role(
                                "button",
                                name=(
                                    "Actualizar catálogo"
                                    if catalog
                                    else "Cargar ficha para otra edición"
                                ),
                                exact=True,
                            ).click()
                            expect(dialog).to_contain_text(
                                "La eliminación sigue confirmada"
                                if catalog
                                else "El resultado anterior sigue confirmado"
                            )
                            expect(
                                dialog.get_by_role(
                                    "heading", name="Resultado confirmado", exact=True
                                )
                            ).to_be_visible()
                    elif scenario == "update-rejected":
                        expect(dialog).to_contain_text(
                            "Revisa los datos de la zona; el código"
                        )
                        capture(scenario)
                        dialog.get_by_role(
                            "button", name="Entendido", exact=True
                        ).click()
                        expect(
                            page.get_by_role(
                                "button", name="Guardar Cambios", exact=True
                            )
                        ).to_be_enabled()
                    else:
                        expect(
                            dialog.get_by_role(
                                "heading", name="Revisar acceso", exact=True
                            )
                        ).to_be_visible()
                        expect(
                            page.get_by_label("Nombre de la Zona *", exact=True)
                        ).to_have_value("")
                    if scenario != "update-rejected":
                        capture(scenario)
                    assert len(writes) - before_writes == 1
                checks.append(
                    f"{width}: {scenario}; validated receipt, private modal and no mutation replay"
                )
                context.close()
        browser.close()
    assert (
        len(checks) == 20
        and len(writes) == 18
        and len(reads) == 32
        and len(screenshots) == 22
    )
    assert not errors and not rejected
    report = dict(
        checks=checks,
        writes=writes,
        reads=reads,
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
        "PASS: 20 zone mutation scenarios, 10 PATCH, 8 keyed deletion POST, 32 operational GET, 22 screenshots; no financial writes"
    )


if __name__ == "__main__":
    main()
