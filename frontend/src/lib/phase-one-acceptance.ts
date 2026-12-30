import { catalog, STATUSES, type CaseResult, type CaseStatus } from "@/lib/local-acceptance";

export const PHASE_ONE_STEPS = [
  { id: "op.create", track: "Operación", detail: "Orden A: crear y revisar importes exactos. Conserva su referencia en la aplicación, sin copiar datos privados al informe." },
  { id: "op.assign", track: "Operación", detail: "Con la orden A, asignar o revisar una asignación incierta. Verifica la identidad del repartidor y la entrega antes de confirmar." },
  { id: "op.deliver", track: "Operación", detail: "Desde otro perfil de repartidor, recoger y entregar. Un OTP incorrecto debe rechazarse; tras un resultado incierto, consulta y revisa el aviso antes de otro envío." },
  { id: "op.incident", track: "Operación", detail: "Usa una orden B distinta para cancelación o incidencia. No reutilices una orden ya entregada ni interpretes un aviso retirado como rechazo del servidor." },
  { id: "op.shift", track: "Operación", detail: "Programar un turno, iniciar y finalizar asistencia. Revisa conflictos y solicitudes inciertas sin duplicar ni atribuir una coincidencia de horario al envío previo." },
  { id: "ui.desktop", track: "Interfaz", detail: "Comprobar catálogo, detalle, filtros y paginación del servidor; reintentar lecturas fallidas conservando el alcance informado." },
  { id: "ui.mobile", track: "Interfaz", detail: "Usar los dispositivos habituales en vertical y horizontal. Revisar controles, texto largo y desplazamiento en formularios y modales." },
  { id: "ui.feedback", track: "Interfaz", detail: "Provocar errores controlados y cancelar confirmaciones. Revisar modales centrales y avisos inferiores derechos sin tapar acciones." },
  { id: "ui.sessions", track: "Interfaz", detail: "Usar perfiles separados por rol. Cambiar o retirar credenciales debe retirar datos y acciones anteriores, también en recuperación." },
  { id: "ui.recovery", track: "Interfaz", detail: "Probar una respuesta perdida y recargar. Revisar el aviso de la cuenta original mediante lectura explícita; el GET y retirar un aviso no repiten la acción." },
] as const;
const ids: ReadonlySet<string> = new Set(PHASE_ONE_STEPS.map(step => step.id));
export const isPhaseOneCase = (id: string) => ids.has(id);
export function phaseOneAcceptance(rows: readonly CaseResult[]) {
  const steps = PHASE_ONE_STEPS.map(step => {
    const item = catalog.cases.find(entry => entry.id === step.id);
    if (!item || !["operations.acceptance", "frontend.devices"].includes(item.criterion))
      throw Error("El catálogo no coincide con la fase 1.");
    const matches = rows.filter(row => row.id === step.id);
    const valid = matches.length === 1 && STATUSES.includes(matches[0].status);
    const status: CaseStatus = valid ? matches[0].status : "not_run";
    return { ...step, title: item.title, route: item.route, status, valid };
  });
  const counts: Record<CaseStatus, number> = { not_run: 0, passed: 0, failed: 0, blocked: 0 };
  steps.forEach(step => { counts[step.status]++; });
  return { steps, counts, total: steps.length, valid: steps.every(step => step.valid),
    next: steps.find(step => step.status !== "passed")?.id ?? null,
    readyForResponsibleReview: steps.every(step => step.valid) && counts.passed === steps.length,
    fullRoundTotal: catalog.cases.length };
}
