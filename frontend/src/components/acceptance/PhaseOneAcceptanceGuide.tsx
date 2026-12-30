"use client";
import { ClipboardCheck, ArrowRight } from "lucide-react";
import { operationStyles as styles, SectionHeading } from "@/components/operations/OperationsUI";
import { phaseOneAcceptance } from "@/lib/phase-one-acceptance";
import type { CaseResult } from "@/lib/local-acceptance";

export function PhaseOneAcceptanceGuide({ results, focused, onSelect, onFocus, onShowAll }: {
  results: readonly CaseResult[];
  focused: boolean;
  onSelect: (id: string) => void;
  onFocus: () => void;
  onShowAll: () => void;
}) {
  const plan = phaseOneAcceptance(results);
  return <section aria-label="Control de fase 1" className={styles.panel + " min-w-0 space-y-4 border-violet-200 bg-gradient-to-br from-violet-50 via-white to-blue-50 p-5"}>
    <SectionHeading icon={ClipboardCheck} title="Fase 1 · Operación e interfaz" description="Diez recorridos de la misma ronda, sin duplicar registros ni modificar resultados al navegar."/>
    <div className="grid min-w-0 gap-3 sm:grid-cols-2">
      {["Operación", "Interfaz"].map(track => {
        const cases = plan.steps.filter(step => step.track === track);
        return <div key={track} className="min-w-0 rounded-xl border border-blue-100 bg-white p-4">
          <h3 className="font-semibold text-blue-950">{track}</h3>
          <p className="mt-1 text-lg font-bold">{cases.filter(step => step.status === "passed").length}/{cases.length} conformes declarados</p>
        </div>;
      })}
    </div>
    <p className="font-semibold text-violet-950" data-testid="phase-one-declared-count" aria-live="polite">{plan.counts.passed}/{plan.total} conformes declarados en la fase 1</p>
    <p className="text-sm text-slate-700">Fallos: {plan.counts.failed} · Bloqueados: {plan.counts.blocked} · Sin ejecutar: {plan.counts.not_run}. Las declaraciones necesitan revisión del responsable; no cierran criterios ni cambian el porcentaje verificado.</p>
    <p className="text-sm text-slate-700">Usa perfiles separados para administración y repartidor. No compartas credenciales ni copies OTP, referencias bancarias o datos de clientes a observaciones o capturas compartidas.</p>
    <div className="flex min-w-0 flex-col gap-2 sm:flex-row sm:flex-wrap">
      <button type="button" aria-pressed={focused} className={styles.primaryButton + " h-auto min-h-11 max-w-full whitespace-normal"} onClick={onFocus}>Trabajar fase 1 · 10 casos</button>
      <button type="button" aria-pressed={!focused} className={styles.button + " h-auto min-h-11 max-w-full whitespace-normal"} onClick={onShowAll}>Ver ronda completa · {plan.fullRoundTotal} casos</button>
      {plan.next && <button type="button" className={styles.button + " h-auto min-h-11 max-w-full whitespace-normal"} onClick={() => plan.next && onSelect(plan.next)}>Revisar siguiente de fase 1<ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0"/></button>}
    </div>
    <p className="text-xs text-slate-600">El filtro no elimina resultados: las descargas conservan los {plan.fullRoundTotal} casos, incluidos los financieros. Una ronda parcial sigue siendo parcial.</p>
    {!plan.valid && <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">Hay resultados ausentes, duplicados o no verificables; no se consideran conformes.</p>}
    {plan.readyForResponsibleReview && <p className="rounded-xl border border-violet-200 bg-violet-100 p-3 text-sm text-violet-950">Los diez casos están declarados conformes. Descarga la ronda para revisión responsable; la aceptación de operación e interfaz sigue pendiente.</p>}
    <details className="min-w-0 rounded-xl border border-violet-100 bg-white p-4">
      <summary className="cursor-pointer font-semibold text-violet-900">Ver los diez recorridos de fase 1</summary>
      <ol className="mt-4 grid min-w-0 gap-3 lg:grid-cols-2">{plan.steps.map((step, index) => <li key={step.id} data-phase-one-case={step.id} className="min-w-0 rounded-xl border border-slate-200 bg-slate-50 p-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-blue-700">{step.track}</p>
        <h3 className="mt-1 font-semibold">{index + 1}. {step.title}</h3>
        <p className="mt-2 text-sm leading-relaxed text-slate-700">{step.detail}</p>
        <button type="button" className={styles.button + " mt-3 h-auto min-h-11 max-w-full whitespace-normal text-left"}
          aria-label={"Fase 1 · revisar: " + step.title} onClick={() => onSelect(step.id)}>Revisar este caso</button>
      </li>)}</ol>
    </details>
  </section>;
}
