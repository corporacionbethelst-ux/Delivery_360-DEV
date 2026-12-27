import catalog from '@/data/production-acceptance.json';

export { catalog };
export const reportBaselines: Readonly<Record<number, { verified: number; total: number }>> = {
  1: { verified: 22, total: 35 },
  2: { verified: 23, total: 35 },
};
export const STATUSES = ['not_run', 'passed', 'failed', 'blocked'] as const;
export type CaseStatus = typeof STATUSES[number];
export type CaseResult = { id: string; status: CaseStatus; note: string };
export type RoundContext = {
  revision: string; device: string; browser: string;
  operator_id: string; operator_role: 'GERENTE' | 'SUPERADMIN'; started_at: string;
};
export const baseline = {
  verified: catalog.fronts.reduce((n, f) => n + f.verified, 0),
  total: catalog.fronts.reduce((n, f) => n + f.total, 0),
};
export const initialResults = (): CaseResult[] => catalog.cases.map(({ id }) => ({ id, status: 'not_run', note: '' }));
const text = (v: unknown, max: number) => typeof v === 'string' && v.trim().length > 0 && v.length <= max && !/[\u0000-\u0008\u000b-\u001f\u007f]/.test(v);
export function validateContext(c: RoundContext): void {
  if (c.revision.length !== 40 || !/^[a-f0-9]{40}$/.test(c.revision) || !text(c.device, 120) || !text(c.browser, 120)
      || c.operator_id.length !== 36 || !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(c.operator_id)
      || !['GERENTE', 'SUPERADMIN'].includes(c.operator_role)
      || c.started_at.length !== 24 || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(c.started_at)
      || !Number.isFinite(Date.parse(c.started_at)) || new Date(c.started_at).toISOString() !== c.started_at)
    throw new Error('Indica la revisión Git completa (40 caracteres), el dispositivo y el navegador. La sesión debe seguir vigente.');
}
export function summarize(results: CaseResult[]) {
  if (results.length !== catalog.cases.length || new Set(results.map(r => r.id)).size !== results.length
      || results.some(r => !catalog.cases.some(c => c.id === r.id) || !STATUSES.includes(r.status)
        || typeof r.note !== 'string' || r.note.length > 500 || /[\u0000-\u0008\u000b-\u001f\u007f]/.test(r.note)
        || (['failed', 'blocked'].includes(r.status) && !r.note.trim())))
    throw new Error('Revisa los resultados: los fallos y bloqueos necesitan una observación breve (sin datos privados).');
  return Object.fromEntries(STATUSES.map(s => [s, results.filter(r => r.status === s).length])) as Record<CaseStatus, number>;
}
export function makeReport(context: RoundContext, results: CaseResult[], exportedAt = new Date().toISOString()) {
  validateContext(context);
  validateContext({ ...context, started_at: exportedAt });
  if (exportedAt < context.started_at) throw new Error('Revisa la fecha del equipo antes de exportar.');
  const counts = summarize(results);
  return {
    schema: 1, format: 'delivery360.local-acceptance', catalog_schema: catalog.schema,
    evidence_kind: 'operator_declaration', acceptance_verified: false,
    changes_readiness: false, context: { ...context }, exported_at: exportedAt,
    results: results.map(r => ({ ...r })), counts,
    ready_for_review: counts.passed === catalog.cases.length,
    baseline: { ...baseline },
  };
}
