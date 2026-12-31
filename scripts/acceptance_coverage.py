"""Compare explicit local acceptance targets with bounded original declarations."""
import argparse
import json
from pathlib import Path

if __package__:
    from . import acceptance_matrix, local_acceptance as acceptance
    from .report_io import read_report
else:
    import acceptance_matrix
    import local_acceptance as acceptance
    from report_io import read_report

ERROR = "Coverage review rejected; private payload omitted."
LIMIT = 20
LABELS = {
    "missing": "Sin informe compatible", "failed": "Fallo declarado", "blocked": "Bloqueo declarado",
    "not_run": "Sin ejecutar", "partial": "Cobertura parcial", "declared_conformant": "Conforme declarado",
}
trimmed = acceptance.trim_text


def require(condition):
    if not condition:
        raise ValueError(ERROR)


def local_criteria():
    guide = acceptance.catalog()
    return [p for p in guide["pending"] if any(c["criterion"] == p["id"] for c in guide["cases"])]


def validate_plan(value, revision):
    acceptance.revision(revision)
    require(type(value) is dict and set(value) == {"schema", "format", "revision", "targets"})
    require(type(value["schema"]) is int and value["schema"] == 1
            and value["format"] == "delivery360.acceptance-coverage-plan" and value["revision"] == revision)
    require(type(value["targets"]) is list and 1 <= len(value["targets"]) <= LIMIT)
    seen = set()
    criteria = {p["id"] for p in local_criteria()}
    targets = []
    for target in value["targets"]:
        require(type(target) is dict and set(target) == {"criterion", "device", "browser", "operator_role"})
        require(type(target["criterion"]) is str and target["criterion"] in criteria)
        require(all(acceptance.bounded(target[k], 120) and target[k] == trimmed(target[k]) for k in ("device", "browser")))
        require(type(target["operator_role"]) is str and target["operator_role"] in ("GERENTE", "SUPERADMIN"))
        identity = tuple(target[k] for k in ("criterion", "device", "browser", "operator_role"))
        require(identity not in seen)
        seen.add(identity)
        targets.append(dict(target))
    return dict(schema=1, format="delivery360.acceptance-coverage-plan", revision=revision, targets=targets)


def case_state(values):
    return ("missing" if not values else "failed" if "failed" in values else "blocked" if "blocked" in values
            else "not_run" if all(v == "not_run" for v in values) else "partial" if "not_run" in values else "declared_conformant")


def coverage(plan, reports, revision):
    # Full existing validation includes all fifteen cases, declared counts and unique rounds.
    acceptance_matrix.matrix(reports, revision)
    plan = validate_plan(plan, revision)
    guide = acceptance.catalog()

    def matching(target):
        return [i + 1 for i, data in enumerate(reports)
                if data["context"]["operator_role"] == target["operator_role"]
                and trimmed(data["context"]["device"]) == target["device"]
                and trimmed(data["context"]["browser"]) == target["browser"]]

    targets = []
    for index, target in enumerate(plan["targets"], 1):
        sources = matching(target)
        cases = []
        for case in [c for c in guide["cases"] if c["criterion"] == target["criterion"]]:
            values = [next(r["status"] for r in reports[i - 1]["results"] if r["id"] == case["id"]) for i in sources]
            counts = {s: values.count(s) for s in acceptance.STATUSES}
            cases.append(dict(id=case["id"], state=case_state(values), counts=counts,
                              conflicting_declarations=bool(counts["passed"] and (counts["failed"] or counts["blocked"]))))
        states = [c["state"] for c in cases]
        state = ("missing" if not sources else "failed" if "failed" in states else "blocked" if "blocked" in states
                 else "not_run" if all(s == "not_run" for s in states)
                 else "declared_conformant" if all(s == "declared_conformant" for s in states) else "partial")
        targets.append(dict(target_index=index, criterion=target["criterion"], operator_role=target["operator_role"],
                            source_indices=sources, state=state, cases=cases,
                            ready_for_responsible_review=state == "declared_conformant"))
    outside = []
    for case in guide["cases"]:
        for index, data in enumerate(reports, 1):
            status = next(r["status"] for r in data["results"] if r["id"] == case["id"])
            if status in ("failed", "blocked") and not any(
                    target["criterion"] == case["criterion"] and index in matching(target) for target in plan["targets"]):
                outside.append(dict(case_id=case["id"], criterion=case["criterion"], source_index=index, status=status))
    criteria = []
    for item in local_criteria():
        selected = [t for t in targets if t["criterion"] == item["id"]]
        incidents = sum(i["criterion"] == item["id"] for i in outside)
        criteria.append(dict(id=item["id"], target_count=len(selected), outside_plan_incident_count=incidents,
                             ready_for_responsible_review=bool(selected) and all(t["ready_for_responsible_review"] for t in selected) and incidents == 0))
    used = {i for target in targets for i in target["source_indices"]}
    return dict(
        schema=1, format="delivery360.acceptance-coverage", revision=revision,
        evidence_kind="operator_declarations_against_plan", report_count=len(reports),
        target_count=len(targets), covered_target_count=sum(bool(t["source_indices"]) for t in targets),
        ready_target_count=sum(t["ready_for_responsible_review"] for t in targets),
        ready_for_responsible_review=all(c["ready_for_responsible_review"] for c in criteria),
        unmatched_source_indices=[i for i in range(1, len(reports) + 1) if i not in used],
        outside_plan_incidents=outside, criteria=criteria, targets=targets, baseline=acceptance.baseline(),
        authenticity_verified=False, acceptance_verified=False, changes_readiness=False,
        identities_included=False, notes_included=False, device_metadata_included=False,
    )


