"""Review paired original declarations; never erase incidents or approve acceptance."""
import argparse
import json
from pathlib import Path

if __package__:
    from . import local_acceptance as acceptance
    from .report_io import read_report
else:
    import local_acceptance as acceptance
    from report_io import read_report

ERROR = "Retest review rejected; private payload omitted."
CHANGES = ("not_retested", "regressed", "still_failed", "still_blocked", "declared_recovered", "new_declared_pass", "remains_passed")
LABELS = dict(zip(CHANGES, ("Sin nueva prueba", "Regresión declarada", "Fallo pendiente", "Bloqueo pendiente",
                          "Corrección declarada", "Nuevo conforme declarado", "Conforme conservado")))
RESULT_LABELS = dict(passed="Conforme declarado", failed="Falló", blocked="Bloqueado", not_run="Sin ejecutar")


def require(value):
    if not value:
        raise ValueError(ERROR)


def incident(status):
    return status in ("failed", "blocked")


def change(before, after):
    if after == "not_run":
        return "not_retested"
    if after in ("failed", "blocked"):
        return "regressed" if before == "passed" else "still_failed" if after == "failed" else "still_blocked"
    return "declared_recovered" if incident(before) else "remains_passed" if before == "passed" else "new_declared_pass"


def compare(before, after, before_revision, after_revision, before_hash, after_hash):
    import re
    acceptance.review(before, before_revision)
    acceptance.review(after, after_revision)
    require(all(type(value) is str and re.fullmatch(r"sha256:[a-f0-9]{64}", value) for value in (before_hash, after_hash)))
    require(before_hash != after_hash)
    b, a = before["context"], after["context"]
    require(b["operator_role"] == a["operator_role"])
    require(all(acceptance.trim_text(b[k]) == acceptance.trim_text(a[k]) for k in ("device", "browser")))
    require(a["started_at"] > b["started_at"] and a["started_at"] >= before["exported_at"])
    guide = acceptance.catalog()
    cases = []
    for item in guide["cases"]:
        previous = next(r["status"] for r in before["results"] if r["id"] == item["id"])
        current = next(r["status"] for r in after["results"] if r["id"] == item["id"])
        cases.append(dict(id=item["id"], criterion=item["criterion"], title=item["title"],
                          before=previous, after=current, change=change(previous, current),
                          prior_incident=incident(previous), needs_followup=current != "passed"))
    counts = {state: sum(c["change"] == state for c in cases) for state in CHANGES}
    criteria = []
    for pending in guide["pending"]:
        selected = [c for c in cases if c["criterion"] == pending["id"]]
        if selected:
            criteria.append(dict(id=pending["id"], case_count=len(selected),
                                 ready_for_responsible_review=all(c["after"] == "passed" for c in selected)))

    def source(report, digest):
        context = report["context"]
        return dict(revision=context["revision"], sha256=digest, catalog_schema=report["catalog_schema"],
                    started_at=context["started_at"], exported_at=report["exported_at"])

    return dict(
        schema=1, format="delivery360.acceptance-retest", evidence_kind="operator_declarations_retest",
        sources=dict(before=source(before, before_hash), after=source(after, after_hash)),
        operator_role=a["operator_role"], same_declared_actor=b["operator_id"].lower() == a["operator_id"].lower(),
        matching_declared_context=True, chronology_declared_only=True, baseline=acceptance.baseline(),
        case_count=len(cases), prior_incident_count=sum(c["prior_incident"] for c in cases),
        unresolved_prior_incident_count=sum(c["prior_incident"] and c["after"] != "passed" for c in cases),
        new_incident_count=sum(not c["prior_incident"] and incident(c["after"]) for c in cases),
        counts=counts, criteria=criteria, cases=cases,
        ready_for_responsible_review=all(c["after"] == "passed" for c in cases),
        authenticity_verified=False, acceptance_verified=False, changes_readiness=False,
        identities_included=False, notes_included=False, device_metadata_included=False,
    )


def markdown(report):
    lines = [
        "# Revisión declarada de correcciones", "",
        "Autenticidad y aceptación pendientes de revisión responsable. Se conservan ambos originales.", "",
        "Revisión anterior: " + report["sources"]["before"]["revision"],
        "Hash anterior: " + report["sources"]["before"]["sha256"],
        "Revisión posterior: " + report["sources"]["after"]["revision"],
        "Hash posterior: " + report["sources"]["after"]["sha256"],
        "Rol declarado: " + report["operator_role"] + ". La coincidencia de contexto y la cronología son declaradas.", "",
        "Preparación conservada: {verified}/{total} ({percent}%).".format(**report["baseline"]),
        "Correcciones declaradas: {declared_recovered}. Regresiones: {regressed}. Sin nueva prueba: {not_retested}.".format(**report["counts"]),
        "Incidencias anteriores pendientes: {}. Incidencias nuevas: {}.".format(
            report["unresolved_prior_incident_count"], report["new_incident_count"]), "",
        "Se omiten observaciones, cuentas, dispositivo y navegador. Los hashes identifican bytes, no autoría ni aceptación.", "",
    ]
    for row in report["cases"]:
        lines += ["### " + row["id"], "",
                  "Antes: " + RESULT_LABELS[row["before"]] + ". Después: " + RESULT_LABELS[row["after"]] + ".",
                  "Cambio: " + LABELS[row["change"]] + ".", ""]
    lines += ["Ninguna corrección declarada borra la incidencia original ni modifica la preparación productiva.", ""]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before", required=True, type=Path)
    p.add_argument("--after", required=True, type=Path)
    p.add_argument("--expected-before-revision", required=True)
    p.add_argument("--expected-after-revision", required=True)
    p.add_argument("--expected-before-sha256", required=True)
    p.add_argument("--expected-after-sha256", required=True)
    p.add_argument("--output-dir", required=True, type=Path)
    args = p.parse_args()
    try:
        before, before_hash = read_report(args.before, expected_digest=args.expected_before_sha256, limit=acceptance.MAX_BYTES)
        after, after_hash = read_report(args.after, expected_digest=args.expected_after_sha256, limit=acceptance.MAX_BYTES)
        report = compare(before, after, args.expected_before_revision, args.expected_after_revision, before_hash, after_hash)
        args.output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
        acceptance.write_new(args.output_dir / "retest.json", json.dumps(report, ensure_ascii=True, indent=2) + "\n")
        acceptance.write_new(args.output_dir / "retest.md", markdown(report))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        p.exit(1, ERROR + "\n")
    print("Retest declarations compared; authenticity and responsible acceptance remain unverified.")


if __name__ == "__main__":
    main()
