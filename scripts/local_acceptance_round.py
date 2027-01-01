"""Summarize native laboratory coverage of the fifteen human acceptance cases.

This is technical evidence from an isolated lab, never an operator declaration or
a production approval. GitHub outcomes and the cited result files are both needed.
"""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re

try:
    from scripts.report_io import read_report, write_report
except ModuleNotFoundError:
    from report_io import read_report, write_report

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "frontend/src/data/production-acceptance.json"
EVIDENCE = {
    "sessions": ("results.json",),
    "lifecycle": ("lifecycle/results.json",),
    "mail_otp": ("mail-otp/results.json",),
    "order_pricing": ("order-pricing/results.json",),
    "manager_orders": ("manager-orders/results.json",),
    "maps": ("operational-map/results.json",),
    "shifts": ("shifts/results.json",),
    "currency": ("currency/results.json",),
    "collections": ("customer-collections/results.json",),
    "refunds": ("customer-refunds/results.json",),
    "cashbook": ("customer-cashbook/results.json",),
    "financial_exact": ("financial-exact/results.json",),
    "order_creation_lookup": ("order-creation-lookup/results.json",),
}
# Dependencies describe supporting technical coverage. Real-device, business and
# administrative acceptance must still be performed and signed by their owners.
CASES = {
    "op.create": ("order_pricing",),
    "op.assign": ("lifecycle", "maps"),
    "op.deliver": ("lifecycle", "mail_otp"),
    "op.incident": ("lifecycle", "sessions"),
    "op.shift": ("shifts",),
    "ui.desktop": ("manager_orders",),
    "ui.mobile": ("order_pricing", "collections", "refunds"),
    "ui.feedback": ("collections", "refunds", "lifecycle"),
    "ui.sessions": ("sessions", "lifecycle"),
    "ui.recovery": ("order_pricing", "order_creation_lookup"),
    "fin.bcv": ("currency",),
    "fin.cash": ("collections",),
    "fin.mobile": ("collections",),
    "fin.refund": ("refunds",),
    "fin.reconcile": ("cashbook", "financial_exact"),
}
OUTCOMES = {"success", "failure", "cancelled", "skipped", ""}
ERROR_FIELDS = ("errors", "page_errors", "rejected_mutations", "rejected_writes")


def validate_evidence(name, data, revision):
    if not isinstance(data, dict):
        return False
    checks = data.get("checks")
    if not isinstance(checks, list) or not checks or any(
        not isinstance(item, str) or not item.strip() for item in checks
    ):
        return False
    if any(data.get(field) for field in ERROR_FIELDS):
        return False
    if "source_revision" in data and data["source_revision"] != revision:
        return False
    if any(data.get(field) is True for field in (
        "human_acceptance", "changes_readiness", "bank_transfer_performed",
        "external_messages_sent", "external_mail_sent",
    )):
        return False
    if name == "sessions":
        proof = data.get("session_proof", {})
        if not isinstance(proof, dict):
            return False
        return data.get("configuration_restored") is True and all(
            proof.get(key) is True for key in (
                "logout_clears_credentials", "protected_navigation_denied",
                "fresh_login_verified", "separate_browser_contexts",
            )
        )
    if name == "order_pricing":
        orientations = data.get("orientation_proofs", [])
        if not isinstance(orientations, list):
            return False
        return (
            data.get("creation_posts") == 1
            and data.get("lost_response_after_real_commit") is True
            and {(p.get("width"), p.get("height")) for p in orientations if isinstance(p, dict)}
            == {(390, 844), (844, 390), (320, 844), (568, 320)}
        )
    if name == "lifecycle":
        proof = data.get("rider_otp_proof", {})
        if not isinstance(proof, dict):
            return False
        return (
            proof.get("server_statuses") == [400, 400, 200]
            and proof.get("accepted_completion_requests") == 1
            and proof.get("rejected_money_unchanged") is True
            and proof.get("recovered_by_get_without_replay") is True
            and "four completed orders agree with their deliveries; completion replay cannot pay twice" in checks
            and "operator cancellation is denied; administrative cancellation prevents further delivery progress" in checks
        )
    if name == "mail_otp":
        return all(data.get(key) is True for key in (
            "real_api", "real_smtp", "tls_verified", "mailbox_auth_required",
        )) and data.get("otp_exposed_in_report") is False
    if name == "collections":
        matrix = data.get("method_matrix", {})
        if not isinstance(matrix, dict):
            return False
        records = matrix.get("cases", [])
        if not isinstance(records, list) or len(records) != 4:
            return False
        expected = {
            ("EFECTIVO", "USD", "1.00"), ("EFECTIVO", "VES", "1.50"),
            ("TRANSFERENCIA", "VES", "1.50"), ("PAGO_MOVIL", "VES", "1.50"),
        }
        return (
            {(p.get("method"), p.get("currency"), p.get("received"))
             for p in records if isinstance(p, dict)} == expected
            and matrix.get("verified_usd") == "4.00"
            and all(isinstance(p, dict) and p.get("usd") == "1.00"
                    and p.get("independent_review") is True
                    and p.get("same_key_replay") is True
                    and p.get("duplicate_rejected") is True
                    and p.get("bank_verified") is False for p in records)
            and "collection validation is centered in landscape and dismissal preserves the original form without writing" in checks
        )
    if name == "refunds":
        if not isinstance(data.get("refund_orientations"), list):
            return False
        return (
            {(p.get("width"), p.get("height")) for p in data.get("refund_orientations", []) if isinstance(p, dict)}
            == {(844, 390), (320, 844)}
            and "all partial refunds settle the original 0.50 USD and exactly 0.75 VES without rounding overpayment" in checks
            and "refund validation is centered in landscape and dismissal leaves the book unchanged" in checks
        )
    if name in {"manager_orders", "cashbook", "financial_exact"}:
        return data.get("history_preserved") is True and data.get("writes") == []
    if name == "shifts":
        if not isinstance(data.get("accepted_fixture_writes"), list) or any(not isinstance(p, dict) for p in data["accepted_fixture_writes"]):
            return False
        return (
            data.get("real_api") is True
            and data.get("fixtures_removed") is True
            and data.get("original_protected_data_unchanged") is True
            and [p.get("operation") for p in data.get("accepted_fixture_writes", [])]
            == ["create", "start", "end", "cancel"]
        )
    if name == "currency":
        return (
            data.get("synthetic_rates_only") is True
            and data.get("automatic_bcv_verified") is False
            and data.get("legacy_snapshot_before") == data.get("legacy_snapshot_after")
        )
    if name == "order_creation_lookup":
        return (
            data.get("real_api") is True and data.get("business_writes") == []
            and data.get("original_total") == "0.50" and data.get("current_total") == "0.70"
        )
    return name == "maps"


