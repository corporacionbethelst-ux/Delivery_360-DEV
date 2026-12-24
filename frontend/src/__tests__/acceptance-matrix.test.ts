import { acceptanceMatrix, matrixCases } from '@/lib/acceptance-matrix';
import { initialResults, makeReport, type CaseStatus } from '@/lib/local-acceptance';

const sha = 'a'.repeat(40);
const report = (status: CaseStatus = 'not_run', actor = '11111111-1111-4111-8111-111111111111') => makeReport({revision: sha, device: 'Linux', browser: 'Chrome', operator_id: actor, operator_role: 'GERENTE', started_at: '2026-12-23T00:00:00.000Z'}, initialResults().map(r => ({...r, status, note: ['failed', 'blocked'].includes(status) ? 'private observation' : ''})), '2026-12-23T00:01:00.000Z');
const other = '22222222-2222-4222-8222-222222222222';
describe('joint acceptance declarations', () => {
  test.each(['failed', 'blocked'] as const)('a pass cannot hide %s', status => {
    const m = acceptanceMatrix([report('passed'), report(status, other)], sha);
    expect(m.cases.every(c => c.state === status && c.conflicting_declarations)).toBe(true);
    expect(matrixCases(m, 'conflicts')).toHaveLength(15);
    expect(m.criteria.every(c => !c.ready_for_responsible_review)).toBe(true);
  });
  test('missing execution on one device remains partial', () => {
    const m = acceptanceMatrix([report('passed'), report('not_run', other)], sha);
    expect(m.cases.every(c => c.state === 'partial')).toBe(true);
    expect(matrixCases(m, 'incomplete')).toHaveLength(15);
  });
  test('all passed declarations still do not certify production', () => {
    const m = acceptanceMatrix([report('passed')], sha);
    expect(m.criteria.every(c => c.ready_for_responsible_review)).toBe(true);
    expect(m.acceptance_verified || m.authenticity_verified || m.changes_readiness).toBe(false);
    expect(m.baseline).toEqual({verified: 22, total: 35});
  });
  test('rejects resumed snapshots of the same round', () => {
    const one = report(); const two = report('passed'); two.exported_at = '2026-12-23T00:02:00.000Z';
    expect(() => acceptanceMatrix([one, two], sha)).toThrow();
  });
  test('different rounds of one actor count as one declared actor', () => {
    const two = report(); two.context.started_at = '2026-12-23T00:00:01.000Z';
    expect(acceptanceMatrix([report(), two], sha).declared_operator_count).toBe(1);
  });
  test('does not retain private notes or account identifiers or mutate input', () => {
    const one = report('failed'); const original = JSON.stringify(one); const m = acceptanceMatrix([one], sha);
    expect(JSON.stringify(one)).toBe(original);
    expect(JSON.stringify(m)).not.toContain('private observation');
    expect(JSON.stringify(m)).not.toContain(one.context.operator_id);
  });
  test('accepts twenty distinct rounds', () => {
    const rows = Array.from({length:20}, (_,i) => {const r = report(); r.context.device = `Device ${i}`;return r;});
    expect(acceptanceMatrix(rows, sha).report_count).toBe(20);
  });
  test.each([[], Array(21).fill(report()), [{...report(), acceptance_verified:true}], [{...report(), counts:{passed:15}}]].map(rows => [rows]))('rejects invalid batches', rows => expect(() => acceptanceMatrix(rows, sha)).toThrow());
  test('rejects mixed revisions and altered declared counts', () => {
    expect(() => acceptanceMatrix([report()], 'b'.repeat(40))).toThrow();
    const r = report(); r.counts.passed = 15;expect(() => acceptanceMatrix([r], sha)).toThrow();
  });
});
