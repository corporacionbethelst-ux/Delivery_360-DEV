import { baseline, catalog, STATUSES, type CaseStatus } from '@/lib/local-acceptance';
import type { AcceptanceMatrix } from '@/lib/acceptance-matrix';

export const COVERAGE_LIMIT = 20;
export const coverageCriteria = catalog.pending.filter(p => catalog.cases.some(c => c.criterion === p.id));
export type CoverageTarget = { criterion: string; device: string; browser: string; operator_role: 'GERENTE' | 'SUPERADMIN' };
export type CoveragePlan = { schema: 1; format: 'delivery360.acceptance-coverage-plan'; revision: string; targets: CoverageTarget[] };
export type CoverageState = 'missing' | 'failed' | 'blocked' | 'not_run' | 'partial' | 'declared_conformant';
export const coverageLabels: Record<CoverageState, string> = {
  missing: 'Sin informe compatible', failed: 'Fallo declarado', blocked: 'Bloqueo declarado',
  not_run: 'Sin ejecutar', partial: 'Cobertura parcial', declared_conformant: 'Conforme declarado',
};
const fail = (): never => { throw Error('Plan de cobertura no verificable. Revisa revisión, objetivos y selección.'); };
const shape = (v: unknown, fields: string[]): Record<string, unknown> => {
  if (!v || typeof v !== 'object' || Array.isArray(v) || Object.keys(v).sort().join(',') !== [...fields].sort().join(',')) return fail();
  return v as Record<string, unknown>;
};
const text = (v: unknown): v is string => typeof v === 'string' && !!v.trim() && v.length <= 120 && !/[\u0000-\u0008\u000b-\u001f\u007f]/.test(v);

export function validateCoveragePlan(value: unknown, revision: string): CoveragePlan {
  const plan = shape(value, ['schema', 'format', 'revision', 'targets']);
  if (!/^[a-f0-9]{40}$/.test(revision) || plan.schema !== 1 || plan.format !== 'delivery360.acceptance-coverage-plan'
      || plan.revision !== revision || !Array.isArray(plan.targets) || plan.targets.length < 1 || plan.targets.length > COVERAGE_LIMIT) return fail();
  const seen = new Set<string>();
  const targets = plan.targets.map(raw => {
    const t = shape(raw, ['criterion', 'device', 'browser', 'operator_role']);
    if (typeof t.criterion !== 'string' || !coverageCriteria.some(c => c.id === t.criterion)
        || !text(t.device) || t.device !== t.device.trim() || !text(t.browser) || t.browser !== t.browser.trim()
        || (t.operator_role !== 'GERENTE' && t.operator_role !== 'SUPERADMIN')) return fail();
    const target: CoverageTarget = { criterion: t.criterion, device: t.device, browser: t.browser, operator_role: t.operator_role };
    const key = JSON.stringify(target);
    if (seen.has(key)) return fail(); seen.add(key); return target;
  });
  return { schema: 1, format: 'delivery360.acceptance-coverage-plan', revision, targets };
}

function validateMatrix(matrix: AcceptanceMatrix) {
  if (!matrix || !/^[a-f0-9]{40}$/.test(matrix.revision) || !Number.isInteger(matrix.report_count) || matrix.report_count < 1 || matrix.report_count > 20
      || !Array.isArray(matrix.origins) || matrix.origins.length !== matrix.report_count
      || !Array.isArray(matrix.cases) || matrix.cases.length !== catalog.cases.length) return fail();
  const indices = matrix.origins.map(o => o.source_index);
  if (new Set(indices).size !== matrix.report_count || indices.some(i => !Number.isInteger(i) || i < 1 || i > matrix.report_count)) return fail();
  for (const origin of matrix.origins) if (!text(origin.device) || !text(origin.browser) || !['GERENTE', 'SUPERADMIN'].includes(origin.operator_role)) return fail();
  for (const item of catalog.cases) {
    const rows = matrix.cases.filter(c => c.id === item.id);
    if (rows.length !== 1 || rows[0].criterion !== item.criterion || rows[0].declarations.length !== matrix.report_count
        || new Set(rows[0].declarations.map(d => d.source_index)).size !== matrix.report_count
        || rows[0].declarations.some(d => !indices.includes(d.source_index) || !STATUSES.includes(d.status))) return fail();
  }
}
const state = (values: CaseStatus[]): CoverageState => !values.length ? 'missing' : values.includes('failed') ? 'failed'
  : values.includes('blocked') ? 'blocked' : values.every(v => v === 'not_run') ? 'not_run' : values.includes('not_run') ? 'partial' : 'declared_conformant';

