import { baseline, catalog, initialResults, makeReport, summarize, validateContext, type RoundContext } from '@/lib/local-acceptance';
const context: RoundContext = { revision: 'a'.repeat(40), device: 'Android 15', browser: 'Chrome 140', operator_id: '11111111-1111-4111-8111-111111111111', operator_role: 'GERENTE', started_at: '2026-12-23T00:00:00.000Z' };
it('keeps all 13 deficits traceable to the 22/35 baseline', () => {
  expect(baseline).toEqual({ verified: 22, total: 35 }); expect(catalog.pending).toHaveLength(13);
  for (const f of catalog.fronts) expect(catalog.pending.filter(p => p.front === f.id)).toHaveLength(f.total - f.verified);
  expect(new Set(catalog.pending.map(p => p.id)).size).toBe(13);
  expect(new Set(catalog.cases.map(c => c.id)).size).toBe(15);
});
it('starts with fifteen unexecuted cases, without inferring acceptance', () => {
  const r = makeReport(context, initialResults(), context.started_at);
  expect(r.counts).toEqual({ not_run: 15, passed: 0, failed: 0, blocked: 0 }); expect(r.ready_for_review).toBe(false);
  expect(r.acceptance_verified).toBe(false); expect(r.changes_readiness).toBe(false);
});
it.each(['GERENTE', 'SUPERADMIN'] as const)('exports %s declarations without certifying acceptance even when all pass', operator_role => {
  const r = makeReport({ ...context, operator_role }, initialResults().map(r => ({ ...r, status: 'passed' })), context.started_at);
  expect(r.ready_for_review).toBe(true); expect(r.evidence_kind).toBe('operator_declaration');
  expect(r.acceptance_verified).toBe(false); expect(r.baseline).toEqual({ verified: 22, total: 35 }); expect(r.changes_readiness).toBe(false);
});
it.each(['revision', 'device', 'browser', 'operator_id', 'operator_role', 'started_at'] as const)('rejects invalid %s', field => {
  expect(() => validateContext({ ...context, [field]: '' })).toThrow();
});
it.each(['2026-02-31T00:00:00.000Z', '2026-12-23T25:00:00.000Z', '2026-12-23', '2026-12-23T00:00:00.000+00:00'])('rejects invalid/noncanonical UTC %s', started_at => {
  expect(() => validateContext({ ...context, started_at })).toThrow();
});
it.each(['device', 'browser'] as const)('bounds %s and rejects control characters', field => {
  for (const value of ['x'.repeat(121), 'private\u0000value', '   ']) expect(() => validateContext({ ...context, [field]: value })).toThrow();
});
it.each(['failed', 'blocked'] as const)('requires a note for %s', status => {
  const rows = initialResults(); rows[0].status = status;
  expect(() => summarize(rows)).toThrow(); rows[0].note = 'Revisar la acción'; expect(summarize(rows)[status]).toBe(1);
});
it.each(['missing', 'duplicate', 'unknown', 'status', 'long-note', 'control-note'])('rejects %s results', change => {
  const rows = initialResults();
  if (change === 'missing') rows.pop(); if (change === 'duplicate') rows[1].id = rows[0].id;
  if (change === 'unknown') rows[0].id = 'unknown'; if (change === 'status') rows[0].status = 'approved' as never;
  if (change === 'long-note') rows[0].note = 'x'.repeat(501); if (change === 'control-note') rows[0].note = '\u0001';
  expect(() => summarize(rows)).toThrow();
});
it('snapshots results and rejects exports before round start', () => {
  const rows = initialResults(), r = makeReport(context, rows, context.started_at); rows[0].note = 'later';
  expect(r.results[0].note).toBe(''); expect(() => makeReport(context, rows, '2026-12-22T00:00:00.000Z')).toThrow();
});
