"use client";

import { useState } from 'react';
import { ArrowRight, ClipboardList } from 'lucide-react';
import { SectionHeading, operationStyles as styles } from '@/components/operations/OperationsUI';
import { closurePlan, closureStateLabels, type ClosurePlan } from '@/lib/production-closure';
import type { CaseResult } from '@/lib/local-acceptance';

const themes = [
  'border-blue-200 bg-blue-50', 'border-emerald-200 bg-emerald-50',
  'border-violet-200 bg-violet-50', 'border-cyan-200 bg-cyan-50',
  'border-amber-200 bg-amber-50', 'border-teal-200 bg-teal-50',
];
type Filter = 'all' | 'local' | 'environment';

export function ProductionClosureGuide({ results, onReview }: {
  results: readonly CaseResult[];
  onReview: (id: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [filter, setFilter] = useState<Filter>('all');
  let plan: ClosurePlan;
  try { plan = closurePlan(results); }
  catch {
    return <section aria-label="Plan de cierre por fases" className={styles.panel + ' p-5'}>
      <p role="alert">El plan de cierre necesita revisión del catálogo. Los resultados de la ronda se conservan.</p>
    </section>;
  }
  const visible = plan.criteria.filter(item => filter === 'all' || item.scope === filter);
  return <section aria-label="Plan de cierre por fases" className={styles.panel + ' min-w-0 space-y-4 border-cyan-200 bg-gradient-to-br from-cyan-50 via-white to-blue-50 p-5'}>
    <SectionHeading icon={ClipboardList} title="Organizar los cierres pendientes"
      description="Doce criterios en seis fases: responsables, pasos previos y recorridos de esta misma ronda." />
    <div className="grid min-w-0 gap-3 sm:grid-cols-3">
      <div className="min-w-0 rounded-xl border border-blue-100 bg-white p-4">
        <p className="text-sm text-slate-700">Preparación verificada</p>
        <p className="mt-1 text-2xl font-bold text-blue-950" data-testid="closure-baseline">{plan.baseline.percent}%</p>
        <p className="text-xs text-slate-600">{plan.baseline.verified}/{plan.baseline.total} criterios</p>
      </div>
      <div className="min-w-0 rounded-xl border border-violet-100 bg-white p-4">
        <p className="text-sm text-slate-700">Listas para revisión local</p>
        <p className="mt-1 text-2xl font-bold text-violet-950" data-testid="closure-local-ready" aria-live="polite">{plan.local_ready_count}/{plan.local_count}</p>
        <p className="text-xs text-slate-600">Declaraciones pendientes de aceptación</p>
      </div>
      <div className="min-w-0 rounded-xl border border-amber-100 bg-white p-4">
        <p className="text-sm text-slate-700">Entorno y proveedores</p>
        <p className="mt-1 text-2xl font-bold text-amber-950">{plan.environment_count}</p>
        <p className="text-xs text-slate-600">Necesitan evidencia de los responsables</p>
      </div>
    </div>
    <p className="text-sm leading-relaxed text-slate-700">Preparar una fase no acredita su instalación ni aceptación. Las dependencias orientan el trabajo; las declaraciones y descargas conservan el porcentaje verificado.</p>
    <button type="button" className={styles.primaryButton + ' h-auto min-h-11 max-w-full whitespace-normal'}
      aria-expanded={expanded} aria-controls="closure-phase-list" onClick={() => setExpanded(value => !value)}>
      {expanded ? 'Ocultar plan de cierre' : 'Ver plan de cierre'}
    </button>
    <div id="closure-phase-list" hidden={!expanded} className="min-w-0 space-y-4">
      {expanded && <>
        <div aria-label="Filtrar cierres" className="flex min-w-0 flex-wrap gap-2">
          {([['all', 'Todos los cierres'], ['local', 'Cierres locales · ' + plan.local_count], ['environment', 'Entorno y proveedores · ' + plan.environment_count]] as const).map(([value, label]) =>
            <button key={value} type="button" aria-pressed={filter === value}
              className={(filter === value ? styles.primaryButton : styles.button) + ' h-auto min-h-11 max-w-full whitespace-normal'}
              onClick={() => setFilter(value)}>{label}</button>)}
        </div>
        <div className="grid min-w-0 gap-4 lg:grid-cols-2">{plan.phases.map((phase, index) => {
          const selected = visible.filter(item => item.phase === phase.id);
          if (!selected.length) return null;
          return <article key={phase.id} data-closure-phase={phase.id} className={'min-w-0 space-y-3 rounded-2xl border p-4 ' + themes[index % themes.length]}>
            <h3 className="text-base font-bold text-slate-950">Fase {phase.id} · {phase.title}</h3>
            {selected.map(item => <div key={item.id} data-closure-criterion={item.id} aria-label={'Cierre: ' + item.title}
              className="min-w-0 space-y-2 rounded-xl border border-white bg-white/90 p-4">
              <h4 className="font-semibold text-slate-950">{item.title}</h4>
              <p className="text-xs font-semibold text-blue-800">{item.owner}</p>
              <p className="text-sm font-semibold text-slate-800">{closureStateLabels[item.state]}</p>
              {!!item.case_count && <p className="text-sm text-slate-700">{item.counts.passed}/{item.case_count} conformes declarados · Fallos: {item.counts.failed} · Bloqueos: {item.counts.blocked}</p>}
              {!!item.missing_notes && <p className="text-sm text-amber-900">Observaciones por completar: {item.missing_notes}</p>}
              <p className="text-sm leading-relaxed text-slate-700">{item.required_evidence}</p>
              <p className="text-xs leading-relaxed text-slate-600">{item.after.length
                ? 'Preparar tras revisar: ' + item.after.map(id => plan.criteria.find(c => c.id === id)!.title).join('; ') + '.'
                : 'Se puede preparar en paralelo con otras revisiones.'}</p>
              {!!item.case_ids.length && <button type="button"
                className={styles.button + ' h-auto min-h-11 max-w-full whitespace-normal text-left'}
                aria-label={'Ver recorridos: ' + item.title} onClick={() => onReview(item.case_ids[0])}>
                Abrir recorridos existentes<ArrowRight className="h-4 w-4 shrink-0" aria-hidden="true" />
              </button>}
            </div>)}
          </article>;
        })}</div>
      </>}
    </div>
  </section>;
}
