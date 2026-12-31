"""Report allowlisted CI outcomes without exposing browser payloads or secrets."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re

SCENARIOS = (
    ("provider_scope", "Inspección local de proveedores, permisos y ventana independiente"),
    ("sessions", "Sesiones, permisos y reinicio"),
    ("mail_otp", "Correo OTP local con TLS y buzón privado"),
    ("lifecycle", "Ciclo de órdenes"),
    ("currency", "Tasas USD/VES"),
    ("order_pricing", "Precios y comprobantes de creación"),
    ("order_creation_lookup", "Consulta del precio original de creación"),
    ("order_creation_evidence", "Copias operativas del comprobante de creación"),
    (
        "order_creation_lookup_files",
        "Archivos de clave y consulta desde una sesión nueva",
    ),
    ("order_creation_local_copy", "Claves locales entre pestañas y retirada explícita"),
    ("order_currency", "Moneda de órdenes"),
    ("collections", "Cobros de clientes"),
    ("refunds", "Devoluciones de clientes"),
    ("cashbook", "Libro de caja"),
    ("financial_exact", "Transacciones exactas"),
    ("rider_exact", "Saldos de repartidores"),
    ("manager_orders", "Órdenes y exportaciones de Gerencia"),
    ("rider_audit", "Auditoría de repartidores"),
    ("transactions", "Lecturas de transacciones"),
    ("payouts", "Liquidaciones"),
    ("bonuses", "Bonos"),
    ("order_prices", "Precios por rol"),
    ("profile_balance", "Saldos del perfil"),
    ("zone_tariffs", "Tarifas de zonas"),
    ("zone_factors", "Factores de bonos de zonas"),
    ("inbox", "Bandeja personal"),
    ("preferences", "Preferencias y recuperación"),
    ("rider_profile", "Perfil del repartidor"),
    ("operator_settings", "Preferencias del operador"),
    ("maps", "Mapas operativos"),
    ("shifts", "Turnos y asistencia"),
    ("delivery_reads", "Lecturas de órdenes y entregas"),
    ("zone_receipts", "Comprobantes de eliminación de zonas"),
    ("zone_receipt_evidence", "Copias operativas y repetición del comprobante"),
    ("local_acceptance", "Declaraciones de aceptación local"),
    ("acceptance_resume", "Continuidad y matriz de aceptación local"),
    ("dashboard_export", "CSV diarios del panel operativo"),
    ("dashboard_report", "Resumen agregado del panel operativo"),
    ("evidence_review", "Matrices y comparación de evidencias locales"),
    ("vehicle_registration", "Registro y recuperación de vehículos"),
    ("vehicle_copy", "Claves de vehículo entre sesiones sin escrituras de negocio"),
    (
        "vehicle_change",
        "Cambios administrativos y comprobantes originales recuperables",
    ),
    ("vehicle_inventory", "Inventario completo, páginas y resúmenes privados"),
    ("rider_directory", "Directorio paginado de repartidores y datos sin informar"),
    (
        "fleet_read_cancellation",
        "Consultas de flota cancelables y reintento con API real",
    ),
    ("zone_directory", "Zonas completas, métricas coherentes y resúmenes privados"),
    (
        "fleet_catalog_reads",
        "Catálogos de flota cancelables, sesión y permisos de consulta",
    ),
    ("functional_guide", "Guía del ciclo funcional y navegación de aceptación"),
    ("benchmark", "Lecturas acotadas"),
    ("recovery", "Restauración aislada"),
)
STATES = {
    "success": "Aprobado",
    "failure": "Falló",
    "cancelled": "Cancelado",
    "skipped": "Omitido",
    "": "Sin ejecutar",
}


def report(outcomes, revision, run_id):
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("A full source revision is required")
    if not isinstance(run_id, str) or not re.fullmatch(r"[1-9][0-9]*", run_id):
        raise ValueError("A valid CI run ID is required")
    allowed = dict(SCENARIOS)
    if not isinstance(outcomes, dict) or set(outcomes) - set(allowed):
        raise ValueError("Unreviewed scenario identifiers")
    normalized = {key: outcomes.get(key, "") for key in allowed}
    if any(
        not isinstance(value, str) or value not in STATES
        for value in normalized.values()
    ):
        raise ValueError("Unsupported scenario outcome")
    counts = {key: 0 for key in STATES}
    counts.update(Counter(normalized.values()))
    data = {
        "schema": 1,
        "source_revision": revision,
        "run_id": int(run_id),
        "outcomes": normalized,
        "counts": counts,
        "total": len(allowed),
        "all_scenarios_succeeded": counts["success"] == len(allowed),
    }
    lines = [
        "### Recorridos del laboratorio",
        "",
        f"Fuente: `{revision}` · CI `{run_id}`",
        "",
        f"Aprobados: {counts['success']}/{len(allowed)}. Fallidos: {counts['failure']}. "
        f"Cancelados: {counts['cancelled']}. Omitidos: {counts['skipped']}. "
        f"Sin ejecutar: {counts['']}.",
        "",
        "| Recorrido | Resultado |",
        "| --- | --- |",
    ]
    lines.extend(f"| {label} | {STATES[normalized[key]]} |" for key, label in SCENARIOS)
    return data, "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        data, markdown = report(
            json.loads(os.environ["SCENARIO_RESULTS"]),
            os.environ["SOURCE_REVISION"],
            os.environ["GITHUB_RUN_ID"],
        )
    except (KeyError, ValueError, TypeError):
        raise SystemExit("Invalid CI scenario metadata; payload omitted") from None
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "ci-summary.json").write_text(json.dumps(data, indent=2) + "\n")
    (args.output_dir / "ci-summary.md").write_text(markdown)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a") as output:
            output.write(markdown)
    print(
        f"Scenario outcomes recorded: {data['counts']['success']}/{data['total']} succeeded"
    )


if __name__ == "__main__":
    main()