def markdown(report):
    lines = [
        "# Cobertura declarada de aceptación local", "",
        "Autenticidad y aceptación pendientes de revisión responsable.", "",
        "Revisión declarada: " + report["revision"],
        "Preparación conservada: {verified}/{total} ({percent}%).".format(**report["baseline"]),
        "Objetivos con informes: {}/{}.".format(report["covered_target_count"], report["target_count"]),
        "Objetivos conformes declarados: {}/{}.".format(report["ready_target_count"], report["target_count"]),
        "Incidencias fuera del plan: {}.".format(len(report["outside_plan_incidents"])),
        "Informes sin objetivo compatible: " + (", ".join(map(str, report["unmatched_source_indices"])) or "ninguno") + ".", "",
        "Se omiten notas, cuentas, dispositivo y navegador. Los índices remiten a los originales privados.", "",
    ]
    for target in report["targets"]:
        lines += [
            "## Objetivo {}".format(target["target_index"]), "",
            "Criterio: {}. Rol declarado esperado: {}.".format(target["criterion"], target["operator_role"]),
            "Estado: " + LABELS[target["state"]] + ".",
            "Informes compatibles: " + (", ".join(map(str, target["source_indices"])) or "ninguno") + ".",
        ]
        for row in target["cases"]:
            lines.append("- " + row["id"] + ": " + LABELS[row["state"]] + (" · Declaraciones contradictorias" if row["conflicting_declarations"] else "") + ".")
        lines.append("")
    lines += ["## Incidencias fuera del plan", ""]
    if not report["outside_plan_incidents"]:
        lines.append("Ninguna declarada en la selección.")
    for item in report["outside_plan_incidents"]:
        lines.append("- Informe {} · {}: {}.".format(item["source_index"], item["case_id"], "Falló" if item["status"] == "failed" else "Bloqueado"))
    lines += ["", "Un plan completo o una descarga no aprueban criterios ni modifican la preparación productiva.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--expected-plan-sha256", required=True)
    parser.add_argument("--expected-report-sha256", action="append", required=True)
    parser.add_argument("--expected-revision", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        require(1 <= len(args.reports) <= LIMIT and len(args.expected_report_sha256) == len(args.reports))
        plan, plan_hash = read_report(args.plan, expected_digest=args.expected_plan_sha256, limit=acceptance.MAX_BYTES)
        inputs = [read_report(path, expected_digest=digest, limit=acceptance.MAX_BYTES)
                  for path, digest in zip(args.reports, args.expected_report_sha256)]
        result = coverage(plan, [data for data, _ in inputs], args.expected_revision)
        args.output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
        acceptance.write_new(args.output_dir / "coverage.json", json.dumps(result, ensure_ascii=True, indent=2) + "\n")
        acceptance.write_new(args.output_dir / "coverage.md", markdown(result))
        acceptance.write_new(args.output_dir / "inputs.json", json.dumps(dict(
            plan_sha256=plan_hash, reports=[dict(source_index=i, sha256=digest) for i, (_, digest) in enumerate(inputs, 1)]
        ), indent=2) + "\n")
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        parser.exit(1, ERROR + "\n")
    print("Declared coverage reviewed; authenticity and responsible acceptance remain unverified.")


if __name__ == "__main__":
    main()
