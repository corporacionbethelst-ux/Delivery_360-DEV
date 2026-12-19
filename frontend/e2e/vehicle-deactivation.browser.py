"""Production vehicle recovery UI; synthetic API only, never business mutations."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3072")
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--artifacts-dir", required=True, type=Path)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)
    checks, writes, reads, rejected, errors, images = [], [], [], [], [], []
    vehicle_id = "123e4567-e89b-42d3-a456-426614174000"
    row = dict(
        id=vehicle_id,
        edit_revision="a" * 64,
        plate="FLOTA-193",
        type="MOTO",
        model="Moto de pruebas",
        color="Azul",
        year=2026,
        status="ACTIVO",
        created_at="2026-01-01T00:00:00Z",
    )

    def passed(name):
        checks.append(name)
        print("passed:", name, flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        for width in (320, 390):
            for scenario in ("lost", "success", "malformed", "stale-catalog"):
                state = dict(status="ACTIVO", revision="a" * 64, detail_reads=0)
                context = browser.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                )
                context.set_default_timeout(15000)
                context.add_cookies(
                    [dict(name="auth-token", value="synthetic193", url=base)]
                )
                context.add_init_script(
                    "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic193');localStorage.setItem('refresh_token','synthetic-refresh193');"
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
                    elif (
                        path == "/api/v1/vehicles/" + vehicle_id
                        and request.method == "PATCH"
                    ):
                        assert (
                            request.post_data_json == {"status": "BAJA"}
                            and request.headers.get("if-match") == '"' + "a" * 64 + '"'
                        )
                        writes.append(
                            dict(
                                width=width,
                                scenario=scenario,
                                method="PATCH",
                                path=path,
                                payload=request.post_data_json,
                                if_match=request.headers["if-match"],
                            )
                        )
                        if scenario == "lost":
                            state.update(status="BAJA", revision="b" * 64)
                            route.abort("failed")
                        elif scenario == "malformed":
                            route.fulfill(
                                json={
                                    **row,
                                    "id": "unrelated",
                                    "status": "BAJA",
                                    "edit_revision": "b" * 64,
                                },
                                headers=headers,
                            )
                        else:
                            state.update(status="BAJA", revision="b" * 64)
                            route.fulfill(
                                json={
                                    **row,
                                    "status": "BAJA",
                                    "edit_revision": "b" * 64,
                                },
                                headers=headers,
                            )
                    elif (
                        path == "/api/v1/vehicles/" + vehicle_id
                        and request.method == "GET"
                    ):
                        state["detail_reads"] += 1
                        reads.append(
                            dict(
                                width=width, scenario=scenario, method="GET", path=path
                            )
                        )
                        value = {
                            **row,
                            "status": state["status"],
                            "edit_revision": state["revision"],
                        }
                        if scenario == "malformed" and state["detail_reads"] == 1:
                            value["id"] = "unrelated"
                        route.fulfill(json=value, headers=headers)
                    elif path == "/api/v1/vehicles" and request.method == "GET":
                        if scenario == "stale-catalog" and state["status"] == "BAJA":
                            route.fulfill(
                                status=503,
                                json={"detail": "Consulta sintética no disponible"},
                                headers=headers,
                            )
                        else:
                            route.fulfill(
                                json=[
                                    {
                                        **row,
                                        "status": state["status"],
                                        "edit_revision": state["revision"],
                                    }
                                ],
                                headers=headers,
                            )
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
                    base + "/manager/fleet/vehicles", wait_until="domcontentloaded"
                )
                page.get_by_role(
                    "button", name="Acciones de vehículo FLOTA-193"
                ).click()
                page.get_by_role("menuitem", name="Dar de baja", exact=True).click()
                dialog = page.get_by_role("dialog")
                expect(dialog).to_contain_text("FLOTA-193")

                def screenshot(label):
                    name = f"{label}-{width}.png"
                    for button in dialog.get_by_role("button").all():
                        bounds = button.bounding_box()
                        assert (
                            bounds
                            and bounds["x"] >= 0
                            and bounds["y"] >= 0
                            and bounds["x"] + bounds["width"] <= width
                            and bounds["y"] + bounds["height"] <= 844
                        )
                        assert button.evaluate(
                            "node => node.contains(document.elementFromPoint(node.getBoundingClientRect().left+node.clientWidth/2,node.getBoundingClientRect().top+node.clientHeight/2))"
                        )
                    page.screenshot(
                        path=str(args.artifacts_dir / name), animations="disabled"
                    )
                    images.append(name)

                if scenario == "lost":
                    page.wait_for_function(
                        """() => {const r=document.querySelector('[role="dialog"]').getBoundingClientRect();return r.left>=15&&r.right<=innerWidth-15&&r.top>=0&&r.bottom<=innerHeight&&Math.abs((r.top+r.bottom)/2-innerHeight/2)<2;}"""
                    )
                    assert page.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth"
                    )
                    screenshot("confirmation")
                    passed(f"{width}: centered confirmation and contained controls")
                dialog.get_by_role("button", name="Sí, dar de baja", exact=True).click()
                if scenario == "stale-catalog":
                    alert = page.get_by_role("alertdialog")
                    expect(alert).to_contain_text("Consulta sintética no disponible")
                    alert.get_by_role("button", name="Entendido", exact=True).click()
                    expect(dialog).to_have_count(0)
                    page.get_by_role(
                        "button", name="Acciones de vehículo FLOTA-193"
                    ).click()
                    page.get_by_role("menuitem", name="Dar de baja", exact=True).click()
                    dialog = page.get_by_role("dialog")
                    expect(
                        dialog.get_by_role(
                            "button", name="Consultar estado actual", exact=True
                        )
                    ).to_be_visible()
                    expect(
                        dialog.get_by_role("button", name="Sí, dar de baja", exact=True)
                    ).to_have_count(0)
                    screenshot("stale-catalog")
                    assert (
                        len(writes) == before_writes + 1 and len(reads) == before_reads
                    )
                    passed(
                        f"{width}: acknowledged command cannot replay after failed catalog refresh"
                    )
                elif scenario == "success":
                    expect(dialog).to_have_count(0)
                    expect(
                        page.get_by_role(
                            "region",
                            name="Inventario de vehículos, desplazamiento horizontal",
                        )
                    ).to_contain_text("Dado de Baja")
                    assert (
                        len(writes) == before_writes + 1 and len(reads) == before_reads
                    )
                    passed(f"{width}: matching acknowledgement updates catalog once")
                else:
                    consult = dialog.get_by_role(
                        "button", name="Consultar estado actual", exact=True
                    )
                    expect(consult).to_be_enabled()
                    expect(
                        dialog.get_by_role("button", name="Sí, dar de baja", exact=True)
                    ).to_have_count(0)
                    if scenario == "lost":
                        screenshot("uncertain")
                    consult.click()
                    if scenario == "malformed":
                        expect(dialog.get_by_role("alert")).to_contain_text(
                            "No se pudo consultar un estado válido"
                        )
                        expect(consult).to_be_enabled()
                        consult.click()
                        expect(dialog).to_contain_text("Estado consultado: Activo")
                        dialog.get_by_role(
                            "button", name="Volver al catálogo", exact=True
                        ).click()
                        page.get_by_role(
                            "button", name="Acciones de vehículo FLOTA-193"
                        ).click()
                        page.get_by_role(
                            "menuitem", name="Dar de baja", exact=True
                        ).click()
                        dialog = page.get_by_role("dialog")
                        expect(
                            dialog.get_by_role(
                                "button", name="Consultar estado actual", exact=True
                            )
                        ).to_be_visible()
                        expect(
                            dialog.get_by_role(
                                "button", name="Sí, dar de baja", exact=True
                            )
                        ).to_have_count(0)
                        screenshot("reopened")
                        assert len(reads) == before_reads + 2
                        passed(
                            f"{width}: malformed evidence rejected and reopening cannot replay"
                        )
                    else:
                        expect(dialog).to_contain_text(
                            "Estado consultado: Dado de baja"
                        )
                        expect(dialog).to_contain_text("no identifica quién")
                        screenshot("observed")
                        assert len(reads) == before_reads + 1
                        passed(
                            f"{width}: lost acknowledgement recovered by GET without attribution"
                        )
                    assert len(writes) == before_writes + 1
                context.close()
        browser.close()
    assert (
        len(checks) == 10
        and len(writes) == 8
        and len(reads) == 6
        and len(images) == 10
        and not rejected
        and not errors
    )
    result = dict(
        all_buttons_visible_and_unobstructed=True,
        geometry_checks=images,
        actual_production_page=True,
        synthetic_api=True,
        real_business_mutations=False,
        mobile_widths=[320, 390],
        checks=checks,
        writes=writes,
        point_reads=reads,
        rejected_mutations=rejected,
        page_errors=errors,
        screenshots=images,
        no_command_replay=True,
        observations_do_not_attribute_commands=True,
    )
    (args.artifacts_dir / "results.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
