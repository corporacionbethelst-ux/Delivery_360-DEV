"""Functional acceptance navigation: declarations stay separate from verified readiness."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect

ROUTE = "/manager/admin/acceptance"


def click(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def dismiss_info(page, message):
    notice = page.get_by_text(message, exact=True)
    if notice.count() and notice.is_visible():
        notice.locator("xpath=ancestor::li[@data-sonner-toast][1]").locator(
            "button[data-close-button]"
        ).click()
        expect(notice).not_to_be_visible()


def _exercise(page, base, out, role, width, actor, revision):
    checks, screens, downloads, plans, closures = [], [], [], [], []
    tag = role + "-" + str(width)
    page.goto(base + ROUTE, wait_until="domcontentloaded")
    expect(
        page.get_by_role("heading", name="Aceptación local", exact=True, level=1)
    ).to_be_visible()
    guide = page.get_by_role("region", name="Guía de validación funcional", exact=True)
    expect(guide).to_be_visible()
    expect(
        guide.get_by_text(
            "Dos órdenes de prueba: A para entregar y B para devolver", exact=True
        )
    ).to_be_visible()
    assert guide.locator("[data-functional-step]").count() == 8
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    guide.get_by_role(
        "heading", name="Validar el ciclo funcional", exact=True
    ).scroll_into_view_if_needed()
    name = "guide-" + tag + ".png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    checks.append(
        tag + ":separate delivery and refund tracks retain the complete15case round"
    )
    reference = guide.get_by_role(
        "complementary", name="Referencia de capacidad", exact=True
    )
    expect(reference).to_contain_text("50 repartidores")
    expect(reference).to_contain_text("p95 ≤ 1 segundo")
    expect(reference).to_contain_text(
        str(
            json.loads(
                (
                    Path(__file__).resolve().parents[1]
                    / "src/data/capacity-reference.json"
                ).read_text()
            )["minimum_duration_seconds"]
            // 60
        )
        + " minutos"
    )
    expect(reference).to_contain_text("servidor definitivo")
    assert reference.get_by_role("textbox").count() == 0
    reference.scroll_into_view_if_needed()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    name = "capacity-reference-" + tag + ".png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    click(page, "¿Dónde recibo el OTP de prueba?")
    help_dialog = page.get_by_role(
        "dialog", name="Recibir el OTP autorizado", exact=True
    )
    expect(help_dialog).to_be_visible()
    expect(help_dialog).to_contain_text("buzón local privado")
    expect(help_dialog).to_contain_text("registra Bloqueado")
    assert help_dialog.get_by_role("textbox").count() == 0
    box = help_dialog.bounding_box()
    assert box and box["x"] >= 0 and box["x"] + box["width"] <= width
    name = "otp-help-" + tag + ".png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    click(page, "Entendido")
    expect(help_dialog).to_have_count(0)
    click(page, "Revisar próximo caso prioritario")
    page.wait_for_function("document.activeElement?.id === 'acceptance-case-fin.bcv'")
    assert page.get_by_role("combobox").count() == 15
    for control in page.get_by_role("combobox").all():
        expect(control).to_be_disabled()
    checks.append(
        tag
        + ":navigation focuses an existing case without enabling declarations before round identity"
    )
    page.get_by_label("Revisión Git (40 caracteres)", exact=True).fill(revision)
    page.get_by_label("Dispositivo", exact=True).fill("Laboratorio controlado")
    page.get_by_label("Navegador", exact=True).fill("Chromium")
    click(page, "Iniciar ronda")
    dismiss_info(
        page, "Ronda local iniciada. Descarga los resultados antes de cerrar sesión."
    )
    expect(page.get_by_test_id("functional-declared-count")).to_contain_text("0/8")
    expect(page.get_by_test_id("declared-count")).to_have_text("0/15")
    checks.append(
        tag + ":starting a round preserves unrun states and verified66percent baseline"
    )
    page.get_by_label(
        "Resultado: Referencia BCV y cotización", exact=True
    ).select_option("passed")
    expect(page.get_by_test_id("functional-declared-count")).to_contain_text("1/8")
    expect(page.get_by_test_id("declared-count")).to_have_text("1/15")
    checks.append(
        tag
        + ":priority progress derives from the same declarations without completing other cases"
    )
    page.get_by_label("Resultado: Crear una orden USD", exact=True).select_option(
        "failed"
    )
    page.get_by_label("Observación: Crear una orden USD", exact=True).fill(
        "Incidencia controlada sin datos privados"
    )
    click(page, "Fallos y bloqueos")
    assert page.locator("[data-case]").count() == 1
    click(page, "Revisar próximo caso prioritario")
    page.wait_for_function("document.activeElement?.id === 'acceptance-case-op.create'")
    assert page.locator("[data-case]").count() == 15
    expect(
        page.get_by_label("Resultado: Crear una orden USD", exact=True)
    ).to_have_value("failed")
    expect(
        page.get_by_label("Observación: Crear una orden USD", exact=True)
    ).to_have_value("Incidencia controlada sin datos privados")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    name = "focused-" + tag + ".png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    checks.append(
        tag
        + ":next unresolved case restores hidden filters and focuses without overwriting an incident"
    )
    click(page, "Trabajar fase 1 · 10 casos")
    phase = page.get_by_role("region", name="Control de fase 1", exact=True)
    expect(phase.get_by_test_id("phase-one-declared-count")).to_contain_text("0/10")
    assert page.get_by_role("combobox").count() == 10
    expect(guide).to_have_count(0)
    expect(page.get_by_label("Resultado: Referencia BCV y cotización", exact=True)).to_have_count(0)
    expect(page.get_by_label("Resultado: Crear una orden USD", exact=True)).to_have_value("failed")
    click(page, "Revisar siguiente de fase 1")
    page.wait_for_function("document.activeElement?.id === 'acceptance-case-op.create'")
    page.set_viewport_size(dict(width=844,height=390))
    for control in (phase.get_by_role("button",name="Trabajar fase 1 · 10 casos",exact=True), phase.get_by_role("button",name="Ver ronda completa · 15 casos",exact=True), phase.get_by_role("button",name="Revisar siguiente de fase 1",exact=True)):
        control.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
        page.wait_for_function("el=>{const r=el.getBoundingClientRect(),h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.left>=0&&r.right<=innerWidth+1&&(h===el||el.contains(h));}",arg=control.element_handle())
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    name = "phase-one-" + tag + ".png"
    phase.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    page.set_viewport_size(dict(width=width,height=844))
    click(page, "Ver ronda completa · 15 casos")
    assert page.get_by_role("combobox").count() == 15
    expect(page.get_by_label("Resultado: Referencia BCV y cotización", exact=True)).to_have_value("passed")
    expect(page.get_by_label("Observación: Crear una orden USD", exact=True)).to_have_value("Incidencia controlada sin datos privados")
    expect(page.get_by_test_id("declared-count")).to_have_text("1/15")
    expect(page.get_by_role("region",name="Avance verificado",exact=True)).to_contain_text("66%")
    checks.append(tag + ":phase-one ten-case filtering and landscape controls preserve hidden finance, incidents, full export and verified readiness")
    click(page, "Trabajar fase 2 · 5 casos")
    finance = page.get_by_role("region", name="Control de fase 2", exact=True)
    expect(finance.get_by_test_id("phase-two-declared-count")).to_contain_text("1/5")
    assert page.get_by_role("combobox").count() == 5
    expect(page.get_by_label("Resultado: Crear una orden USD", exact=True)).to_have_count(0)
    expect(page.get_by_label("Resultado: Referencia BCV y cotización", exact=True)).to_have_value("passed")
    click(page, "Revisar siguiente de fase 2")
    page.wait_for_function("document.activeElement?.id === 'acceptance-case-fin.cash'")
    page.set_viewport_size(dict(width=844,height=390))
    for control in (
        finance.get_by_role("button",name="Trabajar fase 2 · 5 casos",exact=True),
        finance.get_by_role("button",name="Volver a los 15 casos",exact=True),
        finance.get_by_role("button",name="Revisar siguiente de fase 2",exact=True),
    ):
        control.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
        page.wait_for_function(
            "el=>{const r=el.getBoundingClientRect(),h=document.elementFromPoint("
            "r.x+r.width/2,r.y+r.height/2);return r.left>=0&&r.right<=innerWidth+1"
            "&&(h===el||el.contains(h));}",arg=control.element_handle(),
        )
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    name = "phase-two-" + tag + ".png"
    finance.screenshot(path=str(out / name),animations="disabled")
    screens.append(name)
    page.set_viewport_size(dict(width=width,height=844))
    click(page, "Volver a los 15 casos")
    assert page.get_by_role("combobox").count() == 15
    expect(page.get_by_label("Observación: Crear una orden USD", exact=True)).to_have_value("Incidencia controlada sin datos privados")
    expect(page.get_by_label("Resultado: Referencia BCV y cotización", exact=True)).to_have_value("passed")
    expect(page.get_by_role("region",name="Avance verificado",exact=True)).to_contain_text("66%")
    checks.append(tag + ":five financial phase cases and landscape controls preserve hidden operation results, all15export and unchanged verified readiness")
    closure_board = page.get_by_role("region", name="Plan de cierre por fases", exact=True)
    click(page, "Ver plan de cierre")
    expect(closure_board.locator("[data-closure-criterion]")).to_have_count(12)
    expect(closure_board.locator("[data-closure-phase]")).to_have_count(6)
    expect(closure_board.get_by_test_id("closure-baseline")).to_have_text("66%")
    expect(closure_board.get_by_test_id("closure-local-ready")).to_have_text("0/3")
    click(page, "Cierres locales · 3")
    expect(closure_board.locator("[data-closure-criterion]")).to_have_count(3)
    local = json.loads((Path(__file__).resolve().parents[1] / "src/data/production-acceptance.json").read_text())
    operation = next(c for c in local["pending"] if c["id"] == "operations.acceptance")
    click(page, "Ver recorridos: " + operation["title"])
    page.wait_for_function("document.activeElement?.id === 'acceptance-case-op.create'")
    expect(page.get_by_label("Observación: Crear una orden USD", exact=True)).to_have_value("Incidencia controlada sin datos privados")
    click(page, "Entorno y proveedores · 9")
    expect(closure_board.locator("[data-closure-criterion]")).to_have_count(9)
    expect(closure_board.get_by_role("button", name="Entorno y proveedores · 9", exact=True)).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    name = "closure-" + tag + ".png"
    closure_board.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    checks.append(tag + ":six-phase closure filters and existing-case navigation preserve partial declarations and66percent baseline")
    with page.expect_download() as event:
        click(page, "Descargar plan de cierre")
    closure_file = event.value
    assert closure_file.failure() is None
    name = "closure-" + tag + ".md"
    closure_file.save_as(out / name)
    closures.append(name)
    closure_text = (out / name).read_text()
    assert closure_text.count("\n### ") == 12 and closure_text.count("\n## Fase ") == 6
    assert all("### " + item["id"] + ":" in closure_text for item in local["pending"])
    assert revision in closure_text and "23/35 (66%)" in closure_text
    assert all(secret not in closure_text for secret in (actor, "Incidencia controlada sin datos privados", "Laboratorio controlado", "Chromium"))
    assert "Ninguna descarga aprueba criterios" in closure_text
    dismiss_info(page, "Plan de cierre preparado para descargar: 12 criterios, sin observaciones ni cuentas. La aceptación sigue pendiente.")
    click(page, "Todos los cierres")
    expect(closure_board.locator("[data-closure-criterion]")).to_have_count(12)
    click(page, "Ocultar plan de cierre")
    expect(page.get_by_test_id("declared-count")).to_have_text("1/15")
    checks.append(tag + ":closure download includes all12criteria despite environment filter and omits private notes and account metadata")
    with page.expect_download() as event:
        click(page, "Descargar informe JSON")
    download = event.value
    assert download.failure() is None
    name = "declaration-" + tag + ".json"
    download.save_as(out / name)
    downloads.append(name)
    report = json.loads((out / name).read_text())
    assert report["format"] == "delivery360.local-acceptance" and report["schema"] == 1
    assert (
        report["context"]["operator_id"] == actor
        and report["context"]["operator_role"] == role
    )
    assert report["context"]["revision"] == revision and len(report["results"]) == 15
    assert report["counts"] == dict(not_run=13, passed=1, failed=1, blocked=0)
    assert report["baseline"] == dict(verified=23, total=35)
    assert (
        report["acceptance_verified"]
        is report["changes_readiness"]
        is report["ready_for_review"]
        is False
    )
    dismiss_info(
        page,
        "Informe preparado para descargar. Comprueba que guardaste el archivo; sigue pendiente de revisión.",
    )
    with page.expect_download() as event:
        click(page, "Descargar recorrido de aceptación")
    handoff = event.value
    assert handoff.failure() is None
    handoff.save_as(out / ("handoff-" + tag + ".md"))
    content = (out / ("handoff-" + tag + ".md")).read_text()
    assert content.count("\n### ") == 15
    assert content.count("\nResponsable: ") == 3
    assert "1/15 conformes declarados; 1 fallos; 0 bloqueos; 13 sin ejecutar" in content
    assert (
        actor not in content
        and "Incidencia controlada sin datos privados" not in content
    )
    assert "no aprueba producción" in content
    assert "/manager/admin/review" in content
    dismiss_info(
        page,
        "Recorrido preparado para descargar. Incluye los 15 casos sin observaciones ni cuentas; la aceptación sigue pendiente.",
    )
    report_path = out / ("declaration-" + tag + ".json")
    review_dir = out / ("closure-review-" + tag)
    reviewed = subprocess.run(
        [sys.executable, str(Path(__file__).resolve().parents[2] / "scripts/acceptance_closure.py"),
         str(report_path), "--expected-report-sha256", "sha256:" + hashlib.sha256(report_path.read_bytes()).hexdigest(),
         "--expected-revision", revision, "--output-dir", str(review_dir)],
        capture_output=True, text=True,
    )
    assert reviewed.returncode == 0, "Offline closure review rejected; private payload omitted"
    reviewed_plan = json.loads((review_dir / "closure.json").read_text())
    assert (reviewed_plan["pending_count"], reviewed_plan["local_ready_count"], reviewed_plan["baseline"]["percent"]) == (12, 0, 66)
    assert reviewed_plan["acceptance_verified"] is reviewed_plan["authenticity_verified"] is reviewed_plan["changes_readiness"] is False
    without_export_time = lambda text: "\n".join(line for line in text.splitlines() if not line.startswith("Exportado UTC: "))
    assert without_export_time((review_dir / "closure.md").read_text()) == without_export_time(closure_text)
    checks.append(
        tag
        + ":export remains a partial15case operator declaration with no approval or readiness change"
    )
    click(page, "Preparar prueba de capacidad")
    capacity_dialog = page.get_by_role(
        "dialog", name="Plan de capacidad acordado", exact=True
    )
    expect(capacity_dialog).to_be_visible()
    expect(capacity_dialog).to_contain_text("no incluye cuentas, observaciones")
    expect(capacity_dialog).to_contain_text("validación sigue pendiente")
    box = capacity_dialog.bounding_box()
    assert box and box["x"] >= 0 and box["x"] + box["width"] <= width
    name = "capacity-plan-" + tag + ".png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    with page.expect_download() as event:
        click(page, "Descargar plan de capacidad")
    plan_file = event.value
    assert plan_file.failure() is None
    name = "capacity-plan-" + tag + ".md"
    plan_file.save_as(out / name)
    plans.append(name)
    plan = (out / name).read_text()
    mixed = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "src/data/business-worker-reference.json"
        ).read_text()
    )
    assert str(mixed["order_cycles"]) + " órdenes completas" in plan
    assert (
        str(mixed["order_cycles"] * mixed["sla_tasks_per_cycle"]) + " tareas SLA"
        in plan
    )
    assert "Servidor definitivo: pendiente" in plan and "No contiene mediciones" in plan
    assert actor not in plan and "Incidencia controlada sin datos privados" not in plan
    click(page, "Cerrar plan")
    expect(capacity_dialog).to_have_count(0)
    dismiss_info(
        page,
        "Plan de capacidad preparado. Comprueba la descarga; no contiene resultados ni cambia el avance.",
    )
    expect(page.get_by_test_id("declared-count")).to_have_text("1/15")
    expect(
        page.get_by_label("Observación: Crear una orden USD", exact=True)
    ).to_have_value("Incidencia controlada sin datos privados")
    checks.append(
        tag
        + ":combined capacity plan download preserves declarations and separates planning from production evidence"
    )
    click(page, "Preparar otra ronda")
    expect(
        page.get_by_role("dialog", name="¿Preparar otra ronda?", exact=True)
    ).to_be_visible()
    name = "review-" + tag + ".png"
    page.screenshot(path=str(out / name), animations="disabled")
    screens.append(name)
    click(page, "Conservar ronda")
    expect(page.get_by_test_id("functional-declared-count")).to_contain_text("1/8")
    checks.append(
        tag + ":cancelling a reset preserves the priority states and complete round"
    )
    click(page, "¿Dónde recibo el OTP de prueba?")
    expect(help_dialog).to_be_visible()
    page.evaluate(
        "localStorage.removeItem('refresh_token');localStorage.removeItem('access_token');window.dispatchEvent(new StorageEvent('storage',{key:'access_token',newValue:null}));"
    )
    expect(
        page.get_by_role("region", name="Guía de validación funcional", exact=True)
    ).to_have_count(0)
    expect(
        page.get_by_role("button", name="Descargar informe JSON", exact=True)
    ).to_have_count(0)
    checks.append(
        tag
        + ":credential withdrawal retires the complete private guide and export controls"
    )
    expect(help_dialog).to_have_count(0)
    expect(closure_board).to_have_count(0)
    expect(page.get_by_role("button", name="Descargar plan de cierre", exact=True)).to_have_count(0)
    checks.append(
        tag
        + ":OTP guidance opens and closes without declarations and its private portal retires with credentials"
    )
    checks.append(
        tag
        + ":approved one-second reference retains the full round and cannot grant production capacity"
    )
    return dict(
        checks=checks, screenshots=screens, downloads=downloads, capacity_plans=plans, closure_plans=closures
    )


def exercise(page, base, out, role, width, actor, revision):
    try:
        return _exercise(page, base, out, role, width, actor, revision)
    except Exception as error:
        tag = role + "-" + str(width)
        data = dict(
            error_type=type(error).__name__,
            path=urlparse(page.url).path,
            guide_count=page.get_by_role(
                "region", name="Guía de validación funcional", exact=True
            ).count(),
            export_controls=page.get_by_role(
                "button", name="Descargar informe JSON", exact=True
            ).count(),
        )
        (out / ("failure-" + tag + ".json")).write_text(
            json.dumps(data, indent=2) + "\n"
        )
        page.screenshot(
            path=str(out / ("failure-" + tag + ".png")), animations="disabled"
        )
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:3072")
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    a = p.parse_args()
    base = a.base_url.rstrip("/")
    assert urlparse(base).hostname in ("localhost", "127.0.0.1")
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    checks, screens, downloads, errors, writes, plans, closures = [], [], [], [], [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        for role in ["SUPERADMIN", "GERENTE"]:
            for width in [320, 1280]:
                c = browser.new_context(
                    viewport=dict(width=width, height=844),
                    locale="es-VE",
                    reduced_motion="reduce",
                    service_workers="block",
                    accept_downloads=True,
                )
                c.set_default_timeout(20000)
                actor = str(uuid4())
                c.add_cookies([dict(name="auth-token", value="guide296", url=base)])
                c.add_init_script(
                    "if(location.origin==="
                    + json.dumps(base)
                    + "){localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token','guide296');localStorage.setItem('refresh_token','refresh296');}"
                )
                c.route_web_socket("**/*", lambda _: None)

                def handler(route):
                    q = route.request
                    u = urlparse(q.url)
                    path = u.path.rstrip("/")
                    headers = {
                        "access-control-allow-origin": base,
                        "access-control-allow-headers": "authorization,content-type",
                        "access-control-allow-methods": "GET,OPTIONS",
                    }
                    if q.method == "OPTIONS":
                        route.fulfill(status=204, headers=headers)
                    elif q.method != "GET":
                        writes.append(dict(method=q.method, path=path))
                        route.abort()
                    elif path.endswith(("/auth/me", "/users/me")):
                        route.fulfill(
                            json=dict(
                                id=actor,
                                role=role,
                                is_active=True,
                                email="guide@example.test",
                                first_name="Prueba",
                                last_name="Guía",
                            ),
                            headers=headers,
                        )
                    elif (
                        path.startswith("/api/v1/") or u.netloc != urlparse(base).netloc
                    ):
                        route.fulfill(
                            json=dict(items=[], unread_count=0), headers=headers
                        )
                    else:
                        route.continue_()

                c.route("**/*", handler)
                page = c.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                result = exercise(
                    page, base, a.artifacts_dir, role, width, actor, "a" * 40
                )
                checks += result["checks"]
                screens += result["screenshots"]
                downloads += result["downloads"]
                plans += result["capacity_plans"]
                closures += result["closure_plans"]
                c.close()
        browser.close()
    assert (
        len(checks) == 60
        and len(screens) == 36
        and len(downloads) == 4
        and len(plans) == 4
        and len(closures) == 4
        and not errors
        and not writes
    )
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                screenshots=screens,
                downloads=downloads,
                capacity_plans=plans,
                closure_plans=closures,
                page_errors=errors,
                business_writes=writes,
                synthetic_api=True,
                human_acceptance=False,
                changes_readiness=False,
            ),
            indent=2,
        )
        + "\n"
    )
    print(
        "PASS60 functional guide checks,36captures,4partial declarations,4capacityplans,4closureplans,no business writes"
    )


if __name__ == "__main__":
    main()
