"""Real production dashboard with synthetic API/GPS: ordering, uncertainty and layout."""

import argparse
import json
import time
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
    fixture = json.loads(
        (Path(__file__).parents[1] / "test-fixtures/rider-exact.json").read_text()
    )
    owner, rider = fixture["report"]["user_id"], fixture["report"]["rider_id"]
    checks, writes, rejected, errors, pending = [], [], [], [], []
    state = dict(hold=False, heartbeat_status=200, offline_status=200)

    def passed(name):
        checks.append(name)
        print("passed:", name, flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=args.chromium,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 1100},
            service_workers="block",
            locale="es-VE",
            reduced_motion="reduce",
        )
        context.set_default_timeout(15000)
        context.add_cookies([dict(name="auth-token", value="synthetic181", url=base)])
        context.add_init_script("""
          localStorage.setItem('app_version','1.2.1');
          localStorage.setItem('access_token','synthetic181');
          localStorage.setItem('refresh_token','synthetic-refresh181');
          const active = new Map(), retired = []; let nextId = 0;
          const point = (lat=0,lng=0) => ({coords:{latitude:lat,longitude:lng}});
          window.__presenceGPS = {
            created: [], cleared: [],
            emit() { for(const cb of active.values()) cb(point()); },
            late() { for(const cb of retired) cb(point()); },
          };
          Object.defineProperty(navigator,'geolocation',{configurable:true,value:{
            getCurrentPosition(success) { success(point()); },
            watchPosition(success) { const id=nextId++;active.set(id,success);retired.push(success);window.__presenceGPS.created.push(id);return id; },
            clearWatch(id) {active.delete(id);window.__presenceGPS.cleared.push(id);},
          }});
        """)
        context.route_web_socket("**/*", lambda socket: None)

        def intercept(route):
            request = route.request
            target = urlparse(request.url)
            path = target.path
            headers = {
                "access-control-allow-origin": base,
                "access-control-allow-headers": "authorization,content-type",
                "access-control-allow-methods": "GET,PATCH,OPTIONS",
            }
            if request.method == "OPTIONS":
                route.fulfill(status=204, headers=headers)
            elif path.endswith(("/auth/me", "/users/me")):
                route.fulfill(
                    json=dict(
                        id=owner,
                        role="REPARTIDOR",
                        is_active=True,
                        email="presence@example.test",
                        first_name="Prueba",
                        last_name="Local",
                    ),
                    headers=headers,
                )
            elif path == "/api/v1/riders/me":
                route.fulfill(
                    json=dict(id=rider, user_id=owner, status="ACTIVO", is_online=True),
                    headers=headers,
                )
            elif path == "/api/v1/financial/riders/me/report":
                route.fulfill(json=fixture["report"], headers=headers)
            elif path == "/api/v1/payouts/balance/exact":
                route.fulfill(json=fixture["balance"], headers=headers)
            elif path == "/api/v1/orders/my/overview":
                route.fulfill(
                    json=dict(
                        schema=1,
                        scope="own_operational_orders",
                        owner_rider_id=rider,
                        active_count=0,
                        delivered_today_count=0,
                        next_order=None,
                        timezone="America/Caracas",
                        period_start=fixture["report"]["today"] + "T04:00:00Z",
                        period_end=fixture["report"]["generated_at"],
                        generated_at=fixture["report"]["generated_at"],
                    ),
                    headers=headers,
                )
            elif (
                path == f"/api/v1/riders/{rider}/heartbeat"
                and request.method == "PATCH"
            ):
                payload = request.post_data_json
                assert payload == {"lat": 0, "lng": 0}
                writes.append(
                    dict(
                        kind="heartbeat",
                        payload=payload,
                        status=state["heartbeat_status"],
                    )
                )
                if state["hold"]:
                    pending.append(route)
                else:
                    route.fulfill(
                        status=state["heartbeat_status"],
                        json=(
                            {"status": "ok"}
                            if state["heartbeat_status"] == 200
                            else {"detail": "PRIVATE_INTERNAL_VALUE"}
                        ),
                        headers=headers,
                    )
            elif path == f"/api/v1/riders/{rider}/online" and request.method == "PATCH":
                assert target.query == "online=false"
                writes.append(
                    dict(
                        kind="offline",
                        query=target.query,
                        status=state["offline_status"],
                    )
                )
                route.fulfill(
                    status=state["offline_status"],
                    json=(
                        {"is_online": False}
                        if state["offline_status"] == 200
                        else {"detail": "PRIVATE_INTERNAL_VALUE"}
                    ),
                    headers=headers,
                )
            elif request.method not in ("GET", "OPTIONS"):
                rejected.append(dict(path=path, method=request.method))
                route.abort()
            elif path == "/api/v1/orders":
                route.fulfill(json=[], headers=headers)
            elif path == "/api/v1/notifications/inbox":
                route.fulfill(json={"items": [], "unread_count": 0}, headers=headers)
            elif path.startswith("/api/") or target.netloc != urlparse(base).netloc:
                route.fulfill(json={}, headers=headers)
            else:
                route.continue_()

        context.route("**/*", intercept)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.clock.install()

        def elapse_heartbeat_interval():
            # Advance elapsed time explicitly; a wall-clock jump is not the contract.
            before = page.evaluate("performance.now()")
            page.clock.run_for(15000)
            assert page.evaluate("performance.now()") - before >= 15000

        page.goto(base + "/rider", wait_until="domcontentloaded")
        connect = page.get_by_role("button", name="Conectarse", exact=True)
        activate = page.get_by_role("button", name="Activar ubicación", exact=True)
        expect(activate).to_be_enabled()
        passed("verified_profile_before_location")
        assert not writes and page.evaluate("window.__presenceGPS.created") == []
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            expect(activate).to_be_enabled()
            page.screenshot(
                path=str(args.artifacts_dir / f"paused-{width}.png"),
                full_page=True,
                animations="disabled",
            )
        assert not writes and page.evaluate("window.__presenceGPS.created") == []
        passed("online_profile_observed_without_gps_or_writes")
        activate.click()
        disconnect = page.get_by_role("button", name="Desconectarse", exact=True)
        expect(disconnect).to_be_enabled()
        assert page.evaluate("window.__presenceGPS.created") == [0]
        assert writes == [
            dict(kind="heartbeat", payload={"lat": 0, "lng": 0}, status=200)
        ]
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(
            path=str(args.artifacts_dir / "online-390.png"),
            full_page=True,
            animations="disabled",
        )
        passed("confirmed_zero_coordinates_and_watch_zero")

        state["hold"] = True
        elapse_heartbeat_interval()
        page.evaluate("window.__presenceGPS.emit();window.__presenceGPS.emit()")
        deadline = time.monotonic() + 15
        while not pending and time.monotonic() < deadline:
            page.wait_for_timeout(20)
        assert len(pending) == 1 and len(writes) == 2
        disconnect.click()
        expect(
            page.get_by_role("button", name="Desconectando...", exact=True)
        ).to_be_disabled()
        assert not [w for w in writes if w["kind"] == "offline"]
        page.evaluate("window.__presenceGPS.late()")
        assert len(writes) == 2
        pending.pop().fulfill(json={"status": "ok"})
        state["hold"] = False
        expect(connect).to_be_enabled()
        assert [w["kind"] for w in writes] == ["heartbeat", "heartbeat", "offline"]
        assert page.evaluate("window.__presenceGPS.cleared") == [0]
        passed("one_pending_write_and_serialized_offline")

        connect.click()
        expect(disconnect).to_be_enabled()
        state["heartbeat_status"] = 429
        elapse_heartbeat_interval()
        count = len(writes)
        page.evaluate("window.__presenceGPS.emit()")
        modal = page.get_by_role(
            "alertdialog", name="Ubicación del repartidor", exact=True
        )
        expect(modal).to_be_visible()
        assert len(writes) == count + 1
        page.evaluate("for(let i=0;i<20;i++)window.__presenceGPS.emit()")
        page.wait_for_timeout(20)
        assert len(writes) == count + 1
        modal.get_by_role("button", name="Entendido").click()
        expect(modal).not_to_be_visible()
        state["heartbeat_status"] = 200
        with page.expect_response(
            lambda response: urlparse(response.url).path
            == f"/api/v1/riders/{rider}/heartbeat"
            and response.request.method == "PATCH"
            and response.status == 200
        ):
            elapse_heartbeat_interval()
            page.evaluate("window.__presenceGPS.emit()")
        expect(
            page.locator("p:visible").filter(has_text="Demasiadas solicitudes. Espera.")
        ).to_have_count(0)
        passed("429_reserves_cadence_without_callback_replays")

        state["offline_status"] = 503
        disconnect.click()
        modal = page.get_by_role(
            "alertdialog", name="Desconexión sin confirmar", exact=True
        )
        expect(modal).to_be_visible()
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            expect(modal).to_be_visible()
            page.wait_for_function("""() => {
              const el=document.querySelector('[role=alertdialog]');if(!el)return false;
              const r=el.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&Math.abs(r.x+r.width/2-innerWidth/2)<3&&Math.abs(r.y+r.height/2-innerHeight/2)<3;
            }""")
            assert modal.evaluate(
                """el => { const r=el.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&Math.abs(r.x+r.width/2-innerWidth/2)<3&&Math.abs(r.y+r.height/2-innerHeight/2)<3; }"""
            )
            page.screenshot(
                path=str(args.artifacts_dir / f"uncertain-modal-{width}.png"),
                full_page=True,
                animations="disabled",
            )
        assert "PRIVATE_INTERNAL_VALUE" not in page.locator("body").inner_text()
        passed("safe_centered_uncertainty_modal_320_390")
        modal.get_by_role("button", name="Entendido").click()
        retry = page.get_by_role("button", name="Reintentar desconexión", exact=True)
        expect(retry).to_be_enabled()
        expect(connect).to_have_count(0)
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            for control in (
                retry,
                page.get_by_role("button", name="Actualizar", exact=True),
            ):
                assert control.evaluate("""el => {
                  const r=el.getBoundingClientRect();if(r.width<40||r.height<40||r.left<0||r.right>innerWidth)return false;
                  const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
                  for(let n=walker.nextNode();n;n=walker.nextNode()) {if(!n.textContent.trim())continue;const range=document.createRange();range.selectNodeContents(n);if([...range.getClientRects()].some(t=>t.left<r.left-1||t.right>r.right+1||t.top<r.top-1||t.bottom>r.bottom+1))return false;}
                  const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return hit===el||el.contains(hit);
                }""")
            page.screenshot(
                path=str(args.artifacts_dir / f"uncertain-controls-{width}.png"),
                full_page=True,
                animations="disabled",
            )
        passed("uncertain_state_and_unclipped_retry_controls_320_390")
        state["offline_status"] = 200
        before = len(writes)
        retry.click()
        expect(connect).to_be_enabled()
        assert len(writes) == before + 1 and writes[-1]["kind"] == "offline"
        notice = page.get_by_text("Desconexión confirmada.", exact=True).last
        expect(notice).to_be_visible()
        assert notice.evaluate(
            "el=>{const r=el.closest('[data-sonner-toast]').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth+1&&r.bottom<=innerHeight&&r.top>innerHeight/2;}"
        )
        passed("explicit_retry_confirms_once_and_notifies_bottom_right")

        connect.click()
        expect(disconnect).to_be_enabled()
        before = len(writes)
        elapse_heartbeat_interval()
        page.evaluate(
            "localStorage.setItem('access_token','new-account181');localStorage.setItem('refresh_token','new-refresh181');window.__presenceGPS.late();window.__presenceGPS.emit();"
        )
        page.wait_for_timeout(20)
        assert len(writes) == before
        assert 2 in page.evaluate("window.__presenceGPS.cleared")
        passed("credential_change_retires_gps_before_old_account_http")
        assert [(w["kind"], w["status"]) for w in writes] == [
            ("heartbeat", 200),
            ("heartbeat", 200),
            ("offline", 200),
            ("heartbeat", 200),
            ("heartbeat", 429),
            ("heartbeat", 200),
            ("offline", 503),
            ("offline", 200),
            ("heartbeat", 200),
        ]
        assert not rejected and not errors
        (args.artifacts_dir / "results.json").write_text(
            json.dumps(
                dict(
                    synthetic_api=True,
                    synthetic_gps=True,
                    actual_production_page=True,
                    checks=checks,
                    writes=writes,
                    rejected_mutations=rejected,
                    page_errors=errors,
                    mobile_widths=[320, 390],
                ),
                indent=2,
            )
        )
        browser.close()


if __name__ == "__main__":
    main()
