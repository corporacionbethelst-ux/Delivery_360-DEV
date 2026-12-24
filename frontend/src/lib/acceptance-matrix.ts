import { baseline, catalog, STATUSES, type CaseStatus } from '@/lib/local-acceptance';
import { validateAcceptanceReport, type AcceptanceReport } from '@/lib/acceptance-file';

export const MATRIX_LIMIT = 20;
export type MatrixState = 'failed' | 'blocked' | 'not_run' | 'partial' | 'declared_conformant';
export const matrixLabels: Record<MatrixState, string> = {
  failed: 'Fallo declarado', blocked: 'Bloqueo declarado', not_run: 'Sin ejecutar',
  partial: 'Cobertura parcial', declared_conformant: 'Conforme declarado',
};

/** Same precedence and round identity as the offline Python matrix. Never approves acceptance. */
export function acceptanceMatrix(input: unknown[], revision: string) {
  if (!/^[a-f0-9]{40}$/.test(revision) || !Array.isArray(input) || input.length < 1 || input.length > MATRIX_LIMIT)
    throw Error('Revisa la revisión y selecciona entre 1 y 20 informes.');
  const reports = input.map(validateAcceptanceReport);
  const identities = new Set<string>();
  for (const report of reports) {
    const c = report.context;
    const key = JSON.stringify([c.operator_id.toLowerCase(), c.operator_role, c.revision, c.device.trim(), c.browser.trim(), c.started_at]);
    if (c.revision !== revision || identities.has(key)) throw Error('Revisión distinta o ronda repetida.');
    identities.add(key);
  }
  const cases = catalog.cases.map(item => {
    const declarations = reports.map((report, index) => ({ source_index: index + 1, status: report.results.find(r => r.id === item.id)!.status }));
    const counts = Object.fromEntries(STATUSES.map(status => [status, declarations.filter(d => d.status === status).length])) as Record<CaseStatus, number>;
    const state: MatrixState = counts.failed ? 'failed' : counts.blocked ? 'blocked' : counts.not_run === reports.length ? 'not_run' : counts.not_run ? 'partial' : 'declared_conformant';
    return { id: item.id, criterion: item.criterion, title: item.title, counts, state,
      conflicting_declarations: !!(counts.passed && (counts.failed || counts.blocked)), declarations };
  });
  const criteria = catalog.pending.filter(p => cases.some(c => c.criterion === p.id)).map(p => {
    const selected = cases.filter(c => c.criterion === p.id);
    return { ...p, case_count: selected.length, ready_for_responsible_review: selected.every(c => c.state === 'declared_conformant') };
  });
  return {
    revision, report_count: reports.length,
    declared_operator_count: new Set(reports.map(r => r.context.operator_id.toLowerCase())).size,
    // Keep only declared origin metadata needed for review. Never retain notes or account IDs.
    origins: reports.map((r, i) => ({ source_index: i + 1, operator_role: r.context.operator_role,
      device: r.context.device, browser: r.context.browser, started_at: r.context.started_at, exported_at: r.exported_at })),
    cases, criteria, baseline: { ...baseline },
    authenticity_verified: false as const, acceptance_verified: false as const, changes_readiness: false as const,
  };
}
export type AcceptanceMatrix = ReturnType<typeof acceptanceMatrix>;
export type MatrixFilter = 'all' | 'issues' | 'incomplete' | 'conflicts';
export const matrixCases = (matrix: AcceptanceMatrix, filter: MatrixFilter) => matrix.cases.filter(c =>
  filter === 'all' || (filter === 'issues' ? ['failed', 'blocked'].includes(c.state) : filter === 'conflicts' ? c.conflicting_declarations : ['not_run', 'partial'].includes(c.state)));

export const validateMatrixReports = (reports: AcceptanceReport[], revision: string) => acceptanceMatrix(reports, revision);
