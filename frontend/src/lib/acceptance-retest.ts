import { baseline, catalog, type CaseStatus } from '@/lib/local-acceptance';
import { validateAcceptanceReport } from '@/lib/acceptance-file';

export const RETEST_CHANGES = ['not_retested', 'regressed', 'still_failed', 'still_blocked', 'declared_recovered', 'new_declared_pass', 'remains_passed'] as const;
export type RetestChange = typeof RETEST_CHANGES[number];
export const retestLabels: Record<RetestChange, string> = {
  not_retested: 'Sin nueva prueba', regressed: 'Regresión declarada', still_failed: 'Fallo pendiente',
  still_blocked: 'Bloqueo pendiente', declared_recovered: 'Corrección declarada',
  new_declared_pass: 'Nuevo conforme declarado', remains_passed: 'Conforme conservado',
};
export const resultLabels: Record<CaseStatus, string> = { passed: 'Conforme declarado', failed: 'Falló', blocked: 'Bloqueado', not_run: 'Sin ejecutar' };
const incident = (s: CaseStatus) => s === 'failed' || s === 'blocked';
const fail = (): never => { throw Error('Rondas no comparables. Revisa revisión, contexto, hashes y cronología declarados.'); };
export function retestChange(before: CaseStatus, after: CaseStatus): RetestChange {
  if (after === 'not_run') return 'not_retested';
  if (after === 'failed' || after === 'blocked') return before === 'passed' ? 'regressed' : after === 'failed' ? 'still_failed' : 'still_blocked';
  return incident(before) ? 'declared_recovered' : before === 'passed' ? 'remains_passed' : 'new_declared_pass';
}

/** Original declarations remain separate; this comparison cannot grant authenticity or acceptance. */
export function compareAcceptanceRetest(beforeValue: unknown, afterValue: unknown,
  beforeRevision: string, afterRevision: string, beforeHash: string, afterHash: string) {
  const before = validateAcceptanceReport(beforeValue), after = validateAcceptanceReport(afterValue);
  if (![beforeRevision, afterRevision].every(v => typeof v === 'string' && /^[a-f0-9]{40}$/.test(v))
      || before.context.revision !== beforeRevision || after.context.revision !== afterRevision
      || ![beforeHash, afterHash].every(v => typeof v === 'string' && /^sha256:[a-f0-9]{64}$/.test(v)) || beforeHash === afterHash
      || before.context.operator_role !== after.context.operator_role
      || before.context.device.trim() !== after.context.device.trim() || before.context.browser.trim() !== after.context.browser.trim()
      || after.context.started_at <= before.context.started_at || after.context.started_at < before.exported_at) return fail();
  const cases = catalog.cases.map(c => {
    const b = before.results.find(r => r.id === c.id)!.status, a = after.results.find(r => r.id === c.id)!.status;
    return { id: c.id, criterion: c.criterion, title: c.title, before: b, after: a, change: retestChange(b, a),
      prior_incident: incident(b), needs_followup: a !== 'passed' };
  });
  const counts = Object.fromEntries(RETEST_CHANGES.map(s => [s, cases.filter(c => c.change === s).length])) as Record<RetestChange, number>;
  const criteria = catalog.pending.filter(p => cases.some(c => c.criterion === p.id)).map(p => {
    const selected = cases.filter(c => c.criterion === p.id);
    return { id: p.id, case_count: selected.length, ready_for_responsible_review: selected.every(c => c.after === 'passed') };
  });
  const source = (report: typeof before, hash: string) => ({ revision: report.context.revision, sha256: hash,
    catalog_schema: report.catalog_schema, started_at: report.context.started_at, exported_at: report.exported_at });
  return {
    schema: 1, format: 'delivery360.acceptance-retest', evidence_kind: 'operator_declarations_retest',
    sources: { before: source(before, beforeHash), after: source(after, afterHash) },
    operator_role: after.context.operator_role,
    same_declared_actor: before.context.operator_id.toLowerCase() === after.context.operator_id.toLowerCase(),
    matching_declared_context: true, chronology_declared_only: true,
    baseline: { ...baseline, percent: Math.round(100 * baseline.verified / baseline.total) },
    case_count: cases.length, prior_incident_count: cases.filter(c => c.prior_incident).length,
    unresolved_prior_incident_count: cases.filter(c => c.prior_incident && c.after !== 'passed').length,
    new_incident_count: cases.filter(c => !c.prior_incident && incident(c.after)).length,
    counts, criteria, cases, ready_for_responsible_review: cases.every(c => c.after === 'passed'),
    authenticity_verified: false, acceptance_verified: false, changes_readiness: false,
    identities_included: false, notes_included: false, device_metadata_included: false,
  };
}
export type AcceptanceRetest = ReturnType<typeof compareAcceptanceRetest>;
export type RetestFilter = 'all' | 'followup' | 'recovered' | 'regressed';
export const retestCases = (report: AcceptanceRetest, filter: RetestFilter) => report.cases.filter(c =>
  filter === 'all' || (filter === 'followup' ? c.needs_followup : filter === 'recovered' ? c.change === 'declared_recovered' : c.change === 'regressed'));

export function retestMarkdown(report: AcceptanceRetest) {
  const lines = ['# Revisión declarada de correcciones', '',
    'Autenticidad y aceptación pendientes de revisión responsable. Se conservan ambos originales.', '',
    'Revisión anterior: ' + report.sources.before.revision, 'Hash anterior: ' + report.sources.before.sha256,
    'Revisión posterior: ' + report.sources.after.revision, 'Hash posterior: ' + report.sources.after.sha256,
    'Rol declarado: ' + report.operator_role + '. La coincidencia de contexto y la cronología son declaradas.', '',
    'Preparación conservada: ' + report.baseline.verified + '/' + report.baseline.total + ' (' + report.baseline.percent + '%).',
    'Correcciones declaradas: ' + report.counts.declared_recovered + '. Regresiones: ' + report.counts.regressed + '. Sin nueva prueba: ' + report.counts.not_retested + '.',
    'Incidencias anteriores pendientes: ' + report.unresolved_prior_incident_count + '. Incidencias nuevas: ' + report.new_incident_count + '.', '',
    'Se omiten observaciones, cuentas, dispositivo y navegador. Los hashes identifican bytes, no autoría ni aceptación.', ''];
  for (const row of report.cases) {
    lines.push('### ' + row.id, '', 'Antes: ' + resultLabels[row.before] + '. Después: ' + resultLabels[row.after] + '.',
      'Cambio: ' + retestLabels[row.change] + '.', '');
  }
  lines.push('Ninguna corrección declarada borra la incidencia original ni modifica la preparación productiva.', '');
  return lines.join('\n');
}
