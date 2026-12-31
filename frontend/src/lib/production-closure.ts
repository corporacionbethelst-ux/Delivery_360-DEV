import layout from '@/data/production-closure.json';
import { baseline, catalog, makeReport, STATUSES, type CaseResult, type CaseStatus, type RoundContext } from '@/lib/local-acceptance';

export type ClosureScope = 'local' | 'environment';
export type ClosureState = 'invalid' | 'needs_cases' | 'issues_declared' | 'ready_for_review' | 'needs_evidence';
export type ClosureLayout = {
  schema: 1;
  phases: { id: number; title: string }[];
  criteria: { id: string; phase: number; scope: ClosureScope; after: string[] }[];
};
export const CLOSURE_DOWNLOAD_NOTICE = 'Plan de cierre preparado para descargar: 12 criterios, sin observaciones ni cuentas. La aceptación sigue pendiente.';
const fail = (): never => { throw Error('El plan de cierre no coincide con el catálogo vigente.'); };
const shape = (value: unknown, names: string[]): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)
      || Object.keys(value).sort().join(',') !== [...names].sort().join(',')) return fail();
  return value as Record<string, unknown>;
};
const safeText = (value: unknown, max: number) => typeof value === 'string'
  && value.length <= max && !/[\u0000-\u0008\u000b-\u001f\u007f]/.test(value);

export function validateClosureLayout(value: unknown = layout): ClosureLayout {
  const data = shape(value, ['schema', 'phases', 'criteria']);
  if (data.schema !== 1 || !Array.isArray(data.phases) || data.phases.length !== 6
      || !Array.isArray(data.criteria) || data.criteria.length !== catalog.pending.length) return fail();
  const phaseIds = new Set<number>();
  for (const raw of data.phases) {
    const phase = shape(raw, ['id', 'title']);
    if (typeof phase.id !== 'number' || !Number.isInteger(phase.id) || phase.id < 1 || phase.id > 6
        || phaseIds.has(phase.id) || !safeText(phase.title, 120) || !(phase.title as string).trim()) return fail();
    phaseIds.add(phase.id);
  }
  const pending = new Set(catalog.pending.map(p => p.id)), ids = new Set<string>();
  for (const raw of data.criteria) {
    const row = shape(raw, ['id', 'phase', 'scope', 'after']);
    if (typeof row.id !== 'string' || !pending.has(row.id) || ids.has(row.id)
        || typeof row.phase !== 'number' || !phaseIds.has(row.phase)
        || (row.scope !== 'local' && row.scope !== 'environment') || !Array.isArray(row.after)
        || row.after.length > pending.size || row.after.some(v => typeof v !== 'string' || !pending.has(v) || v === row.id)
        || new Set(row.after).size !== row.after.length) return fail();
    const hasCases = catalog.cases.some(c => c.criterion === row.id);
    if ((row.scope === 'local') !== hasCases) return fail();
    ids.add(row.id);
  }
  const normalized = data as unknown as ClosureLayout;
  const visiting = new Set<string>(), finished = new Set<string>();
  const visit = (id: string): void => {
    if (visiting.has(id)) return fail();
    if (finished.has(id)) return;
    visiting.add(id);
    normalized.criteria.find(row => row.id === id)!.after.forEach(visit);
    visiting.delete(id); finished.add(id);
  };
  normalized.criteria.forEach(row => visit(row.id));
  return normalized;
}

