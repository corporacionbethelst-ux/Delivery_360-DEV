"use client";
import { Banknote, ArrowRight } from "lucide-react";
import { operationStyles as styles, SectionHeading } from "@/components/operations/OperationsUI";
import { phaseTwoAcceptance } from "@/lib/phase-two-acceptance";
import type { CaseResult } from "@/lib/local-acceptance";

export function PhaseTwoAcceptanceGuide({results,focused,onSelect,onFocus,onShowAll}:{
  results:readonly CaseResult[];focused:boolean;onSelect:(id:string)=>void;onFocus:()=>void;onShowAll:()=>void;
}) {
  const plan=phaseTwoAcceptance(results);
  return <section aria-label="Control de fase 2" className={styles.panel+" min-w-0 space-y-4 border-emerald-200 bg-gradient-to-br from-emerald-50 via-white to-cyan-50 p-5"}>
    <SectionHeading icon={Banknote} title="Fase 2 · Finanzas USD/VES" description="Cinco recorridos financieros de la misma ronda, con revisión administrativa independiente."/>
    <p className="text-xl font-bold text-emerald-950" data-testid="phase-two-declared-count" aria-live="polite">{plan.counts.passed}/{plan.total} conformes declarados en la fase 2</p>
    <p className="text-sm text-slate-700">Fallos: {plan.counts.failed} · Bloqueados: {plan.counts.blocked} · Sin ejecutar: {plan.counts.not_run}. Base USD, VES con BCV conservado y devolución en moneda y tasa originales.</p>
    <p className="text-sm text-slate-700">Usa órdenes y cuentas de prueba autorizadas. La declaración y su revisión corresponden a responsables distintos; no copies referencias bancarias, contactos ni datos privados a observaciones o capturas compartidas.</p>
    <div className="flex min-w-0 flex-col gap-2 sm:flex-row sm:flex-wrap">
      <button type="button" aria-pressed={focused} className={styles.primaryButton+" h-auto min-h-11 max-w-full whitespace-normal"} onClick={onFocus}>Trabajar fase 2 · 5 casos</button>
      <button type="button" aria-pressed={!focused} className={styles.button+" h-auto min-h-11 max-w-full whitespace-normal"} onClick={onShowAll}>Volver a los {plan.fullRoundTotal} casos</button>
      {plan.next&&<button type="button" className={styles.button+" h-auto min-h-11 max-w-full whitespace-normal"} onClick={()=>plan.next&&onSelect(plan.next)}>Revisar siguiente de fase 2<ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0"/></button>}
    </div>
    <p className="text-xs text-slate-600">Las descargas conservan los {plan.fullRoundTotal} casos, también operación e interfaz. Cinco conformes declarados no acreditan aceptación administrativa, conciliación bancaria ni cambios del avance verificado.</p>
    {!plan.valid&&<p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">Hay resultados ausentes, duplicados o no verificables; no se consideran conformes.</p>}
    {plan.readyForResponsibleReview&&<p className="rounded-xl border border-emerald-200 bg-emerald-100 p-3 text-sm text-emerald-950">Los cinco casos están declarados conformes. Descarga la ronda para revisión administrativa; finance.acceptance sigue pendiente.</p>}
    <details className="min-w-0 rounded-xl border border-emerald-100 bg-white p-4">
      <summary className="cursor-pointer font-semibold text-emerald-950">Ver los cinco recorridos financieros</summary>
      <ol className="mt-4 grid min-w-0 gap-3 lg:grid-cols-2">{plan.steps.map((step,index)=><li key={step.id} data-phase-two-case={step.id} className="min-w-0 rounded-xl border border-slate-200 bg-slate-50 p-4">
        <h3 className="font-semibold">{index+1}. {step.title}</h3><p className="mt-2 text-sm leading-relaxed text-slate-700">{step.detail}</p>
        <button type="button" className={styles.button+" mt-3 h-auto min-h-11 max-w-full whitespace-normal text-left"} aria-label={"Fase 2 · revisar: "+step.title} onClick={()=>onSelect(step.id)}>Revisar este caso financiero</button>
      </li>)}</ol>
    </details>
  </section>;
}
