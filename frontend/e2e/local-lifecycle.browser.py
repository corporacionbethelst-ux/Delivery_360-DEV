"""Exercise real operational/ledger endpoints only in the marked local lab."""

import argparse
import csv
import io
from decimal import Decimal
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from uuid import UUID, uuid4
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.browser_layout import assert_notification_preview
from playwright.sync_api import sync_playwright, expect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--artifacts-dir", required=True)
    args = parser.parse_args()
    state = local_test.configuration()
    command = local_test.compose(state, local_test.local_docker())

    def sql(statement):
        return subprocess.check_output(
            command
            + [
                "exec",
                "-T",
                "test-db",
                "psql",
                "-U",
                "local_test",
                "-d",
                "test_delivery360_manual",
                "-Atc",
                statement,
            ],
            text=True,
            env=local_test.compose_environment(),
        ).strip()

    if sql("SELECT id FROM local_test_instance") != state["instance"]:
        raise SystemExit("Dedicated laboratory marker required; no writes performed")
    local_test.check(state, authenticate=False)
    users = json.loads(local_test.ACCOUNTS.read_text())
    base = "http://localhost:" + str(state["web_port"])
    api = "http://localhost:" + str(state["api_port"]) + "/api/v1"
    out = Path(args.artifacts_dir)
    out.mkdir(parents=True, exist_ok=True)
    checks, errors, orders, payouts, contexts = [], [], [], [], []
    run = uuid4().hex[:12]
    budget = {}

    def passed(message):
        checks.append(message)
        print("passed:", message, flush=True)

    def checkpoint():
        (out / "progress.json").write_text(
            json.dumps(
                {
                    "run": run,
                    "rider_id": rider_id,
                    "created_order_ids": orders,
                    "payout_ids": payouts,
                    "completed_checks": checks,
                },
                indent=2,
            )
            + "\n"
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )

        def rate_key(headers, path):
            # The real middleware gives orders and deliveries separate quotas.
            path = urlparse(path).path.removeprefix("/api/v1").rstrip("/")
            policy = next(
                (prefix for prefix in ("/orders", "/deliveries")
                 if path == prefix or path.startswith(prefix + "/")),
                "default",
            )
            return headers.get("Authorization") or headers["authorization"], policy

        def remember_budget(headers, path, response_headers):
            if not (headers.get("Authorization") or headers.get("authorization")):
                return
            if not all(name in response_headers for name in (
                "x-ratelimit-remaining", "x-ratelimit-reset"
            )):
                return
            key = rate_key(headers, path)
            remaining = int(response_headers["x-ratelimit-remaining"])
            reset = float(response_headers["x-ratelimit-reset"])
            previous = budget.get(key)
            if previous and previous[1] > time.time():
                # Concurrent UI replies must not restore an already spent quota.
                remaining = min(remaining, previous[0])
                reset = max(reset, previous[1])
            budget[key] = remaining, reset

        def login(account, home):
            context = browser.new_context(viewport={"width": 1440, "height": 1050})
            contexts.append(context)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("response", lambda response: remember_budget(
                response.request.all_headers(), response.url, response.headers
            ) if urlparse(response.url).path.startswith("/api/v1/") else None)
            page.on(
                "dialog",
                lambda dialog: (
                    errors.append("Native browser dialog displayed"),
                    dialog.dismiss(),
                ),
            )
            page.goto(base + "/login", wait_until="domcontentloaded")
            page.locator("input[type=email]").fill(account["email"])
            page.locator("input[type=password]").fill(account["password"])
            page.get_by_role("button", name=re.compile("Iniciar sesi", re.I)).click()
            page.wait_for_url(base + home, timeout=30000)
            token = page.evaluate('localStorage.getItem("access_token")')
            assert isinstance(token, str) and token
            return page, {"Authorization": "Bearer " + token}

        def call(page, headers, method, path, *, expected=200, **kwargs):
            key = rate_key(headers, path)
            remaining, reset = budget.get(key, (60, 0))
            if remaining <= 3 and reset > time.time():
                # Keep the application's real quotas, including during CI.
                time.sleep(min(60, reset - time.time() + 0.25))
            response = page.request.fetch(
                api + path, method=method, headers=headers, **kwargs
            )
            remember_budget(headers, path, response.headers)
            assert (
                response.status == expected
            ), f"{method} {path}: {response.status} {response.text()}"
            return response.json()

        admin, staff = login(users["SUPERADMIN"], "/manager")
        identity = call(admin, staff, "GET", "/auth/me")
        assert identity["id"] == sql(
            "SELECT id FROM users WHERE email='admin.local-test@example.com'"
        )
        settings = call(admin, staff, "GET", "/settings")
        assert Decimal(str(settings["rider_delivery_bonus"])) == Decimal("2.5")
        assert Decimal(str(settings["rider_failed_attempt_bonus"])) == Decimal("1")
        passed(
            "API identity matches the marked database; canonical lab bonus fixtures verified"
        )

        account = {
            "email": "ciclo-" + run + "@example.com",
            "password": secrets.token_urlsafe(24),
        }
        rider = call(
            admin,
            staff,
            "POST",
            "/riders",
            expected=201,
            data={
                **account,
                "first_name": "Ciclo",
                "last_name": run,
                "phone": "+584120000000",
                "vehicle_type": "MOTO",
                "vehicle_plate": "TEST-" + run[:6],
                "vehicle_model": "Solo laboratorio",
            },
        )
        rider_id = rider["id"]
        checkpoint()
        operator, operations = login(users["OPERADOR"], "/operator")

        def create_order():
            order = call(
                operator,
                operations,
                "POST",
                "/orders",
                expected=201,
                data={
                    "customer_name": "Ciclo " + run,
                    "customer_phone": "+584120000000",
                    "pickup_address": "Origen sintético",
                    "delivery_address": "Destino sintético",
                    "delivery_contact": "Destinatario de pruebas",
                    "items": [
                        {
                            "product_name": "Producto de pruebas",
                            "quantity": 1,
                            "unit_price": "10.00",
                        }
                    ],
                    "subtotal": 10,
                    "delivery_fee": 2,
                    "total": 12,
                },
            )
            orders.append(order["id"])
            checkpoint()
            return order["id"]

        first_order = create_order()
        call(
            operator,
            operations,
            "PATCH",
            "/orders/" + first_order + "/assign",
            expected=400,
            data={"rider_id": rider_id},
        )
        assert (
            call(operator, operations, "GET", "/orders/" + first_order)["status"]
            == "PENDIENTE"
        )
        passed("operator cannot assign a rider before required documents are approved")

        for kind in ("LICENCIA", "DOCUMENTO_IDENTIDAD", "REGISTRO_VEHICULO", "SEGURO"):
            document = call(
                admin,
                staff,
                "POST",
                "/riders/" + rider_id + "/documents/upload",
                multipart={
                    "type": kind,
                    "file": {
                        "name": "test-" + kind + ".pdf",
                        "mimeType": "application/pdf",
                        "buffer": b"%PDF-1.4\n% Synthetic laboratory document, no legal validity\n%%EOF\n",
                    },
                },
            )
            call(
                admin,
                staff,
                "PATCH",
                "/riders/documents/" + document["id"] + "/status",
                data={"status": "APROBADO", "expected_revision": document["revision"]},
            )
        assert call(admin, staff, "GET", "/riders/" + rider_id)["status"] == "ACTIVO"
        passed(
            "four real uploads and conditional administrative reviews activate the dedicated test rider"
        )

        rider_page, own = login(account, "/rider")
        rider_transition_requests = []
        rider_page.on("request", lambda request: rider_transition_requests.append(request.method)
                      if request.method in ("PATCH", "POST", "DELETE") and "/api/v1/deliveries/" in request.url else None)
        identity_rider = call(rider_page, own, "GET", "/auth/me")
        assert call(rider_page, own, "GET", "/riders/me")["id"] == rider_id
        call(rider_page, own, "GET", "/orders/" + first_order, expected=403)
        call(rider_page, own, "PATCH", "/riders/" + rider_id + "/online?online=true")
        assert (
            Decimal(str(call(rider_page, own, "GET", "/payouts/balance")["available"]))
            == 0
        )
        passed(
            "operator/rider logins reach their own areas; unassigned order access is denied and balance starts at zero"
        )

        def assigned(order_id):
            order = call(
                operator,
                operations,
                "PATCH",
                "/orders/" + order_id + "/assign",
                data={"rider_id": rider_id},
            )
            assert order["status"] == "ASIGNADO"
            return order["delivery"]["id"]

        def advance(delivery_id):
            call(
                rider_page,
                own,
                "PATCH",
                "/deliveries/" + delivery_id + "/status",
                data={"status": "EN_PICKUP"},
            )
            call(
                rider_page,
                own,
                "POST",
                "/deliveries/" + delivery_id + "/start",
                data={"lat": 0, "lng": 0},
            )

        completed_snapshots = []
        rider_otp_proof = None

        def bonus_snapshot(delivery_id):
            response = call(
                admin,
                staff,
                "GET",
                "/riders/audit/records/exact/v2?kind=deliveries&rider_id="
                + rider_id
                + "&limit=51&offset=0",
            )
            assert response["version"] == 2
            return next(row for row in response["items"] if row["id"] == delivery_id)

        for index in range(4):
            order_id = first_order if index == 0 else create_order()
            delivery_id = assigned(order_id)
            if index == 0:
                assert str(UUID(delivery_id)) == delivery_id and str(UUID(order_id)) == order_id
                assert sql("WITH updated AS (UPDATE deliveries SET proof_type='OTP', proof_otp='000123' WHERE id='" + delivery_id + "' AND order_id='" + order_id + "' AND rider_id='" + rider_id + "' RETURNING id::text) SELECT id FROM updated") == delivery_id
                rider_page.goto(
                    base + "/rider/my-orders/" + order_id, wait_until="domcontentloaded"
                )
                for label, state_value in [
                    ("Recolectar Pedido", "RECOLECTADO"),
                    ("En Ruta", "EN_RUTA"),
                    ("Entregado", "ENTREGADO"),
                ]:
                    button = rider_page.get_by_role("button", name=label, exact=True)
                    expect(button).to_be_enabled(timeout=20000)
                    button.click()
                    if state_value == "ENTREGADO":
                        def rider_status_response(response):
                            return "/deliveries/" + delivery_id + "/status" in response.url and response.request.method == "PATCH"
                        def monetary_snapshot():
                            conditions = {
                                "financials": "rider_id='" + rider_id + "'",
                                "rider_wallets": "rider_id='" + rider_id + "'",
                                "financial_transactions": "wallet_id IN (SELECT id FROM rider_wallets WHERE rider_id='" + rider_id + "')",
                            }
                            return {table: sql("SELECT count(*)::text || ':' || md5(coalesce(string_agg(to_jsonb(t)::text,'' ORDER BY to_jsonb(t)::text),'')) FROM " + table + " t WHERE " + condition) for table, condition in conditions.items()}
                        original_money = monetary_snapshot()
                        transition_key = "delivery360-rider-transition-v1:" + identity_rider["id"] + ":" + order_id
                        def transition_notice():
                            return rider_page.evaluate("(key)=>sessionStorage.getItem(key)", transition_key)
                        def retire_reviewed_notice():
                            expect(rider_page.get_by_text("Consulta explícita confirmada", exact=True)).to_be_visible()
                            original = transition_notice()
                            assert original
                            intent = json.loads(original)
                            assert set(intent) == {"version", "owner", "order", "delivery", "target", "key"}
                            assert intent["owner"] == identity_rider["id"] and intent["order"] == order_id and intent["delivery"] == delivery_id
                            assert intent["target"] == "COMPLETADA" and re.fullmatch("[a-f0-9]{32}", intent["key"])
                            before_writes = len(rider_transition_requests)
                            rider_page.get_by_role("button", name="Revisar retiro del recordatorio", exact=True).click()
                            review = rider_page.get_by_role("dialog", name="Retirar recordatorio local", exact=True)
                            expect(review).to_be_visible()
                            review.get_by_role("button", name="Conservar recordatorio", exact=True).click()
                            assert transition_notice() == original
                            rider_page.get_by_role("button", name="Revisar retiro del recordatorio", exact=True).click()
                            review.get_by_role("button", name="Retirar solo este recordatorio", exact=True).click()
                            expect(rider_page.get_by_role("region", name="Revisión del envío de entrega", exact=True)).to_have_count(0)
                            assert transition_notice() is None and len(rider_transition_requests) == before_writes
                        statuses = []
                        dialog = rider_page.get_by_role("dialog", name="Confirmar entrega", exact=True)
                        expect(dialog).to_be_visible()
                        for code in ("", "999999"):
                            if code:
                                dialog.get_by_label("Código OTP de entrega (si corresponde)").fill(code)
                            with rider_page.expect_response(rider_status_response) as denied:
                                dialog.get_by_role("button", name="Confirmar entrega", exact=True).click()
                            assert denied.value.status == 400
                            statuses.append(400)
                            expect(dialog.get_by_role("alert")).to_contain_text("No se pudo confirmar")
                            expect(dialog.get_by_label("Código OTP de entrega (si corresponde)")).to_have_value("")
                            assert monetary_snapshot() == original_money
                            assert sql("SELECT status::text FROM orders WHERE id='" + order_id + "'") == "EN_RUTA"
                            original_notice = transition_notice()
                            before_recovery_writes = len(rider_transition_requests)
                            dialog.get_by_role("button", name="Consultar estado actual", exact=True).click()
                            expect(rider_page.get_by_text("Consulta explícita confirmada", exact=True)).to_be_visible(timeout=30000)
                            expect(rider_page.get_by_role("button", name="Entregado", exact=True)).to_be_disabled()
                            assert transition_notice() == original_notice
                            retire_reviewed_notice()
                            assert len(rider_transition_requests) == before_recovery_writes
                            assert monetary_snapshot() == original_money
                            expect(rider_page.get_by_role("button", name="Entregado", exact=True)).to_be_enabled(timeout=30000)
                            rider_page.get_by_role("button", name="Entregado", exact=True).click()
                            expect(dialog).to_be_visible()
                        for width in (320, 390):
                            rider_page.set_viewport_size({"width": width, "height": 844})
                            rider_page.wait_for_function("document.querySelector('aside').getBoundingClientRect().right <= 1")
                            assert dialog.evaluate("el => {const notices=[...document.querySelectorAll('[data-sonner-toaster]')];return notices.length>0&&notices.every(n=>Number(getComputedStyle(el).zIndex)>Number(getComputedStyle(n).zIndex));}")
                            box = dialog.bounding_box()
                            assert box and abs(box["x"] + box["width"]/2 - width/2) < 2
                            for control in [dialog.get_by_label("Código OTP de entrega (si corresponde)"), dialog.get_by_role("button", name="Confirmar entrega", exact=True), dialog.get_by_role("button", name="Volver sin confirmar", exact=True)]:
                                control.evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
                                # Wait for responsive/dialog animations, while retaining the exact hit-test assertion.
                                try:
                                    rider_page.wait_for_function("el => {const r=el.getBoundingClientRect();const h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return r.left>=0&&r.right<=innerWidth+1&&(h===el||el.contains(h));}", arg=control.element_handle(), timeout=5000)
                                except Exception:
                                    rider_page.screenshot(path=str(out / f"rider-delivery-confirmation-failed-{width}.png"), animations="disabled")
                                    raise
                            assert rider_page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                            # Capture the actual blank code field, without recording recipient secrets.
                            rider_page.screenshot(path=str(out / f"rider-delivery-confirmation-{width}.png"), animations="disabled")
                        dialog.get_by_label("Código OTP de entrega (si corresponde)").fill("000123")
                        committed = []
                        completion_route = "**/api/v1/deliveries/" + delivery_id + "/status"
                        def lose_committed_ack(route):
                            if route.request.method != "PATCH":
                                route.continue_(); return
                            if committed:
                                errors.append("Unexpected completion replay")
                                route.abort(); return
                            assert route.request.post_data_json == {"status":"COMPLETADA", "otp_code":"000123"}
                            assert "otp_code" not in route.request.url
                            live = route.fetch()
                            assert live.status == 200
                            committed.append(live.status)
                            route.abort(error_code="connectionreset")
                        rider_page.context.route(completion_route, lose_committed_ack)
                        dialog.get_by_role("button", name="Confirmar entrega", exact=True).click()
                        expect(dialog.get_by_role("alert")).to_contain_text("No se pudo confirmar", timeout=30000)
                        assert committed == [200]
                        original_notice = transition_notice()
                        before_recovery_writes = len(rider_transition_requests)
                        rider_page.reload(wait_until="domcontentloaded")
                        expect(rider_page.get_by_text("Orden: ENTREGADO", exact=True)).to_be_visible(timeout=30000)
                        assert transition_notice() == original_notice
                        expect(rider_page.get_by_role("button", name="Revisar retiro del recordatorio", exact=True)).to_have_count(0)
                        rider_page.goto(base + "/rider/my-orders", wait_until="domcontentloaded")
                        pending_directory = rider_page.get_by_role("region", name="Envíos de entrega pendientes", exact=True)
                        expect(pending_directory).to_be_visible(timeout=30000)
                        rider_page.get_by_label("Búsqueda en el servidor", exact=True).fill("phase-one-no-match-" + order_id)
                        rider_page.get_by_role("button", name="Consultar filtros", exact=True).click()
                        expect(rider_page.get_by_text("No se encontraron órdenes", exact=True)).to_be_visible(timeout=30000)
                        expect(pending_directory).to_be_visible()
                        pending_directory.get_by_role("button", name="Revisar envío de " + order_id, exact=True).click()
                        expect(rider_page.get_by_text("Orden: ENTREGADO", exact=True)).to_be_visible(timeout=30000)
                        assert transition_notice() == original_notice and len(rider_transition_requests) == before_recovery_writes
                        expect(rider_page.get_by_role("button", name="Revisar retiro del recordatorio", exact=True)).to_have_count(0)
                        with rider_page.expect_response(lambda response: "/orders/" + order_id in response.url and response.request.method == "GET"):
                            rider_page.get_by_role("button", name="Consultar estado actual", exact=True).click()
                        expect(rider_page.get_by_text("Consulta explícita confirmada", exact=True)).to_be_visible(timeout=30000)
                        assert transition_notice() == original_notice and len(rider_transition_requests) == before_recovery_writes
                        retire_reviewed_notice()
                        assert committed == [200] and len(rider_transition_requests) == before_recovery_writes
                        rider_page.context.unroute(completion_route, lose_committed_ack)
                        statuses.append(200)
                        rider_otp_proof = {"order_id":order_id, "delivery_id":delivery_id, "server_statuses":statuses, "confirmation_above_notifications":True, "body_only_code":True, "leading_zeros_preserved":True, "rejected_money_unchanged":True, "protected_monetary_tables":list(original_money), "mobile_widths":[320,390], "real_commit_with_lost_ack":True, "accepted_completion_requests":1, "recovered_by_get_without_replay":True, "pending_notice_survived_reload":True, "catalogue_recovery_outside_filter":True, "get_and_local_retirement_separate":True, "no_otp_or_notes_in_reminder":True}
                    expect(
                        rider_page.get_by_text("Orden: " + state_value, exact=True)
                    ).to_be_visible(timeout=20000)
                rider_page.set_viewport_size({"width": 390, "height": 844})
                rider_page.screenshot(
                    path=str(out / "rider-completed-mobile.png"),
                    full_page=True,
                    animations="disabled",
                )
                assert rider_page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth+1"
                )
                passed(
                    "rider completes pickup, route and OTP delivery after rejecting missing and wrong codes without monetary writes, including mobile confirmation and receipt"
                )
            else:
                advance(delivery_id)
                current_order = call(operator, operations, "GET", "/orders/" + order_id)
                assert current_order["status"] == "EN_RUTA"
                if index == 1:
                    sql(
                        "UPDATE deliveries SET proof_type='OTP', proof_otp='001234' WHERE id='"
                        + delivery_id
                        + "'"
                    )
                    admin.goto(
                        base + "/manager/operations/orders",
                        wait_until="domcontentloaded",
                    )
                    search = admin.get_by_role(
                        "textbox", name="Buscar órdenes", exact=True
                    )
                    search.fill(current_order.get("external_id") or order_id)
                    admin.get_by_role(
                        "button", name="Consultar filtros", exact=True
                    ).click()
                    admin.get_by_role("button", name="ENTREGADO", exact=True).click()
                    dialog = admin.get_by_role("dialog")

                    def status_response(response):
                        return (
                            "/orders/" + order_id + "/status" in response.url
                            and response.request.method == "PATCH"
                        )

                    with admin.expect_response(status_response) as missing_otp:
                        dialog.get_by_role(
                            "button", name="Confirmar entrega", exact=True
                        ).click()
                    assert missing_otp.value.status == 400
                    expect(dialog.get_by_role("alert")).to_contain_text(
                        "Código OTP requerido o incorrecto"
                    )
                    assert (
                        sql(
                            "SELECT status::text FROM orders WHERE id='"
                            + order_id
                            + "'"
                        )
                        == "EN_RUTA"
                    )
                    otp = dialog.get_by_label("OTP de entrega (si corresponde)")
                    otp.fill("999999")
                    with admin.expect_response(status_response) as wrong_otp:
                        dialog.get_by_role(
                            "button", name="Confirmar entrega", exact=True
                        ).click()
                    assert wrong_otp.value.status == 400
                    expect(dialog.get_by_role("alert")).to_contain_text(
                        "Código OTP requerido o incorrecto"
                    )
                    assert (
                        sql(
                            "SELECT status::text FROM orders WHERE id='"
                            + order_id
                            + "'"
                        )
                        == "EN_RUTA"
                    )
                    admin.set_viewport_size({"width": 390, "height": 844})
                    otp.fill("001234")
                    admin.screenshot(
                        path=str(out / "manager-delivery-otp-mobile.png"),
                        animations="disabled",
                    )
                    with admin.expect_response(status_response) as accepted_otp:
                        dialog.get_by_role(
                            "button", name="Confirmar entrega", exact=True
                        ).click()
                    assert accepted_otp.value.status == 200
                    assert "otp_code" not in accepted_otp.value.url
                    assert accepted_otp.value.request.post_data_json == {
                        "otp_code": "001234"
                    }
                    expect(dialog).to_have_count(0)
                    notice = admin.get_by_text(
                        "Entrega registrada correctamente.", exact=True
                    )
                    expect(notice).to_be_visible()
                    assert notice.evaluate(
                        "el => el.getBoundingClientRect().top > innerHeight / 2"
                    )
                    admin.set_viewport_size({"width": 1440, "height": 1000})
                    passed(
                        "manager completes a real order with JSON OTP after rejecting missing and wrong codes"
                    )
                else:
                    call(
                        rider_page,
                        own,
                        "POST",
                        "/deliveries/" + delivery_id + "/complete",
                        data={"customer_name_received": "Prueba"},
                    )
            order = call(operator, operations, "GET", "/orders/" + order_id)
            assert (
                order["status"] == "ENTREGADO"
                and order["delivery"]["status"] == "COMPLETADA"
            )
            frozen = bonus_snapshot(delivery_id)
            assert (
                frozen["locked_bonus_amount"] == "2.50"
                and frozen["currency"] == frozen["currency_recorded"] == "USD"
            )
            completed_snapshots.append(frozen)
            call(
                rider_page,
                own,
                "POST",
                "/deliveries/" + delivery_id + "/complete",
                expected=400,
                data={},
            )
            assert (
                bonus_snapshot(delivery_id)["locked_bonus_amount"]
                == frozen["locked_bonus_amount"]
            )
        passed(
            "new success snapshots preserve exact USD in both order and delivery closure paths"
        )
        passed(
            "four completed orders agree with their deliveries; completion replay cannot pay twice"
        )

        for cause, reward in [
            ("COMERCIO_CERRADO", Decimal("1")),
            ("REPARTIDOR_ERROR_PROPIO", Decimal("0")),
        ]:
            order_id = create_order()
            delivery_id = assigned(order_id)
            if cause == "COMERCIO_CERRADO":
                rider_page.goto(
                    base + "/rider/my-orders/" + order_id, wait_until="domcontentloaded"
                )
                rider_page.get_by_role(
                    "button", name="Recolectar Pedido", exact=True
                ).click()
                expect(
                    rider_page.get_by_text("Orden: RECOLECTADO", exact=True)
                ).to_be_visible(timeout=20000)
                rider_page.get_by_role(
                    "button", name="Reportar Fallo", exact=True
                ).click()
                dialog = rider_page.get_by_role(
                    "dialog", name="Reportar Entrega Fallida"
                )
                expect(dialog).to_be_visible()
                expect(
                    dialog.get_by_role("button", name="Confirmar Reporte")
                ).to_be_disabled()
                dialog.get_by_role(
                    "combobox", name=re.compile("Causa del fallo")
                ).select_option(cause)
                rider_page.screenshot(
                    path=str(out / "rider-pickup-failure-mobile.png"),
                    full_page=True,
                    animations="disabled",
                )
                with rider_page.expect_response(
                    lambda response: response.url.endswith(
                        "/deliveries/" + delivery_id + "/fail"
                    )
                    and response.request.method == "POST"
                ) as report:
                    dialog.get_by_role(
                        "button", name="Confirmar Reporte", exact=True
                    ).click()
                assert report.value.status == 200
                failed = report.value.json()
                expect(
                    rider_page.get_by_text("Orden: FALLIDO", exact=True)
                ).to_be_visible(timeout=20000)
                assert not failed.get("left_pickup_at")
            else:
                advance(delivery_id)
                failed = call(
                    rider_page,
                    own,
                    "POST",
                    "/deliveries/" + delivery_id + "/fail",
                    data={"failure_cause": cause},
                )
            assert failed["status"] == "FALLIDA" and failed["is_bonificable"] == (
                reward > 0
            )
            if reward > 0:
                assert Decimal(str(failed["locked_bonus_amount"])) == reward
            else:
                assert failed["locked_bonus_amount"] is None
                assert failed["locked_bonus_type"] is None
            frozen = bonus_snapshot(delivery_id)
            assert frozen["currency"] == ("USD" if reward > 0 else None)
            assert frozen["locked_bonus_amount"] == ("1.00" if reward > 0 else None)

            assert (
                call(operator, operations, "GET", "/orders/" + order_id)["status"]
                == "FALLIDO"
            )
            call(
                rider_page,
                own,
                "POST",
                "/deliveries/" + delivery_id + "/complete",
                expected=400,
                data={},
            )
        passed(
            "a closed business is reported from pickup in the real UI; its bonus is exact, rider-caused failure earns zero and neither can become success"
        )

        passed(
            "failed bonus snapshots record their own USD; nonbonifiable failures do not invent a unit"
        )
        admin.goto(
            base + "/manager/operations/rider-audit/" + rider_id,
            wait_until="domcontentloaded",
        )
        audit = admin.get_by_role("region", name="Auditoría confirmada")
        expect(audit).to_be_visible(timeout=30000)
        deliveries_panel = admin.get_by_role(
            "region", name="Entregas registradas del repartidor", exact=True
        )
        expect(
            deliveries_panel.get_by_text("2,50 USD", exact=True).first
        ).to_be_visible()
        expect(deliveries_panel.get_by_text("1,00 USD", exact=True)).to_be_visible()
        with admin.expect_download() as exported:
            admin.get_by_role("button", name="Exportar tablas CSV", exact=True).click()
        csv_file = out / "new-bonus-usd-snapshots.csv"
        exported.value.save_as(str(csv_file))
        rows = list(
            csv.DictReader(io.StringIO(csv_file.read_text(encoding="utf-8-sig")))
        )
        bonus_rows = [
            r
            for r in rows
            if r["clase_registro"] == "deliveries" and r["bono_conservado"]
        ]
        assert len(bonus_rows) == 5 and all(
            r["moneda"] == r["moneda_original"] == "USD" for r in bonus_rows
        )
        admin.screenshot(
            path=str(out / "new-bonus-usd-desktop.png"),
            full_page=True,
            animations="disabled",
        )
        admin.set_viewport_size({"width": 390, "height": 844})
        admin.wait_for_function(
            "document.querySelector('aside').getBoundingClientRect().right <= 1"
        )
        deliveries_panel.get_by_text(
            "2,50 USD", exact=True
        ).first.scroll_into_view_if_needed()
        expect(
            deliveries_panel.get_by_text("2,50 USD", exact=True).first
        ).to_be_in_viewport()
        assert admin.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        admin.screenshot(
            path=str(out / "new-bonus-usd-mobile.png"), animations="disabled"
        )
        admin.set_viewport_size({"width": 1440, "height": 1050})
        passed(
            "real audit and CSV show the stored USD bonus unit on desktop and mobile without labelling absent historical units"
        )
        cancelled_order = create_order()
        cancelled_delivery = assigned(cancelled_order)
        call(
            operator,
            operations,
            "PATCH",
            "/orders/" + cancelled_order + "/cancel",
            expected=403,
            data={"reason": "Solo gerencia"},
        )
        call(
            admin,
            staff,
            "PATCH",
            "/orders/" + cancelled_order + "/cancel",
            data={"reason": "Cierre de laboratorio"},
        )
        call(
            rider_page,
            own,
            "POST",
            "/deliveries/" + cancelled_delivery + "/start",
            expected=409,
            data={},
        )
        passed(
            "operator cancellation is denied; administrative cancellation prevents further delivery progress"
        )

        def balance():
            return call(rider_page, own, "GET", "/payouts/balance")

        assert Decimal(str(balance()["available"])) == Decimal("11")
        passed(
            "real earned balance is 4 delivery bonuses plus 1 failed-attempt bonus, with no seeded funds"
        )
        # The form uses only funds earned above. Never seed monetary income.
        rider_page.set_viewport_size({"width": 1440, "height": 1050})
        exact = call(rider_page, own, "GET", "/payouts/balance/exact")
        assert (
            exact["available"] == "11.00" and exact["user_id"] == identity_rider["id"]
        )
        remaining, reset = budget[rate_key(own, "/payouts/balance/exact")]
        if remaining < 15 and reset > time.time():
            time.sleep(min(60, reset - time.time() + 0.25))
        financial_reads, form_posts, lost = [], [], {}

        def track_withdrawal(request):
            if "/api/v1/payouts/" in request.url and request.method == "GET":
                financial_reads.append(request.url)
            if (
                request.url.endswith("/api/v1/payouts/request")
                and request.method == "POST"
            ):
                form_posts.append(request.post_data_json)

        rider_page.on("request", track_withdrawal)
        rider_page.goto(
            base + "/rider/earnings/withdraw", wait_until="domcontentloaded"
        )
        amount_field = rider_page.get_by_label("Monto a Retirar", exact=True)
        expect(amount_field).to_be_visible(timeout=30000)
        expect(rider_page.get_by_text("USD 11,00", exact=True).first).to_be_visible()
        assert financial_reads and all(
            "/payouts/balance/exact" in url for url in financial_reads
        )
        passed(
            "real withdrawal form reads the exact owner balance and keeps decimal input as text"
        )
        amount_field.fill("10.001")
        rider_page.get_by_role(
            "button", name="Enviar solicitud de retiro", exact=True
        ).click()
        expect(
            rider_page.get_by_text(re.compile("Usa un monto con hasta dos decimales"))
        ).to_be_visible()
        assert not form_posts
        passed("three-decimal input is refused before saving or posting a withdrawal")
        amount_field.fill("10,01")
        rider_page.get_by_label("Últimos 4 dígitos (Opcional)", exact=True).fill("1234")
        rider_page.evaluate("document.activeElement?.blur()")
        rider_page.get_by_role(
            "heading", name="Solicitar Retiro", exact=True
        ).scroll_into_view_if_needed()
        expect(
            rider_page.get_by_role("heading", name="Solicitar Retiro", exact=True)
        ).to_be_in_viewport()
        rider_page.screenshot(
            path=str(out / "withdraw-exact-desktop.png"), animations="disabled"
        )
        rider_page.set_viewport_size({"width": 390, "height": 844})
        rider_page.wait_for_function(
            "document.querySelector('aside').getBoundingClientRect().right<=1"
        )
        rider_page.evaluate("document.activeElement?.blur()")
        rider_page.get_by_role(
            "heading", name="Solicitar Retiro", exact=True
        ).scroll_into_view_if_needed()
        expect(
            rider_page.get_by_role("heading", name="Solicitar Retiro", exact=True)
        ).to_be_in_viewport()
        assert rider_page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        rider_page.screenshot(
            path=str(out / "withdraw-exact-mobile.png"),
            full_page=True,
            animations="disabled",
        )
        passed(
            "colorful withdrawal form remains readable on mobile without horizontal overflow"
        )

        def lose_confirmation(route):
            response = route.fetch()
            assert response.status == 201
            lost["reply"] = response.json()
            route.abort("failed")

        rider_page.route("**/api/v1/payouts/request", lose_confirmation)
        rider_page.get_by_role(
            "button", name="Enviar solicitud de retiro", exact=True
        ).click()
        expect(
            rider_page.get_by_text("Error al procesar. Intenta más tarde.", exact=True)
        ).to_be_visible(timeout=30000)
        assert len(form_posts) == 1
        request = form_posts[0]
        first_key = request["idempotency_key"]
        assert re.fullmatch(r"[0-9a-f-]{36}", first_key)
        assert (
            request["amount"] == "10.01"
            and request["currency"] == "USD"
            and request["method"] == "TRANSFERENCIA"
        )
        payout = lost["reply"]
        assert (
            payout["requested_by_user_id"] == identity_rider["id"]
            and payout["rider_id"] == rider_id
        )
        assert (
            sql("SELECT amount::text FROM payouts WHERE id='" + payout["id"] + "'")
            == "10.01"
        )
        passed(
            "decimal comma posts canonical 10.01 text and PostgreSQL reserves precisely 1001 cents"
        )
        notice_id = sql(
            "SELECT id::text FROM notification_logs WHERE payout_id='"
            + payout["id"]
            + "' AND template_code='payout_solicitado' AND channel='IN_APP'"
        )
        inbox = call(rider_page, own, "GET", "/notifications/inbox?size=100")
        assert sum(item["id"] == notice_id for item in inbox["items"]) == 1
        rider_page.get_by_role("button", name="Notificaciones", exact=True).click()
        expect(
            rider_page.get_by_text(
                "La solicitud de retiro por 10.01 USD se registró.", exact=True
            )
        ).to_be_visible()
        rider_page.screenshot(
            path=str(out / "payout-inbox-mobile.png"), animations="disabled"
        )
        assert_notification_preview(rider_page)
        rider_page.get_by_role("button", name="Notificaciones", exact=True).click()
        passed(
            "atomic withdrawal receipt is visible once in the real mobile notification bell"
        )
        storage_key = "delivery360-withdrawal-v1:" + identity_rider["id"]
        saved = rider_page.evaluate(
            "key => JSON.parse(sessionStorage.getItem(key))", storage_key
        )
        assert (
            saved["key"] == first_key
            and saved["amountCents"] == 1001
            and saved["version"] == 1
        )
        expect(
            rider_page.get_by_role(
                "button", name="Reintentar misma solicitud", exact=True
            )
        ).to_be_enabled()
        passed(
            "a lost real server confirmation preserves the original v1 intent and key"
        )
        rider_page.unroute("**/api/v1/payouts/request")
        rider_page.route(
            "**/api/v1/payouts/balance/exact",
            lambda route: route.fulfill(
                status=503,
                content_type="application/json",
                body='{"detail":"Synthetic read outage"}',
            ),
        )
        rider_page.reload(wait_until="domcontentloaded")
        expect(
            rider_page.get_by_role("heading", name="Solicitud encontrada", exact=True)
        ).to_be_visible(timeout=30000)
        expect(rider_page.get_by_text("USD 10,01", exact=True)).to_be_visible()
        assert (
            rider_page.evaluate("key => sessionStorage.getItem(key)", storage_key)
            is None
        )
        assert len(form_posts) == 1
        passed(
            "reload recovers the same confirmed USD request even when exact balance is unavailable, without another POST"
        )
        rider_page.unroute("**/api/v1/payouts/balance/exact")
        assert (
            sql(
                "SELECT count(*) FROM payouts WHERE idempotency_key='" + first_key + "'"
            )
            == "1"
        )
        passed(
            "recovery leaves exactly one reserved request and never invents a second key"
        )
        rider_page.remove_listener("request", track_withdrawal)
        rider_page.set_viewport_size({"width": 1440, "height": 1050})
        payouts.append(payout["id"])
        checkpoint()
        replay = call(
            rider_page, own, "POST", "/payouts/request", expected=201, data=request
        )
        assert replay["id"] == payout["id"]
        assert Decimal(str(balance()["available"])) == Decimal("0.99")
        call(
            rider_page,
            own,
            "POST",
            "/payouts/request",
            expected=400,
            data={"amount": 10, "idempotency_key": "lifecycle-overdraw-" + run},
        )
        call(
            admin,
            staff,
            "PATCH",
            "/payouts/" + payout["id"] + "/reject",
            data={"reason": "Prueba de liberación de reserva"},
        )
        assert Decimal(str(balance()["available"])) == 11
        assert (
            sql(
                "SELECT count(*) FROM notification_logs WHERE payout_id='"
                + payout["id"]
                + "' AND channel='IN_APP'"
            )
            == "2"
        )
        reject_id = sql(
            "SELECT id::text FROM notification_logs WHERE payout_id='"
            + payout["id"]
            + "' AND template_code='payout_rechazado' AND channel='IN_APP'"
        )
        assert any(
            item["id"] == reject_id
            for item in call(rider_page, own, "GET", "/notifications/inbox?size=100")[
                "items"
            ]
        )
        passed(
            "rejection preserves one requested receipt and one own-account rejection receipt"
        )
        passed(
            "payout replay preserves one reservation; overdraft is denied and rejection releases the full reservation"
        )

        payout = call(
            rider_page,
            own,
            "POST",
            "/payouts/request",
            expected=201,
            data={"amount": 10, "idempotency_key": "lifecycle-approve-" + run},
        )
        payouts.append(payout["id"])
        checkpoint()
        result = call(admin, staff, "PATCH", "/payouts/" + payout["id"] + "/approve")
        assert result["status"] == "EN_PROCESO"
        assert Decimal(str(balance()["available"])) == 1
        call(
            admin, staff, "PATCH", "/payouts/" + payout["id"] + "/approve", expected=400
        )
        assert Decimal(str(balance()["available"])) == 1
        approve_id = sql(
            "SELECT id::text FROM notification_logs WHERE payout_id='"
            + payout["id"]
            + "' AND template_code='payout_aprobado' AND channel='IN_APP'"
        )
        approved_notice = next(
            item
            for item in call(rider_page, own, "GET", "/notifications/inbox?size=100")[
                "items"
            ]
            if item["id"] == approve_id
        )
        assert (
            "10.00 USD" in approved_notice["body"]
            and "no confirma una transferencia bancaria" in approved_notice["body"]
        )
        assert (
            sql(
                "SELECT count(*) FROM notification_logs WHERE payout_id='"
                + payout["id"]
                + "' AND template_code='payout_aprobado' AND channel='IN_APP'"
            )
            == "1"
        )
        passed(
            "approval receipt preserves exact USD and is not duplicated by a repeated decision"
        )
        receipts = call(rider_page, own, "GET", "/financial/riders/me/earnings")[
            "items"
        ]
        assert len(receipts) == 6 and not any(
            row.get("is_fallback") for row in receipts
        )
        credits = sum(
            Decimal(str(row["amount"]))
            for row in receipts
            if row["transaction_type"] != "RETIRO"
        )
        debits = sum(
            Decimal(str(row["amount"]))
            for row in receipts
            if row["transaction_type"] == "RETIRO"
        )
        assert credits == 11 and debits == 10
        assert len({row["idempotency_key"] for row in receipts}) == 6
        passed(
            "administrative approval posts one withdrawal; ledger reconciles 11 earned - 10 withdrawn = 1 available"
        )
        assert all(row["currency"] == "USD" for row in receipts)
        assert balance()["currency"] == "USD" and payout["currency"] == "USD"
        passed("new delivery earnings and withdrawal receipts explicitly preserve USD")

        # Deliberately unknown-unit synthetic fixtures, never a conversion/backfill.
        # The marker and real API identity were checked before any SQL writes.
        unknown_entry, unknown_payout = str(uuid4()), str(uuid4())
        sql(
            "INSERT INTO financials (id,rider_id,currency_code,amount,balance_before,balance_after,transaction_type,status,description,source_type,created_at) VALUES ('"
            + unknown_entry
            + "','"
            + rider_id
            + "',NULL,1000,0,1000,'INGRESO','PROCESADO','DATO SINTETICO: moneda no verificada','TEST_UNVERIFIED_CURRENCY',NOW())"
        )
        sql(
            "INSERT INTO payouts (id,rider_id,currency_code,amount,status,method,requested_at,requested_by_user_id) VALUES ('"
            + unknown_payout
            + "','"
            + rider_id
            + "',NULL,1000,'PENDIENTE','TRANSFERENCIA',NOW(),'"
            + identity_rider["id"]
            + "')"
        )
        after_unknown = balance()
        assert Decimal(str(after_unknown["available"])) == 1
        assert (
            after_unknown["unverified_financial_count"] == 1
            and after_unknown["unverified_payout_count"] == 1
        )
        call(
            rider_page,
            own,
            "POST",
            "/payouts/request",
            expected=400,
            data={"amount": 10, "idempotency_key": "unknown-funds-" + run},
        )
        call(
            admin,
            staff,
            "PATCH",
            "/payouts/" + unknown_payout + "/approve",
            expected=409,
        )
        passed(
            "unknown-unit income and reservations neither fund nor debit the real USD account"
        )

        rider_page.goto(base + "/rider/earnings", wait_until="domcontentloaded")
        expect(
            rider_page.get_by_role("heading", name="Mis Ganancias", exact=True)
        ).to_be_visible(timeout=20000)
        expect(
            rider_page.get_by_text(
                "1 movimientos anteriores requieren revisión de moneda.", exact=True
            )
        ).to_be_visible()
        expect(
            rider_page.get_by_text(
                "1 retiros anteriores conservan su moneda sin verificar.", exact=True
            )
        ).to_be_visible()
        expect(
            rider_page.get_by_role("button", name="Solicitar Retiro", exact=True)
        ).to_be_disabled()
        rider_page.set_viewport_size({"width": 390, "height": 844})
        rider_page.screenshot(
            path=str(out / "usd-earnings-mobile.png"),
            full_page=True,
            animations="disabled",
        )
        assert rider_page.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        )
        admin.goto(
            base + "/manager/financial/payouts/" + unknown_payout,
            wait_until="domcontentloaded",
        )
        expect(
            admin.get_by_role("button", name="Aprobar retiro", exact=True)
        ).to_be_disabled(timeout=20000)
        passed(
            "real colorful rider UI separates unverified history and staff cannot approve an unknown-unit withdrawal"
        )
        assert (
            sql(
                "SELECT amount::text || ':' || balance_before::text || ':' || balance_after::text FROM financials WHERE id='"
                + unknown_entry
                + "'"
            )
            == "1000.00:0.00:1000.00"
        )
        call(rider_page, own, "PATCH", "/riders/" + rider_id + "/online?online=false")
        for context in contexts:
            context.close()
        browser.close()
    assert not errors, errors
    passed(
        "zero JavaScript exceptions; user actions use real authenticated endpoints and unknown-unit fixtures are explicitly synthetic"
    )
    # Keep the test-only continuation outside uploaded browser artifacts.
    # Unique names and O_EXCL preserve earlier runs; permissions are 0600.
    local_test.write_private(
        local_test.STATE / ("lifecycle-rider-" + run + ".json"),
        json.dumps(
            {
                "instance": state["instance"],
                "run": run,
                "rider_id": rider_id,
                "account": account,
            }
        ),
    )
    (out / "results.json").write_text(
        json.dumps(
            {
                "checks": checks,
                "errors": errors,
                "run": run,
                "rider_id": rider_id,
                "created_order_ids": orders,
                "payout_ids": payouts,
                "currency": "USD",
                "rider_otp_proof": rider_otp_proof,
                "unverified_currency_fixture_ids": [unknown_entry, unknown_payout],
                "earned": "11.00",
                "withdrawal_posted": "10.00",
                "available": "1.00",
                "bank_transfer_performed": False,
                "external_messages_sent": False,
                "mode": "real isolated laboratory; administrative accounting, no bank settlement",
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