export function closurePlan(rows: readonly CaseResult[]) {
  const source = validateClosureLayout();
  const values: readonly unknown[] = Array.isArray(rows) ? rows : [];
  const validRow = (value: unknown): value is CaseResult => {
    if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
    const row = value as CaseResult;
    return typeof row.id === 'string' && catalog.cases.some(c => c.id === row.id)
      && STATUSES.includes(row.status) && safeText(row.note, 500);
  };
  const clean = values.filter(validRow);
  const validRound = values.length === catalog.cases.length && clean.length === values.length
    && new Set(clean.map(r => r.id)).size === catalog.cases.length;
  const criteria = source.criteria.map(spec => {
    const item = catalog.pending.find(p => p.id === spec.id)!;
    const cases = catalog.cases.filter(c => c.criterion === spec.id).map(c => {
      const matches = clean.filter(r => r.id === c.id);
      return { id: c.id, status: matches.length === 1 ? matches[0].status : 'not_run' as CaseStatus,
        missing_note: matches.length === 1 && ['failed', 'blocked'].includes(matches[0].status) && !matches[0].note.trim() };
    });
    const counts = Object.fromEntries(STATUSES.map(s => [s, cases.filter(c => c.status === s).length])) as Record<CaseStatus, number>;
    const missing_notes = cases.filter(c => c.missing_note).length;
    const ready = spec.scope === 'local' && validRound && counts.passed === cases.length && !missing_notes;
    const state: ClosureState = spec.scope === 'environment' ? 'needs_evidence' : !validRound ? 'invalid'
      : counts.failed || counts.blocked ? 'issues_declared' : ready ? 'ready_for_review' : 'needs_cases';
    return { ...item, phase: spec.phase, scope: spec.scope, after: [...spec.after], case_count: cases.length,
      case_ids: cases.map(c => c.id), counts, missing_notes, state, ready_for_responsible_review: ready };
  });
  return {
    schema: 1 as const, format: 'delivery360.closure-plan' as const, catalog_schema: catalog.schema,
    evidence_kind: 'operator_declaration_plan' as const,
    baseline: { ...baseline, percent: Math.round(100 * baseline.verified / baseline.total) },
    pending_count: criteria.length, local_count: criteria.filter(c => c.scope === 'local').length,
    environment_count: criteria.filter(c => c.scope === 'environment').length,
    local_ready_count: criteria.filter(c => c.ready_for_responsible_review).length,
    phases: source.phases.map(p => ({ ...p })), criteria,
    authenticity_verified: false as const, acceptance_verified: false as const, changes_readiness: false as const,
  };
}
export type ClosurePlan = ReturnType<typeof closurePlan>;
export const closureStateLabels: Record<ClosureState, string> = {
  invalid: 'Resultados no verificables', needs_cases: 'Completar recorridos',
  issues_declared: 'Revisar fallos o bloqueos', ready_for_review: 'Lista para revisión responsable',
  needs_evidence: 'Requiere evidencia del entorno',
};
const plain = (value: string) => value.replace(/[\\\x60*_{}[\]<>#|!]/g, '\\$&').replace(/[\r\n]+/g, ' ');

export function closureHandoff(context: RoundContext, rows: CaseResult[], exportedAt?: string) {
  const report = makeReport(context, rows, exportedAt);
  const plan = closurePlan(report.results);
  const lines = ['# Plan de cierre de preparación productiva', '',
    'Declaración del probador. Autenticidad y aceptación pendientes de revisión responsable.', '',
    'Revisión declarada: ' + report.context.revision, 'Exportado UTC: ' + report.exported_at, '',
    'Preparación verificada conservada: ' + plan.baseline.verified + '/' + plan.baseline.total + ' (' + plan.baseline.percent + '%).',
    'Criterios pendientes: ' + plan.pending_count + '. Revisiones locales preparadas: ' + plan.local_ready_count + '/' + plan.local_count + '.', '',
    'El orden de preparación es una guía de trabajo. Cada paso conserva su evidencia y aceptación pendientes.',
    'Se omiten observaciones, cuentas, dispositivo y navegador. Conserva los informes JSON originales privados.', ''];
  for (const phase of plan.phases) {
    lines.push('## Fase ' + phase.id + ': ' + plain(phase.title), '');
    for (const item of plan.criteria.filter(c => c.phase === phase.id)) {
      lines.push('### ' + item.id + ': ' + plain(item.title), '',
        'Responsable: ' + plain(item.owner), 'Estado declarado: ' + closureStateLabels[item.state] + '.');
      if (item.case_count) lines.push('Recorridos: ' + item.counts.passed + '/' + item.case_count + ' conformes declarados; fallos ' + item.counts.failed + '; bloqueos ' + item.counts.blocked + '.');
      lines.push('Preparar tras revisar: ' + (item.after.length ? item.after.join(', ') : 'sin requisito previo en este plan') + '.',
        'Evidencia requerida: ' + plain(item.required_evidence), '');
    }
  }
  lines.push('Ninguna descarga aprueba criterios, verifica infraestructura ni cambia el porcentaje productivo.', '');
  return lines.join('\n');
}
