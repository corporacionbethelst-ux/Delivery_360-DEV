import fixtures from '@/data/acceptance-retest-cases.json';
import { compareAcceptanceRetest, retestCases, retestMarkdown } from '@/lib/acceptance-retest';
import { initialResults, makeReport, type CaseStatus, type RoundContext } from '@/lib/local-acceptance';
const beforeRevision = 'a'.repeat(40), afterRevision = 'b'.repeat(40), beforeHash = 'sha256:' + 'c'.repeat(64), afterHash = 'sha256:' + 'd'.repeat(64);
function report(status: CaseStatus, after = false) {
  const context: RoundContext = { revision: after ? afterRevision : beforeRevision, device: 'PRIVATE DEVICE', browser: 'PRIVATE BROWSER',
    operator_id: after ? '22222222-2222-4222-8222-222222222222' : '11111111-1111-4111-8111-111111111111', operator_role: 'GERENTE',
    started_at: after ? '2026-12-23T00:02:00.000Z' : '2026-12-23T00:00:00.000Z' };
  return makeReport(context, initialResults().map(r => ({ ...r, status, note: ['failed', 'blocked'].includes(status) ? 'PRIVATE NOTE' : '' })), after ? '2026-12-23T00:03:00.000Z' : '2026-12-23T00:01:00.000Z');
}
const compare = (b: unknown, a: unknown) => compareAcceptanceRetest(b, a, beforeRevision, afterRevision, beforeHash, afterHash);
test.each(fixtures.cases)('shares Python transition $id', item => {
  const before = report(item.before as CaseStatus), after = report(item.after as CaseStatus, true), original = JSON.stringify([before, after]);
  const result = compare(before, after);
  expect(result.cases).toHaveLength(15); expect(result.cases.every(c => c.change === item.change)).toBe(true);
  expect(result.counts[item.change as keyof typeof result.counts]).toBe(15);
  expect(result.ready_for_responsible_review).toBe(item.ready);
  expect(result.criteria.every(c => c.ready_for_responsible_review === item.ready)).toBe(true);
  expect(result.baseline).toEqual({ verified: 23, total: 35, percent: 66 });
  expect(result.acceptance_verified || result.authenticity_verified || result.changes_readiness).toBe(false);
  expect(result.same_declared_actor).toBe(false); expect(JSON.stringify([before, after])).toBe(original);
});
test.each(['device', 'browser', 'role', 'wrong-before-revision', 'wrong-after-revision', 'same-round', 'overlap', 'missing-case', 'counts', 'approval'])('rejects %s pairs atomically', mode => {
  const before = report('failed'), after = report('passed', true);
  if (mode === 'device') after.context.device = 'Other';
  if (mode === 'browser') after.context.browser = 'Other';
  if (mode === 'role') after.context.operator_role = 'SUPERADMIN';
  if (mode === 'wrong-before-revision') before.context.revision = afterRevision;
  if (mode === 'wrong-after-revision') after.context.revision = beforeRevision;
  if (mode === 'same-round') after.context.started_at = before.context.started_at;
  if (mode === 'overlap') after.context.started_at = '2026-12-23T00:00:30.000Z';
  if (mode === 'missing-case') after.results.pop();
  if (mode === 'counts') after.counts.passed = 14;
  if (mode === 'approval') (after as any).acceptance_verified = true;
  expect(() => compare(before, after)).toThrow();
});
test.each(['same', 'short', 'prefix'])('rejects %s byte identities', mode => {
  expect(() => compareAcceptanceRetest(report('failed'), report('passed', true), beforeRevision, afterRevision,
    beforeHash, mode === 'same' ? beforeHash : mode === 'short' ? 'sha256:a' : 'd'.repeat(64))).toThrow();
});
test('supports a new round on the same revision and normalized exterior whitespace', () => {
  const before = report('blocked'), after = report('passed', true);
  after.context.revision = beforeRevision; after.context.device = '\ufeffPRIVATE DEVICE\u00a0';
  after.context.browser = '\u2007PRIVATE BROWSER\u2007'; after.context.operator_id = before.context.operator_id;
  const result = compareAcceptanceRetest(before, after, beforeRevision, beforeRevision, beforeHash, afterHash);
  expect(result.counts.declared_recovered).toBe(15); expect(result.same_declared_actor).toBe(true);
  expect(result.acceptance_verified).toBe(false);
});
test('keeps unexecuted prior incidents unresolved and all fifteen cases in the handoff', () => {
  const result = compare(report('failed'), report('not_run', true));
  expect(result.unresolved_prior_incident_count).toBe(15); expect(result.ready_for_responsible_review).toBe(false);
  expect(retestCases(result, 'recovered')).toHaveLength(0); expect(retestCases(result, 'followup')).toHaveLength(15);
  const text = retestMarkdown(result);
  expect(text.match(/^### /gm)).toHaveLength(15);
  for (const secret of ['PRIVATE NOTE', 'PRIVATE DEVICE', 'PRIVATE BROWSER', '11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222'])
    expect(text + JSON.stringify(result)).not.toContain(secret);
  expect(text).toContain(beforeHash); expect(text).toContain(afterHash); expect(text).toContain('23/35 (66%)');
});
