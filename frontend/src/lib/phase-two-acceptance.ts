import { catalog, STATUSES, type CaseResult, type CaseStatus } from "@/lib/local-acceptance";

export const PHASE_TWO_STEPS = [
  { id:"fin.bcv", detail:"Revisa la fecha de Caracas y una referencia BCV verificada. Cotiza una orden en VES y conserva la tasa de esa cotización; cotizar no acredita dinero recibido." },
  { id:"fin.cash", detail:"Usa cobros controlados en efectivo USD y VES. Contrasta el importe recibido, el abono USD y la revisión de otro responsable. Tras una respuesta perdida, recarga y consulta la clave original sin reenviar desde la recuperación." },
  { id:"fin.mobile", detail:"Comprueba transferencia y pago móvil VES con sus alias y referencias completas. Probar un duplicado y la prohibición de autoverificación no equivale a confirmación automática del banco." },
  { id:"fin.refund", detail:"En otra orden cancelada o fallida, solicita una devolución parcial, autoriza, declara la salida y verifica con los responsables correspondientes. Conserva moneda, tasa y redondeo del cobro original; una ejecución observada mantiene su reserva." },
  { id:"fin.reconcile", detail:"Revisa el libro por caja/cuenta, medio y moneda, y compara sus CSV con el mismo snapshot completo. El filtro local no recorta la exportación. Clientes, bonos y retiros de repartidores se concilian por separado; el neto del período no es saldo bancario ni utilidad." },
] as const;
const ids: ReadonlySet<string> = new Set(PHASE_TWO_STEPS.map(step=>step.id));
export const isPhaseTwoCase = (id: string) => ids.has(id);
export function phaseTwoAcceptance(rows: readonly CaseResult[]) {
  const steps = PHASE_TWO_STEPS.map(step=>{
    const item = catalog.cases.find(entry=>entry.id===step.id);
    if (!item || item.criterion!=="finance.acceptance") throw Error("El catálogo no coincide con la fase 2.");
    const matches = rows.filter(row=>row.id===step.id);
    const valid = matches.length===1 && STATUSES.includes(matches[0].status);
    const status: CaseStatus = valid ? matches[0].status : "not_run";
    return {...step,title:item.title,route:item.route,status,valid};
  });
  const counts:Record<CaseStatus,number>={not_run:0,passed:0,failed:0,blocked:0};
  steps.forEach(step=>{counts[step.status]++;});
  return {steps,counts,total:steps.length,valid:steps.every(step=>step.valid),
    next:steps.find(step=>step.status!=="passed")?.id??null,
    readyForResponsibleReview:steps.every(step=>step.valid)&&counts.passed===steps.length,
    fullRoundTotal:catalog.cases.length};
}
