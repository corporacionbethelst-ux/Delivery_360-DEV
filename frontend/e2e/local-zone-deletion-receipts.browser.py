"""Real zone deletion receipt retained for backup, with original rows preserved."""

import argparse, json, re, sys, time
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID, uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES, verify_target
from playwright.sync_api import sync_playwright, expect


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--artifacts-dir", type=Path, required=True)
    p.add_argument("--wait-request-window", action="store_true")
    a = p.parse_args()
    tool = Recovery()
    verify_target(tool)
    if a.wait_request_window:
        for _ in range(61):
            time.sleep(1)
    a.artifacts_dir.mkdir(parents=True, exist_ok=True)
    accounts = json.loads(local_test.ACCOUNTS.read_text())
    base = "http://localhost:" + str(tool.source["web_port"])
    api = "http://localhost:" + str(tool.source["api_port"]) + "/api/v1"
    tables = OPERATIONAL_TABLES | {"audit_logs"}
    before = tool.source_tables()
    assert tables <= before.keys()
    before = {k: before[k] for k in sorted(tables)}
    receipt_before = tool.source_sql(
        "SELECT count(*)::text||':'||md5(coalesce(string_agg(to_jsonb(t)::text,'' ORDER BY to_jsonb(t)::text),'')) FROM zone_deletion_receipts t"
    )
    checks = []
    errors = []
    writes = []
    rejected = []
    screens = []
    owner = None
    target = None
    key = None

    def passed(text):
        checks.append(text)
        print("passed:", text, flush=True)

    passed(
        "owned marked lab and original operational hashes captured before the receipt fixture"
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=a.chromium, args=["--no-sandbox", "--disable-dev-shm-usage"]
        )

        def login(role):
            c = browser.new_context(
                viewport=dict(width=390, height=844),
                locale="es-VE",
                timezone_id="America/Caracas",
                reduced_motion="reduce",
                service_workers="block",
            )
            c.set_default_timeout(20000)
            account = accounts[role]
            r = c.request.post(
                api + "/auth/login",
                form=dict(username=account["email"], password=account["password"]),
                max_redirects=0,
            )
            assert r.status == 200
            pair = r.json()
            headers = {"Authorization": "Bearer " + pair["access_token"]}
            me = c.request.get(api + "/auth/me", headers=headers, max_redirects=0)
            assert me.status == 200 and me.json()["role"] == role
            ident = me.json()["id"]
            assert str(UUID(ident)) == ident
            c.add_cookies(
                [dict(name="auth-token", value=pair["access_token"], url=base)]
            )
            c.add_init_script(
                "localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"
                + json.dumps(pair["access_token"])
                + ");localStorage.setItem('refresh_token',"
                + json.dumps(pair["refresh_token"])
                + ");"
            )

            def guard(route):
                q = route.request
                u = urlparse(q.url)
                path = u.path.rstrip("/")
                if u.hostname not in ("localhost", "127.0.0.1") or u.port not in (
                    tool.source["web_port"],
                    tool.source["api_port"],
                ):
                    rejected.append("external")
                    route.abort()
                    return
                if (
                    path.startswith("/api/v1/")
                    and q.method not in ("GET", "OPTIONS")
                    and path
                    not in (
                        "/api/v1/auth/login",
                        "/api/v1/auth/refresh",
                        "/api/v1/auth/logout",
                        "/api/v1/notifications/read",
                        "/api/v1/notifications/read-all",
                    )
                ):
                    valid = (
                        role == "SUPERADMIN"
                        and target is not None
                        and key is not None
                        and q.method == "POST"
                        and path == f"/api/v1/zones/{target}/deletion-requests/{key}"
                        and q.post_data is None
                    )
                    (writes if valid else rejected).append(
                        dict(method=q.method, path=path)
                    )
                    if not valid:
                        route.abort()
                        return
                route.continue_()

            c.route("**/*", guard)
            page = c.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            return c, page, headers, ident

        c, page, headers, owner = login("SUPERADMIN")
        name = "Comprobante202 " + uuid4().hex[:10]
        code = "R" + uuid4().hex[:10].upper()
        r = c.request.post(
            api + "/zones",
            headers=headers,
            data=dict(
                name=name,
                code=code,
                estimated_time_min=30,
                is_active=True,
                is_priority=False,
                color_hex="#a855f7",
            ),
            max_redirects=0,
        )
        assert r.status in (200, 201), r.status
        target = r.json()["id"]
        assert str(UUID(target)) == target
        passed(
            "real SUPERADMIN owns an explicitly marked disposable zone; original zones unchanged"
        )
        page.goto(base + "/manager/fleet/zones", wait_until="domcontentloaded")
        expect(
            page.get_by_role("article", name="Zona " + name, exact=True)
        ).to_be_visible()
        page.get_by_role("button", name="Eliminar zona " + name, exact=True).click()
        d = page.get_by_role("dialog")
        key = d.get_by_label("Clave del comprobante", exact=True).input_value()
        assert str(UUID(key)) == key and UUID(key).version == 4 and not writes
        file = "receipt-ready-390.png"
        page.screenshot(path=str(a.artifacts_dir / file), animations="disabled")
        screens.append(file)
        passed("request key is visible before the single conditional deletion POST")
        d.get_by_role("button", name="Sí, eliminar", exact=True).evaluate(
            "b=>{b.click();b.click();}"
        )
        expect(
            d.get_by_role("heading", name="Resultado confirmado", exact=True)
        ).to_be_visible()
        assert len(writes) == 1 and writes[0]["method"] == "POST"
        count = tool.source_sql(
            f"SELECT count(*) FROM zone_deletion_receipts WHERE actor_id='{owner}'::uuid AND request_key='{key}'::uuid AND zone_id='{target}'::uuid"
        )
        assert count == "1"
        assert (
            tool.source_sql(f"SELECT count(*) FROM zones WHERE id='{target}'::uuid")
            == "0"
        )
        passed(
            "one real receipt and one keyed POST confirm the deleted fixture, without legacy DELETE or replay"
        )
        file = "receipt-confirmed-390.png"
        page.screenshot(path=str(a.artifacts_dir / file), animations="disabled")
        screens.append(file)
        d.get_by_role("button", name="Actualizar catálogo", exact=True).click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        c.close()
        c, page, headers, reopened_owner = login("SUPERADMIN")
        assert reopened_owner == owner
        page.goto(base + "/manager/fleet/zones", wait_until="domcontentloaded")
        page.get_by_role(
            "button", name="Consultar comprobante de eliminación", exact=True
        ).click()
        d = page.get_by_role("dialog")
        d.get_by_label("Clave a consultar", exact=True).fill(key)
        d.get_by_role("button", name="Buscar comprobante", exact=True).evaluate(
            "b=>{b.click();b.click();}"
        )
        expect(
            d.get_by_role("status", name="Comprobante de eliminación verificado")
        ).to_contain_text(target)
        assert len(writes) == 1
        passed(
            "standalone lookup after a new login recovers the actor-owned receipt without resending deletion"
        )
        file = "receipt-lookup-390.png"
        page.screenshot(path=str(a.artifacts_dir / file), animations="disabled")
        screens.append(file)
        c.close()
        foreign, page, _, other = login("GERENTE")
        assert other != owner
        page.goto(base + "/manager/fleet/zones", wait_until="domcontentloaded")
        page.get_by_role(
            "button", name="Consultar comprobante de eliminación", exact=True
        ).click()
        d = page.get_by_role("dialog")
        d.get_by_label("Clave a consultar", exact=True).fill(key)
        d.get_by_role("button", name="Buscar comprobante", exact=True).click()
        expect(d.get_by_role("alert")).to_contain_text(
            "No hay un comprobante disponible"
        )
        expect(d).not_to_contain_text("Eliminación confirmada por comprobante")
        assert len(writes) == 1
        passed(
            "a different real manager cannot read the owner receipt or obtain a false confirmation"
        )
        file = "receipt-foreign-390.png"
        page.screenshot(path=str(a.artifacts_dir / file), animations="disabled")
        screens.append(file)
        foreign.close()
        browser.close()
    after = tool.source_tables()
    receipt_excluding_fixture = tool.source_sql(
        "SELECT count(*)::text||':'||md5(coalesce(string_agg(to_jsonb(t)::text,'' ORDER BY to_jsonb(t)::text),'')) FROM zone_deletion_receipts t WHERE NOT (actor_id='"
        + owner
        + "'::uuid AND request_key='"
        + key
        + "'::uuid)"
    )
    assert receipt_excluding_fixture == receipt_before
    assert all(after[t] == before[t] for t in tables if t != "zone_deletion_receipts")
    assert not errors and not rejected
    passed(
        "all original protected hashes retained; only the immutable fixture receipt remains for the recovery rehearsal"
    )
    (a.artifacts_dir / "results.json").write_text(
        json.dumps(
            dict(
                checks=checks,
                page_errors=errors,
                writes=writes,
                rejected_writes=rejected,
                screenshots=screens,
                fixture_zone_id=target,
                retained_receipt_key=key,
                receipt_actor_id=owner,
                retained_zone_deletion_receipt=True,
                original_protected_data_unchanged=True,
                original_snapshot_before=before,
                original_snapshot_after={t: after[t] for t in sorted(tables)},
                original_receipt_digest_before=receipt_before,
                original_receipt_digest_after_excluding_fixture=receipt_excluding_fixture,
                receipt_fixture_only_added=True,
                protected_table_count=len(tables),
                deleted_fixture_zone_absent=True,
            ),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
