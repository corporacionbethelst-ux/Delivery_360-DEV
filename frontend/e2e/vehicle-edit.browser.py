"""Actual vehicle editor with synthetic API, fixed fixtures and no real business writes."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3072")
    parser.add_argument("--chromium", required=True)
    parser.add_argument("--artifacts-dir", required=True, type=Path)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    checks, writes, reads, errors, rejected, screenshots = [], [], [], [], [], []
    vehicle_id = "123e4567-e89b-42d3-a456-426614174000"
    initial = dict(
        id=vehicle_id,
        edit_revision="a" * 64,
        plate="FLOTA-195",
        type="MOTO",
        model="Moto de pruebas",
        color="Azul",
        year=2026,
        status="ACTIVO",
        notes="Nota inicial",
        insurance_expiry=None,
        created_at="2026-01-01T00:00:00Z",
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        for width in (320, 390):
            for scenario in ("lost", "success", "malformed", "plate-conflict"):
                state = dict(row=dict(initial))
                context = browser.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    timezone_id="Asia/Tokyo",
                    reduced_motion="reduce",
                    service_workers="block",
                )
                context.set_default_timeout(15000)
                context.add_cookies(
                    [dict(name="auth-token", value="synthetic195", url=base)]
                )
                context.add_init_script(
                    "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic195');localStorage.setItem('refresh_token','synthetic-refresh195');"
                )
                context.route_web_socket("**/*", lambda socket: None)
                before_writes, before_reads = len(writes), len(reads)

                def intercept(route):
                    request = route.request
                    target = urlparse(request.url)
                    path = target.path
                    headers = {
                        "access-control-allow-origin": base,
                        "access-control-allow-headers": "authorization,content-type,if-match",
                        "access-control-allow-methods": "GET,PATCH,OPTIONS",
                    }
                    if request.method == "OPTIONS":
                        route.fulfill(status=204, headers=headers)
                    elif path == "/api/v1/vehicles/" + vehicle_id:
                        if request.method == "GET":
                            reads.append(
                                dict(
                                    width=width,
                                    scenario=scenario,
                                    method="GET",
                                    path=path,
                                )
                            )
                            route.fulfill(json=state["row"], headers=headers)
                        elif request.method == "PATCH":
                            payload = request.post_data_json
                            assert payload == dict(
                                plate="FLOTA-195",
                                type="MOTO",
                                model="Moto de pruebas",
                                color="Azul",
                                year=2026,
                                status="ACTIVO",
                                notes="Borrador 195",
                                insurance_expiry=None,
                            )
                            assert (
                                request.headers.get("if-match") == '"' + "a" * 64 + '"'
                            )
                            writes.append(
                                dict(
                                    width=width,
                                    scenario=scenario,
                                    method="PATCH",
                                    path=path,
                                    payload=payload,
                                    if_match=request.headers["if-match"],
                                )
                            )
                            if scenario == "plate-conflict":
                                route.fulfill(
                                    status=409,
                                    json=dict(
                                        detail=dict(
                                            code="VEHICLE_PLATE_CONFLICT",
                                            message="private remote diagnostic",
                                        )
                                    ),
                                    headers=headers,
                                )
                            else:
                                state["row"] = {
                                    **initial,
                                    **payload,
                                    "edit_revision": "b" * 64,
                                }
                                if scenario == "lost":
                                    route.abort("failed")
                                else:
                                    route.fulfill(
                                        json={
                                            **state["row"],
                                            **(
                                                {"id": "unrelated"}
                                                if scenario == "malformed"
                                                else {}
                                            ),
                                        },
                                        headers=headers,
                                    )
                        else:
                            rejected.append(dict(method=request.method, path=path))
                            route.abort()
                    elif (
                        path.endswith(("/auth/me", "/users/me"))
                        and request.method == "GET"
                    ):
                        route.fulfill(
                            json=dict(
                                id="11111111-1111-4111-8111-111111111111",
                                role="GERENTE",
                                is_active=True,
                                email="fleet@example.test",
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
                            rejected.append(dict(path=path, method=request.method))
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
                    base + "/manager/fleet/vehicles/" + vehicle_id,
                    wait_until="domcontentloaded",
                )
                expect(page.get_by_label("Modelo *", exact=True)).to_have_value(
                    "Moto de pruebas"
                )
                page.get_by_label("Notas Internas", exact=True).fill("Borrador 195")
                save = page.get_by_role("button", name="Guardar Cambios", exact=True)
                save.scroll_into_view_if_needed()

                def screenshot(name, modal=False):
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth"
                    ), "horizontal overflow"
                    if modal:
                        dialog = page.get_by_role("dialog")
                        # Measure the settled modal, not its existing entrance animation.
                        page.wait_for_function(
                            """() => { const d=document.querySelector('[role="dialog"]'); if(!d)return false; const r=d.getBoundingClientRect(); return Math.abs(r.x+r.width/2-innerWidth/2)<1 && Math.abs(r.y+r.height/2-innerHeight/2)<1; }""",
                            timeout=3000,
                        )
                        box = dialog.bounding_box()
                        assert (
                            box
                            and box["x"] >= 0
                            and box["y"] >= 0
                            and box["x"] + box["width"] <= width + 1
                            and box["y"] + box["height"] <= 845
                        )
                        assert (
                            abs(box["x"] + box["width"] / 2 - width / 2) < 3
                            and abs(box["y"] + box["height"] / 2 - 422) < 3
                        )
                        for button in dialog.get_by_role("button").all():
                            assert button.evaluate(
                                "el => {const r=el.getBoundingClientRect();const n=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return !!n && (n===el || el.contains(n));}"
                            )
                    filename = f"{name}-{width}.png"
                    page.screenshot(path=str(args.artifacts_dir / filename))
                    screenshots.append(filename)

                if scenario == "lost":
                    screenshot("editor")
                # Two same-tick attempts must still dispatch a single write.
                save.evaluate("button => { button.click(); button.click(); }")
                if scenario == "success":
                    expect(
                        page.get_by_text(
                            "Vehículo actualizado correctamente. El resultado fue confirmado; puedes volver al catálogo o consultar la ficha antes de preparar otra edición."
                        )
                    ).to_be_visible()
                    expect(save).to_be_disabled()
                    page.get_by_role(
                        "button", name="Volver al catálogo", exact=True
                    ).scroll_into_view_if_needed()
                    screenshot("success")
                    assert urlparse(page.url).path.endswith(
                        vehicle_id
                    ), "unexpected redirect"
                else:
                    dialog = page.get_by_role("dialog")
                    expect(dialog).to_be_visible()
                    expect(dialog).not_to_contain_text("private remote diagnostic")
                    if scenario == "plate-conflict":
                        expect(dialog).to_contain_text("La placa ya está registrada")
                        screenshot("rejected", modal=True)
                        dialog.get_by_role(
                            "button", name="Entendido", exact=True
                        ).click()
                        expect(save).to_be_enabled()
                    elif scenario == "lost":
                        expect(dialog).to_contain_text(
                            "Una lectura no identifica quién realizó un cambio"
                        )
                        screenshot("uncertain", modal=True)
                        dialog.get_by_role(
                            "button", name="Consultar ficha actual", exact=True
                        ).click()
                        expect(
                            page.get_by_label("Notas Internas", exact=True)
                        ).to_have_value("Borrador 195")
                        expect(save).to_be_enabled()
                        expect(page.get_by_text("Éxito", exact=True)).to_have_count(0)
                        page.get_by_label(
                            "Notas Internas", exact=True
                        ).scroll_into_view_if_needed()
                        screenshot("recovered")
                    else:
                        screenshot("malformed", modal=True)
                        dialog.get_by_role(
                            "button", name="Entendido", exact=True
                        ).click()
                        expect(save).to_be_disabled()
                        page.get_by_role(
                            "button", name="Revisar resultado del guardado", exact=True
                        ).click()
                        expect(page.get_by_role("dialog")).to_contain_text(
                            "No se repetirá el guardado"
                        )
                assert len(writes) - before_writes == 1
                assert len(reads) - before_reads == (2 if scenario == "lost" else 1)
                checks.append(
                    f"{width}: {scenario}; one conditional PATCH, validated record and explicit recovery"
                )
                context.close()
        browser.close()
    result = dict(
        actual_production_page=True,
        synthetic_api=True,
        real_business_mutations=False,
        mobile_widths=[320, 390],
        checks=checks,
        writes=writes,
        point_reads=reads,
        rejected_mutations=rejected,
        page_errors=errors,
        screenshots=screenshots,
        no_command_replay=True,
        observed_reads_do_not_attribute_commands=True,
        centered_modal_controls_verified=True,
    )
    (args.artifacts_dir / "results.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    assert (
        len(checks) == 8
        and len(writes) == 8
        and len(reads) == 10
        and len(screenshots) == 12
        and not rejected
        and not errors
    )
    print(
        "Vehicle edit:8 scenarios/8conditionalPATCH/10GET/12screenshots;mobilegeometry/singlewrite/recovery PASS"
    )


if __name__ == "__main__":
    main()
