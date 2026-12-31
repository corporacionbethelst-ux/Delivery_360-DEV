"""Prepare a closure plan from bounded declarations; never approve production."""
import argparse
import json
from pathlib import Path
import re

if __package__:
    from . import local_acceptance as acceptance
    from .report_io import read_report
else:
    import local_acceptance as acceptance
    from report_io import read_report

LAYOUT = acceptance.CATALOG.with_name("production-closure.json")
ERROR = "Closure review rejected; private payload omitted."


def require(condition):
    if not condition:
        raise ValueError(ERROR)


def validate_layout(value=None):
    data = read_report(LAYOUT, limit=acceptance.MAX_BYTES)[0] if value is None else value
    guide = acceptance.catalog()
    require(type(data) is dict and set(data) == {"schema", "phases", "criteria"})
    require(type(data["schema"]) is int and data["schema"] == 1)
    require(type(data["phases"]) is list and len(data["phases"]) == 6)
    phases = set()
    for phase in data["phases"]:
        require(type(phase) is dict and set(phase) == {"id", "title"})
        require(type(phase["id"]) is int and 1 <= phase["id"] <= 6 and phase["id"] not in phases)
        require(acceptance.bounded(phase["title"], 120))
        phases.add(phase["id"])
    require(type(data["criteria"]) is list and len(data["criteria"]) == len(guide["pending"]))
    pending = {p["id"] for p in guide["pending"]}
    seen = set()
    for row in data["criteria"]:
        require(type(row) is dict and set(row) == {"id", "phase", "scope", "after"})
        require(type(row["id"]) is str and row["id"] in pending and row["id"] not in seen)
        require(type(row["phase"]) is int and row["phase"] in phases)
        require(type(row["scope"]) is str and row["scope"] in ("local", "environment"))
        require(type(row["after"]) is list and len(row["after"]) <= len(pending))
        require(all(type(item) is str and item in pending and item != row["id"] for item in row["after"]))
        require(len(set(row["after"])) == len(row["after"]))
        has_cases = any(c["criterion"] == row["id"] for c in guide["cases"])
        require((row["scope"] == "local") == has_cases)
        seen.add(row["id"])
    visiting, done = set(), set()
    def visit(key):
        require(key not in visiting)
        if key in done:
            return
        visiting.add(key)
        for dep in next(row["after"] for row in data["criteria"] if row["id"] == key):
            visit(dep)
        visiting.remove(key)
        done.add(key)
    for row in data["criteria"]:
        visit(row["id"])
    return data


def closure(data, expected_revision):
    acceptance.review(data, expected_revision)
    guide, layout = acceptance.catalog(), validate_layout()
    criteria = []
    for spec in layout["criteria"]:
        item = next(p for p in guide["pending"] if p["id"] == spec["id"])
        cases = [c for c in guide["cases"] if c["criterion"] == spec["id"]]
        statuses = [next(r["status"] for r in data["results"] if r["id"] == c["id"]) for c in cases]
        counts = {s: statuses.count(s) for s in acceptance.STATUSES}
        ready = spec["scope"] == "local" and counts["passed"] == len(cases)
        state = "needs_evidence" if spec["scope"] == "environment" else (
            "issues_declared" if counts["failed"] or counts["blocked"] else "ready_for_review" if ready else "needs_cases"
        )
        criteria.append(dict(
            **item, phase=spec["phase"], scope=spec["scope"], after=list(spec["after"]),
            case_count=len(cases), case_ids=[c["id"] for c in cases], counts=counts,
            missing_notes=0, state=state, ready_for_responsible_review=ready,
        ))
    return dict(
        schema=1, format="delivery360.closure-plan", catalog_schema=guide["schema"],
        evidence_kind="operator_declaration_plan", baseline=acceptance.baseline(),
        pending_count=len(criteria), local_count=sum(c["scope"] == "local" for c in criteria),
        environment_count=sum(c["scope"] == "environment" for c in criteria),
        local_ready_count=sum(c["ready_for_responsible_review"] for c in criteria),
        phases=[dict(p) for p in layout["phases"]], criteria=criteria,
        authenticity_verified=False, acceptance_verified=False, changes_readiness=False,
    )


LABELS = {
    "invalid": "Resultados no verificables", "needs_cases": "Completar recorridos",
    "issues_declared": "Revisar fallos o bloqueos", "ready_for_review": "Lista para revisión responsable",
    "needs_evidence": "Requiere evidencia del entorno",
}


def plain(value):
    return re.sub(r"[\r\n]+", " ", re.sub(r"[\\\x60*_{}\[\]<>#|!]", lambda m: "\\" + m.group(), value))


def markdown(plan, revision, exported_at):
    lines = [
        "# Plan de cierre de preparación productiva", "",
        "Declaración del probador. Autenticidad y aceptación pendientes de revisión responsable.", "",
        "Revisión declarada: " + revision, "Exportado UTC: " + exported_at, "",
        "Preparación verificada conservada: {verified}/{total} ({percent}%).".format(**plan["baseline"]),
        "Criterios pendientes: {}. Revisiones locales preparadas: {}/{}.".format(
            plan["pending_count"], plan["local_ready_count"], plan["local_count"]), "",
        "El orden de preparación es una guía de trabajo. Cada paso conserva su evidencia y aceptación pendientes.",
        "Se omiten observaciones, cuentas, dispositivo y navegador. Conserva los informes JSON originales privados.", "",
    ]
    for phase in plan["phases"]:
        lines += ["## Fase {}: {}".format(phase["id"], plain(phase["title"])), ""]
        for item in [c for c in plan["criteria"] if c["phase"] == phase["id"]]:
            lines += [
                "### {}: {}".format(item["id"], plain(item["title"])), "",
                "Responsable: " + plain(item["owner"]), "Estado declarado: " + LABELS[item["state"]] + ".",
            ]
            if item["case_count"]:
                lines.append("Recorridos: {}/{} conformes declarados; fallos {}; bloqueos {}.".format(
                    item["counts"]["passed"], item["case_count"], item["counts"]["failed"], item["counts"]["blocked"]))
            lines += [
                "Preparar tras revisar: " + (", ".join(item["after"]) if item["after"] else "sin requisito previo en este plan") + ".",
                "Evidencia requerida: " + plain(item["required_evidence"]), "",
            ]
    lines += ["Ninguna descarga aprueba criterios, verifica infraestructura ni cambia el porcentaje productivo.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--expected-report-sha256", required=True)
    parser.add_argument("--expected-revision", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        data, digest = read_report(args.report, expected_digest=args.expected_report_sha256, limit=acceptance.MAX_BYTES)
        result = closure(data, args.expected_revision)
        result.update(input_sha256=digest, declared_revision=args.expected_revision,
                      declaration_exported_at=data["exported_at"])
        args.output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
        acceptance.write_new(args.output_dir / "closure.json", json.dumps(result, ensure_ascii=True, indent=2) + "\n")
        acceptance.write_new(args.output_dir / "closure.md", markdown(result, args.expected_revision, data["exported_at"]))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        parser.exit(1, ERROR + "\n")
    print("Closure plan prepared; responsible acceptance and production remain unverified.")


if __name__ == "__main__":
    main()
