"""Verify real OTP email, authenticated TLS and preserved original data on the QA lab."""

import argparse
import json
from pathlib import Path
import re
import sys
import time
import traceback
from urllib.parse import urlencode
from uuid import uuid4

if __package__:
    from . import local_test, local_mail
    from .mail_otp_fixture import SCRIPT
    from .local_acceptance import revision as validate_revision
    from .recovery import Recovery
    from .local_read_benchmark import OPERATIONAL_TABLES, verify_target
else:
    import local_test, local_mail
    from mail_otp_fixture import SCRIPT
    from local_acceptance import revision as validate_revision
    from recovery import Recovery
    from local_read_benchmark import OPERATIONAL_TABLES, verify_target


def exercise(out, *, wait_window=False, revision=None):
    validate_revision(revision)
    tool = Recovery()
    verify_target(tool)
    data = tool.source
    if local_mail.overlay_path(data) is not None:
        raise ValueError(
            "Desactiva explícitamente el correo local antes del ensayo automático"
        )
    if wait_window:
        for _ in range(61):
            time.sleep(1)
    protected = OPERATIONAL_TABLES | {
        "audit_logs",
        "vehicle_creation_receipts",
        "vehicle_change_receipts",
    }
    before = {k: v for k, v in tool.source_tables().items() if k in protected}
    assert len(before) == 30
    context = dict(
        instance=data["instance"],
        run=uuid4().hex,
        order_id=str(uuid4()),
        delivery_id=str(uuid4()),
    )
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    created = False
    checks = []
    setup = None
    teardown = None

    def fixture(action, **values):
        raw = local_mail.run(
            local_mail.command(data, tool.docker)
            + ["exec", "-T", "api", "python", "-c", SCRIPT],
            raw=json.dumps({**context, "action": action, **values}).encode(),
            timeout=30,
        )
        frames = [
            x[len(b"MAIL297:") :] for x in raw.splitlines() if x.startswith(b"MAIL297:")
        ]
        assert len(frames) == 1
        return json.loads(frames[0])

    try:
        setup = local_mail.up(data, tool.docker)
        assert (
            setup["tls_verified"]
            and setup["smtp_authenticated"]
            and setup["mailbox_auth_required"]
            and setup["untrusted_certificate_rejected"]
        )
        checks += [
            "trusted STARTTLS and SMTP authentication verified without delivering external email",
            "unknown certificate authority rejected with verification enabled",
            "private mailbox rejects anonymous API access",
        ]
        created = True
        assert fixture("create")["created"]
        accounts = json.loads(local_test.ACCOUNTS.read_text())
        base = "http://localhost:" + str(data["api_port"])

        def call(method, path, *, token=None, body=None, form=False):
            return local_test.api_request(
                base, path, method=method, body=body, token=token, form=form
            )

        def login(role):
            a = accounts[role]
            status, result = call(
                "POST",
                "/api/v1/auth/login",
                body={"username": a["email"], "password": a["password"]},
                form=True,
            )
            assert status == 200
            status, me = call("GET", "/api/v1/auth/me", token=result["access_token"])
            assert status == 200 and me["role"] == role
            return result["access_token"]

        operator = login("OPERADOR")
        admin = login("SUPERADMIN")
        endpoint = "/api/v1/orders/" + context["order_id"] + "/delivery-otp/email"
        assert call("POST", endpoint, token=operator)[0] == 403
        checks.append("operator cannot send a delivery OTP email")
        status, result = call("POST", endpoint, token=admin)
        assert status == 200 and result["status"] == "accepted"
        checks.append("authorized real HTTP request accepted by the SMTP server")
        assert call("POST", endpoint, token=admin)[0] == 429
        checks.append("immediate resend remains throttled")
        query = urlencode(
            {"query": "to:otp." + context["run"] + "@example.com", "limit": 10}
        )
        for _ in range(20):
            status, listing = local_mail.mailbox(data, "/api/v1/search?" + query)
            assert status == 200
            messages = listing.get("messages", [])
            if messages:
                break
            time.sleep(0.25)
        assert len(messages) == 1
        mid = messages[0]["ID"]
        assert re.fullmatch("[A-Za-z0-9-]{16,64}", mid)
        status, mail = local_mail.mailbox(data, "/api/v1/message/" + mid)
        assert status == 200
        assert (
            mail["Subject"] == "Código de entrega Delivery360"
            and "MAIL297-" + context["run"] in mail["Text"]
        )
        code = re.search(r"es:\s*([0-9]{6})\.", mail["Text"])[1]
        checks.append(
            "one addressed private mailbox message received for this new fixture"
        )
        wrong = str((int(code[0]) + 1) % 10) + code[1:]
        status, _ = call(
            "PATCH",
            "/api/v1/orders/" + context["order_id"] + "/status?new_status=ENTREGADO",
            token=admin,
            body={"otp_code": wrong},
        )
        assert status == 400
        checks.append("incorrect email OTP cannot mark the order delivered")
        accepted = fixture("validate", code=code)
        assert accepted == {"mail_code_validated": True, "delivery_completed": False}
        checks.append(
            "code obtained only from private email accepted by the unchanged shared validator"
        )
        status, order = call(
            "GET", "/api/v1/orders/" + context["order_id"], token=admin
        )
        assert status == 200 and order["status"] == "EN_RUTA"
        checks.append("test does not complete a delivery or credit financial records")
        # Never place code, credentials, mailbox body or fixture identities in reports.
        del code, wrong, mail, messages, listing, operator, admin
    finally:
        try:
            if created:
                assert fixture("cleanup")["fixture_removed"]
        finally:
            cpath = local_mail.state_dir() / "config.json"
            if cpath.exists() and local_mail.load(data)["enabled"]:
                teardown = local_mail.disable(data, tool.docker)
    after = tool.source_tables()
    assert all(after[k] == v for k, v in before.items())
    assert teardown and teardown["disabled"] and teardown["volumes_and_mail_retained"]
    checks += [
        "new-only fixture and its own email audit events removed",
        "all30 original operational and receipt tables unchanged",
        "base API email-disabled configuration restored and mailbox retained privately",
    ]
    assert len(checks) == 13
    report = dict(
        checks=checks,
        source_revision=revision,
        real_api=True,
        real_smtp=True,
        tls_verified=True,
        mailbox_auth_required=True,
        untrusted_certificate_rejected=True,
        external_mail_sent=False,
        delivery_completed=False,
        otp_exposed_in_report=False,
        credentials_exposed_in_report=False,
        protected_before=before,
        protected_after={k: after[k] for k in before},
        dependency=setup["dependency"],
        mail_disabled_after=True,
        human_acceptance=False,
        changes_readiness=False,
    )
    local_mail.private(
        out / "results.json", (json.dumps(report, indent=2) + "\n").encode()
    )
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artifacts-dir", type=Path, required=True)
    p.add_argument("--wait-request-window", action="store_true")
    p.add_argument("--revision", required=True)
    a = p.parse_args()
    try:
        exercise(
            a.artifacts_dir, wait_window=a.wait_request_window, revision=a.revision
        )
    except Exception as error:
        frames = [
            {"file": Path(f.filename).name, "function": f.name, "line": f.lineno}
            for f in traceback.extract_tb(error.__traceback__)
            if Path(f.filename).name in {"local_mail.py", "local_mail_probe.py"}
        ]
        diagnostic = {
            "error_type": type(error).__name__,
            "source_frames": frames,
            "payload_omitted": True,
            "human_acceptance": False,
            "changes_readiness": False,
        }
        if a.artifacts_dir.is_dir() and not (a.artifacts_dir / "failure.json").exists():
            local_mail.private(
                a.artifacts_dir / "failure.json",
                (json.dumps(diagnostic, indent=2) + "\n").encode(),
            )
        raise SystemExit(
            "Local TLS email exercise failed; source frames retained, private payload omitted."
        ) from None
    print(
        "PASS13 real local email checks; trusted TLS/auth; original30tables preserved; no OTP or credentials exported"
    )


if __name__ == "__main__":
    main()
