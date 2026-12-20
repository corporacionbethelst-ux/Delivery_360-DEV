"""Vehicle creation against a synthetic API; never writes real business data."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse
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
    checks, writes, reads, errors, rejected, screenshots = [], [], [], [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        for width in (320, 390):
            for scenario in (
                "lost",
                "success",
                "malformed",
                "plate-conflict",
                "denied",
            ):
                context = browser.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                )
                context.set_default_timeout(15000)
                context.add_cookies(
                    [dict(name="auth-token", value="synthetic196", url=base)]
                )
                context.add_init_script(
                    "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','synthetic196');localStorage.setItem('refresh_token','synthetic-refresh196');"
                )
                context.route_web_socket("**/*", lambda socket: None)
                before = len(writes)

                def intercept(route):
                    request = route.request
                    target = urlparse(request.url)
                    path = target.path
                    headers = {
                        "access-control-allow-origin": base,
                        "access-control-allow-headers": "authorization,content-type",
                        "access-control-allow-methods": "GET,POST,OPTIONS",
                    }
                    if request.method == "OPTIONS":
                        route.fulfill(status=204, headers=headers)
                    elif path.rstrip("/") == "/api/v1/vehicles":
                        if request.method != "POST":
                            reads.append(dict(method=request.method, path=path))
                            route.fulfill(json=[], headers=headers)
                            return
                        data = request.post_data_json
                        assert data == dict(
                            plate="FLOTA-196",
                            type="MOTO",
                            model="Moto de pruebas",
                            color="Azul",
                            year=2026,
                            notes="Borrador 196",
                        )
                        writes.append(
                            dict(
                                width=width,
                                scenario=scenario,
                                method=request.method,
                                path=path,
                                payload=data,
                            )
                        )
                        if scenario == "lost":
                            route.abort("failed")
                        elif scenario in ("plate-conflict", "denied"):
                            route.fulfill(
                                status=409 if scenario == "plate-conflict" else 403,
                                json=dict(
                                    detail=dict(
                                        code=(
                                            "VEHICLE_PLATE_CONFLICT"
                                            if scenario == "plate-conflict"
                                            else "FORBIDDEN"
                                        ),
                                        message="private remote diagnostic",
                                    )
                                ),
                                headers=headers,
                            )
                        else:
                            route.fulfill(
                                status=201,
                                json={
                                    **data,
                                    "id": "123e4567-e89b-42d3-a456-426614174000",
                                    "edit_revision": "a" * 64,
                                    "status": "ACTIVO",
                                    "insurance_expiry": None,
                                    "created_at": "2026-01-01T00:00:00Z",
                                    **(
                                        {"model": "Unrelated"}
                                        if scenario == "malformed"
                                        else {}
                                    ),
                                },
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
                    base + "/manager/fleet/vehicles/new", wait_until="domcontentloaded"
                )
                expect(
                    page.get_by_role("heading", name="Registrar Nuevo Vehículo")
                ).to_be_visible()
                for label, value in [
                    ("Placa / Patente *", " flo ta-196 "),
                    ("Modelo *", "Moto de pruebas"),
                    ("Color *", "Azul"),
                    ("Año *", "2026"),
                    ("Notas Adicionales", "Borrador 196"),
                ]:
                    page.get_by_label(label, exact=True).fill(value)
                page.get_by_label("Tipo de Vehículo *", exact=True).click()
                page.get_by_role("option", name="🏍️ Motocicleta", exact=True).click()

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
                        for button in dialog.get_by_role("button").all():
                            assert button.evaluate(
                                "el => {const r=el.getBoundingClientRect();const n=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return !!n && (n===el || el.contains(n));}"
                            )
                    filename = f"create-{name}-{width}.png"
                    page.screenshot(
                        path=str(args.artifacts_dir / filename), animations="disabled"
                    )
                    screenshots.append(filename)

                expect(
                    page.get_by_label("Placa / Patente *", exact=True)
                ).to_have_value("FLOTA-196")
                save = page.get_by_role("button", name="Guardar Vehículo", exact=True)
                save.scroll_into_view_if_needed()
                if scenario == "lost":
                    page.get_by_label(
                        "Placa / Patente *", exact=True
                    ).scroll_into_view_if_needed()
                    screenshot("form")
                    save.scroll_into_view_if_needed()
                save.evaluate("button => {button.click();button.click();}")
                if scenario == "success":
                    expect(
                        page.get_by_role("heading", name="¡Vehículo Registrado!")
                    ).to_be_visible()
                    expect(
                        page.get_by_role(
                            "button", name="Volver al catálogo", exact=True
                        )
                    ).to_be_visible()
                    assert urlparse(page.url).path.endswith(
                        "/vehicles/new"
                    ), "implicit redirect"
                    screenshot("success")
                else:
                    dialog = page.get_by_role("dialog")
                    expect(dialog).to_be_visible()
                    expect(dialog).not_to_contain_text("private remote diagnostic")
                    if scenario in ("lost", "malformed"):
                        expect(dialog).to_contain_text("Encontrarla no confirma")
                        screenshot(scenario, modal=True)
                        dialog.get_by_role(
                            "button", name="Entendido", exact=True
                        ).click()
                        expect(save).to_be_disabled()
                        page.get_by_role(
                            "button", name="Revisar resultado", exact=True
                        ).click()
                        expect(page.get_by_role("dialog")).to_contain_text("FLOTA-196")
                        expect(page.get_by_role("dialog")).to_contain_text(
                            "El envío no se repetirá"
                        )
                    elif scenario == "plate-conflict":
                        expect(dialog).to_contain_text("La placa ya está registrada")
                        screenshot("rejected", modal=True)
                        dialog.get_by_role(
                            "button", name="Entendido", exact=True
                        ).click()
                        expect(save).to_be_enabled()
                        expect(
                            page.get_by_label("Placa / Patente *", exact=True)
                        ).to_have_value("FLOTA-196")
                    else:
                        expect(dialog).to_contain_text(
                            "Los datos del formulario se retiraron"
                        )
                        screenshot("denied", modal=True)
                        dialog.get_by_role(
                            "button", name="Entendido", exact=True
                        ).click()
                        expect(
                            page.get_by_label("Placa / Patente *", exact=True)
                        ).to_have_count(0)
                        expect(
                            page.get_by_role(
                                "button", name="Revisar acceso", exact=True
                            )
                        ).to_be_visible()
                assert len(writes) - before == 1
                assert not reads, "no automatic plate search or command attribution"
                checks.append(
                    f"{width}: {scenario}; single POST, validated result, private central modal and explicit review"
                )
                context.close()
        browser.close()
    assert len(checks) == 10 and len(writes) == 10 and len(screenshots) == 12
    assert not errors and not rejected and not reads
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
        "PASS: 10 mobile creation scenarios, 10 synthetic POST, no automatic business GET, 12 screenshots"
    )


if __name__ == "__main__":
    main()
