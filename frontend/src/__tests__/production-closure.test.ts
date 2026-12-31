import boundaries from '@/data/acceptance-text-boundaries.json';
import layout from '@/data/production-closure.json';
import { baseline, catalog, initialResults, makeReport, type RoundContext } from '@/lib/local-acceptance';
import { closureHandoff, closurePlan, validateClosureLayout } from '@/lib/production-closure';

const context: RoundContext = { revision: 'a'.repeat(40), device: 'Private device', browser: 'Private browser', operator_id: '11111111-1111-4111-8111-111111111111', operator_role: 'GERENTE', started_at: '2026-12-23T00:00:00.000Z' };
const clone = () => JSON.parse(JSON.stringify(layout));

it('maps exactly twelve deficits to the six phases with three local reviews and nine environment reviews', () => {
  const plan = closurePlan(initialResults());
  expect(plan.pending_count).toBe(12); expect(plan.phases).toHaveLength(6);
  expect(plan.local_count).toBe(3); expect(plan.environment_count).toBe(9); expect(plan.local_ready_count).toBe(0);
  expect(new Set(plan.criteria.map(c => c.id))).toEqual(new Set(catalog.pending.map(c => c.id)));
  expect(plan.baseline).toEqual({ ...baseline, percent: 66 });
  expect(plan.criteria.filter(c => c.scope === 'environment').every(c => c.state === 'needs_evidence')).toBe(true);
});
it.each(['extra', 'schema', 'phase', 'phase-duplicate', 'phase-title', 'missing', 'duplicate', 'unknown', 'scope', 'local-mismatch', 'self', 'foreign', 'duplicate-after', 'cycle'])('rejects a %s closure layout without inferring a plan', mode => {
  const source = clone();
  if (mode === 'extra') source.private = 'do not copy';
  if (mode === 'schema') source.schema = true;
  if (mode === 'phase') source.criteria[0].phase = 7;
  if (mode === 'phase-duplicate') source.phases[1].id = source.phases[0].id;
  if (mode === 'phase-title') source.phases[0].title = ' ';
  if (mode === 'missing') source.criteria.pop();
  if (mode === 'duplicate') source.criteria[1] = source.criteria[0];
  if (mode === 'unknown') source.criteria[0].id = 'not-in-catalog';
  if (mode === 'scope') source.criteria[0].scope = ['local'];
  if (mode === 'local-mismatch') source.criteria[0].scope = 'environment';
  if (mode === 'self') source.criteria[0].after = [source.criteria[0].id];
  if (mode === 'foreign') source.criteria[0].after = ['not-in-catalog'];
  if (mode === 'duplicate-after') source.criteria[1].after = [source.criteria[0].id, source.criteria[0].id];
  if (mode === 'cycle') { source.criteria[0].after = [source.criteria[1].id]; source.criteria[1].after = [source.criteria[0].id]; }
  expect(() => validateClosureLayout(source)).toThrow('catálogo vigente');
});
it('distinguishes local readiness from responsible acceptance and preserves immutable input', () => {
  const rows = initialResults().map(row => ({ ...row, status: 'passed' as const, note: 'Private observation' }));
  const before = JSON.stringify(rows), plan = closurePlan(rows);
  expect(plan.local_ready_count).toBe(3);
  expect(plan.criteria.filter(c => c.scope === 'local').every(c => c.state === 'ready_for_review')).toBe(true);
  expect(plan.acceptance_verified).toBe(false); expect(plan.authenticity_verified).toBe(false); expect(plan.changes_readiness).toBe(false);
  expect(plan.baseline.percent).toBe(66); expect(JSON.stringify(plan)).not.toContain('Private observation');
  expect(JSON.stringify(rows)).toBe(before);
});
it('retains incidents and missing-note indicators without exporting invalid observations', () => {
  const rows = initialResults(); rows[0].status = 'failed';
  const plan = closurePlan(rows), operation = plan.criteria.find(c => c.id === 'operations.acceptance')!;
  expect(operation.state).toBe('issues_declared'); expect(operation.missing_notes).toBe(1);
  expect(() => closureHandoff(context, rows, context.started_at)).toThrow();
  rows[0].note = 'A private error'; rows[1].status = 'blocked'; rows[1].note = 'A private blocker';
  const corrected = closurePlan(rows);
  expect(corrected.criteria.find(c => c.id === 'operations.acceptance')?.counts).toMatchObject({ failed: 1, blocked: 1 });
  expect(corrected.local_ready_count).toBe(0);
});
it.each(['missing', 'duplicate', 'status', 'long', 'control'])('does not prepare a local review from %s rows', mode => {
  const rows = initialResults().map(r => ({ ...r, status: 'passed' as const })) as ReturnType<typeof initialResults>;
  if (mode === 'missing') rows.pop();
  if (mode === 'duplicate') rows[1].id = rows[0].id;
  if (mode === 'status') rows[0].status = 'certified' as never;
  if (mode === 'long') rows[0].note = '🚚'.repeat(251);
  if (mode === 'control') rows[0].note = '\u0000';
  const plan = closurePlan(rows);
  expect(plan.local_ready_count).toBe(0);
  expect(plan.criteria.filter(c => c.scope === 'local').every(c => c.state === 'invalid')).toBe(true);
});
it('exports every criterion and its owner without notes, accounts or device metadata', () => {
  const rows = initialResults(); rows[0].status = 'failed'; rows[0].note = 'PRIVATE INCIDENT';
  const text = closureHandoff(context, rows, context.started_at);
  expect(text.match(/^### /gm)).toHaveLength(12); expect(text.match(/^## Fase /gm)).toHaveLength(6);
  for (const item of catalog.pending) { expect(text).toContain('### ' + item.id + ':'); expect(text).toContain(item.owner); }
  for (const secret of [rows[0].note, context.operator_id, context.device, context.browser]) expect(text).not.toContain(secret);
  expect(text).toContain(context.revision); expect(text).toContain('23/35 (66%)'); expect(text).toContain('Ninguna descarga aprueba criterios');
});
it.each(boundaries.cases)('shares Python UTF-16 boundary $id', item => {
  const rows = initialResults(), value = item.unit.repeat(item.count);
  const changed = { ...context };
  if (item.field === 'note') rows[0].note = value;
  else changed[item.field as 'device' | 'browser'] = value;
  const run = () => makeReport(changed, rows, context.started_at);
  if (item.valid) expect(run).not.toThrow(); else expect(run).toThrow();
});