def review(root, outcomes, revision, run_id):
    if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Full source revision required")
    if not isinstance(run_id, str) or not re.fullmatch(r"[1-9][0-9]*", run_id):
        raise ValueError("Valid CI run identifier required")
    if not isinstance(outcomes, dict) or any(
        not isinstance(k, str) or not isinstance(v, str) or v not in OUTCOMES
        for k, v in outcomes.items()
    ):
        raise ValueError("Invalid scenario outcomes")
    catalog = json.loads(CATALOG.read_text())
    if {c["id"] for c in catalog["cases"]} != set(CASES):
        raise ValueError("Acceptance case mapping differs from catalog")
    sources = {}
    for name, (relative,) in EVIDENCE.items():
        outcome = outcomes.get(name, "")
        state = "not_run"
        digest = None
        if outcome in {"failure", "cancelled"}:
            state = "failed"
        elif outcome in {"skipped", "success"}:
            state = "blocked"
            if outcome == "success":
                try:
                    data, digest = read_report(Path(root) / relative)
                    if validate_evidence(name, data, revision):
                        state = "technical_passed"
                except (OSError, ValueError, TypeError, KeyError, AttributeError):
                    pass
        sources[name] = dict(status=state, file=relative, sha256=digest)
    cases = []
    for case in catalog["cases"]:
        dependencies = CASES[case["id"]]
        statuses = [sources[name]["status"] for name in dependencies]
        state = (
            "technical_passed" if all(s == "technical_passed" for s in statuses)
            else "failed" if "failed" in statuses
            else "blocked" if "blocked" in statuses
            else "not_run"
        )
        cases.append(dict(id=case["id"], title=case["title"], status=state,
                          evidence=list(dependencies), human_acceptance="pending"))
    counts = dict.fromkeys(("technical_passed", "failed", "blocked", "not_run"), 0)
    counts.update(Counter(c["status"] for c in cases))
    return dict(
        schema=1, source_revision=revision, run_id=int(run_id),
        scope="isolated laboratory technical support for human acceptance",
        cases=cases, evidence=sources, counts=counts, total=len(cases),
        all_technical_checks_passed=counts["technical_passed"] == len(cases),
        human_acceptance=False, changes_readiness=False,
        operator_declarations_created=False,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artifacts-dir", type=Path, required=True)
    p.add_argument("--revision", required=True)
    p.add_argument("--run-id", required=True)
    a = p.parse_args()
    try:
        data = review(a.artifacts_dir, json.loads(os.environ["SCENARIO_RESULTS"]), a.revision, a.run_id)
        destination = a.artifacts_dir / "acceptance-round"
        destination.mkdir(parents=True, exist_ok=True)
        write_report(destination / "results.json", data)
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("Acceptance technical review failed; private payload omitted") from None
    rows = ["### Cobertura técnica de los 15 casos de aceptación", "",
            "Laboratorio aislado. Dispositivos habituales y aprobación responsable pendientes.",
            "", "| Caso | Resultado técnico |", "| --- | --- |"]
    rows += ["| " + c["id"] + " | " + c["status"] + " |" for c in data["cases"]]
    rows += ["", "Esta ejecución no declara aceptación humana ni modifica preparación productiva.", ""]
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a") as stream:
            stream.write("\n".join(rows))
    print("Technical acceptance coverage: " + str(data["counts"]["technical_passed"]) + "/15; human acceptance pending")
    if not data["all_technical_checks_passed"]:
        raise SystemExit("Incomplete technical acceptance coverage; see sanitized results")


if __name__ == "__main__":
    main()