/** Coverage is declared against an explicit plan; no source incident can disappear outside its targets. */
export function acceptanceCoverage(value: unknown, matrix: AcceptanceMatrix) {
  validateMatrix(matrix);
  const plan = validateCoveragePlan(value, matrix.revision);
  const matching = (t: CoverageTarget) => matrix.origins.filter(o => o.operator_role === t.operator_role && o.device.trim() === t.device && o.browser.trim() === t.browser).map(o => o.source_index);
  const targets = plan.targets.map((t, index) => {
    const sources = matching(t);
    const cases = matrix.cases.filter(c => c.criterion === t.criterion).map(c => {
      const statuses = c.declarations.filter(d => sources.includes(d.source_index)).map(d => d.status);
      const counts = Object.fromEntries(STATUSES.map(s => [s, statuses.filter(v => v === s).length])) as Record<CaseStatus, number>;
      return { id: c.id, state: state(statuses), counts, conflicting_declarations: !!(counts.passed && (counts.failed || counts.blocked)) };
    });
    const statuses = cases.map(c => c.state);
    const targetState: CoverageState = !sources.length ? 'missing' : statuses.includes('failed') ? 'failed' : statuses.includes('blocked') ? 'blocked'
      : statuses.every(s => s === 'not_run') ? 'not_run' : statuses.every(s => s === 'declared_conformant') ? 'declared_conformant' : 'partial';
    return { target_index: index + 1, criterion: t.criterion, operator_role: t.operator_role, source_indices: sources,
      state: targetState, cases, ready_for_responsible_review: targetState === 'declared_conformant' };
  });
  const outside_plan_incidents = matrix.cases.flatMap(c => c.declarations.filter(d =>
    ['failed', 'blocked'].includes(d.status) && !plan.targets.some(t => t.criterion === c.criterion && matching(t).includes(d.source_index))
  ).map(d => ({ case_id: c.id, criterion: c.criterion, source_index: d.source_index, status: d.status })));
  const criteria = coverageCriteria.map(c => {
    const selected = targets.filter(t => t.criterion === c.id), incidents = outside_plan_incidents.filter(i => i.criterion === c.id).length;
    return { id: c.id, target_count: selected.length, outside_plan_incident_count: incidents,
      ready_for_responsible_review: selected.length > 0 && selected.every(t => t.ready_for_responsible_review) && incidents === 0 };
  });
  const used = new Set(targets.flatMap(t => t.source_indices));
  return { schema: 1, format: 'delivery360.acceptance-coverage', revision: plan.revision,
    evidence_kind: 'operator_declarations_against_plan', report_count: matrix.report_count,
    target_count: targets.length, covered_target_count: targets.filter(t => t.source_indices.length > 0).length,
    ready_target_count: targets.filter(t => t.ready_for_responsible_review).length,
    ready_for_responsible_review: criteria.every(c => c.ready_for_responsible_review),
    unmatched_source_indices: matrix.origins.filter(o => !used.has(o.source_index)).map(o => o.source_index),
    outside_plan_incidents, criteria, targets, baseline: { ...baseline, percent: Math.round(100 * baseline.verified / baseline.total) },
    authenticity_verified: false, acceptance_verified: false, changes_readiness: false,
    identities_included: false, notes_included: false, device_metadata_included: false };
}
export type AcceptanceCoverage = ReturnType<typeof acceptanceCoverage>;

export function coverageMarkdown(report: AcceptanceCoverage) {
  const lines = ['# Cobertura declarada de aceptación local', '',
    'Autenticidad y aceptación pendientes de revisión responsable.', '',
    'Revisión declarada: ' + report.revision,
    'Preparación conservada: ' + report.baseline.verified + '/' + report.baseline.total + ' (' + report.baseline.percent + '%).',
    'Objetivos con informes: ' + report.covered_target_count + '/' + report.target_count + '.',
    'Objetivos conformes declarados: ' + report.ready_target_count + '/' + report.target_count + '.',
    'Incidencias fuera del plan: ' + report.outside_plan_incidents.length + '.',
    'Informes sin objetivo compatible: ' + (report.unmatched_source_indices.join(', ') || 'ninguno') + '.', '',
    'Se omiten notas, cuentas, dispositivo y navegador. Los índices remiten a los originales privados.', ''];
  for (const target of report.targets) {
    lines.push('## Objetivo ' + target.target_index, '',
      'Criterio: ' + target.criterion + '. Rol declarado esperado: ' + target.operator_role + '.',
      'Estado: ' + coverageLabels[target.state] + '.',
      'Informes compatibles: ' + (target.source_indices.join(', ') || 'ninguno') + '.');
    for (const row of target.cases) lines.push('- ' + row.id + ': ' + coverageLabels[row.state] + (row.conflicting_declarations ? ' · Declaraciones contradictorias' : '') + '.');
    lines.push('');
  }
  lines.push('## Incidencias fuera del plan', '');
  if (!report.outside_plan_incidents.length) lines.push('Ninguna declarada en la selección.');
  for (const item of report.outside_plan_incidents) lines.push('- Informe ' + item.source_index + ' · ' + item.case_id + ': ' + (item.status === 'failed' ? 'Falló' : 'Bloqueado') + '.');
  lines.push('', 'Un plan completo o una descarga no aprueban criterios ni modifican la preparación productiva.', '');
  return lines.join('\n');
}
