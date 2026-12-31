import fixtures from '@/data/acceptance-coverage-cases.json';
import { acceptanceCoverage, coverageCriteria, coverageMarkdown, validateCoveragePlan } from '@/lib/acceptance-coverage';
import { acceptanceMatrix } from '@/lib/acceptance-matrix';
import { catalog, initialResults, makeReport, type CaseStatus } from '@/lib/local-acceptance';
const revision = 'a'.repeat(40);
const plan = () => ({ schema: 1, format: 'delivery360.acceptance-coverage-plan', revision,
  targets: coverageCriteria.map(c => ({ criterion: c.id, device: 'PC', browser: 'Chrome', operator_role: 'GERENTE' })) });
const reportsFor = (items: typeof fixtures.cases[number]['reports']) => items.map((item, i) => {
  const results = initialResults().map(r => {
    const status = ((item.patches as unknown as Record<string, string>)[r.id] || item.status) as CaseStatus;
    return { ...r, status, note: ['failed', 'blocked'].includes(status) ? 'PRIVATE OBSERVATION' : '' };
  });
  return makeReport({ revision, device: item.device, browser: item.browser, operator_role: item.role as 'GERENTE',
    operator_id: '11111111-1111-4111-8111-111111111111', started_at: '2026-12-23T00:00:0' + i + '.000Z' }, results, '2026-12-23T00:01:00.000Z');
});
test.each(fixtures.cases)('shares Python coverage scenario $id', item => {
  const source = reportsFor(item.reports), before = JSON.stringify(source);
  const model = acceptanceCoverage({ ...plan(), targets: item.targets }, acceptanceMatrix(source, revision));
  expect(model.targets.map(t => t.state)).toEqual(item.states);
  expect(model.ready_for_responsible_review).toBe(item.ready);
  expect(model.covered_target_count).toBe(item.matched);
  expect(model.outside_plan_incidents).toHaveLength(item.outside);
  expect(model.baseline).toEqual({ verified: 23, total: 35, percent: 66 });
  expect(model.acceptance_verified || model.authenticity_verified || model.changes_readiness).toBe(false);
  expect(JSON.stringify(model)).not.toContain('PRIVATE OBSERVATION');
  expect(JSON.stringify(model)).not.toContain(source[0].context.operator_id);
  expect(JSON.stringify(source)).toBe(before);
});
test.each(['extra', 'schema', 'revision', 'empty', 'too-many', 'duplicate', 'criterion', 'role', 'outer-space', 'empty-text', 'control', 'astral-over'])('rejects %s plan metadata', mode => {
  const data: any = plan();
  if (mode === 'extra') data.acceptance_verified = true;
  if (mode === 'schema') data.schema = true;
  if (mode === 'revision') data.revision = 'b'.repeat(40);
  if (mode === 'empty') data.targets = [];
  if (mode === 'too-many') data.targets = Array.from({ length: 21 }, (_, i) => ({ ...data.targets[0], device: 'Device' + i }));
  if (mode === 'duplicate') data.targets[1] = { ...data.targets[0] };
  if (mode === 'criterion') data.targets[0].criterion = 'infrastructure.server-domain';
  if (mode === 'role') data.targets[0].operator_role = 'OPERADOR';
  if (mode === 'outer-space') data.targets[0].device = ' PC ';
  if (mode === 'empty-text') data.targets[0].browser = '';
  if (mode === 'control') data.targets[0].browser = 'private\u0000';
  if (mode === 'astral-over') data.targets[0].device = '🚚'.repeat(61);
  expect(() => validateCoveragePlan(data, revision)).toThrow();
});
test('accepts exactly twenty explicit targets and the shared UTF16 text limit', () => {
  const data = plan(); data.targets = Array.from({ length: 20 }, (_, i) => ({ ...data.targets[0], device: 'Device' + i }));
  data.targets[0].device = '🚚'.repeat(60);
  expect(validateCoveragePlan(data, revision).targets).toHaveLength(20);
});
test('exports every target and outside incident without notes, accounts or equipment names', () => {
  const item = fixtures.cases.find(c => c.id === 'outside-failures')!, source = reportsFor(item.reports);
  const model = acceptanceCoverage(plan(), acceptanceMatrix(source, revision)), text = coverageMarkdown(model);
  expect(text.match(/^## Objetivo /gm)).toHaveLength(3); expect(model.outside_plan_incidents).toHaveLength(15);
  for (const secret of ['PRIVATE OBSERVATION', source[0].context.operator_id, 'PC', 'Chrome', 'Phone']) expect(text + JSON.stringify(model)).not.toContain(secret);
  expect(text).toContain('23/35 (66%)'); expect(text).toContain('Informe 2 · op.create: Falló');
});
test.each(['origins', 'case', 'declarations', 'status'])('rejects an inconsistent internal %s matrix before export', mode => {
  const item = fixtures.cases[0], matrix = acceptanceMatrix(reportsFor(item.reports), revision);
  if (mode === 'origins') matrix.origins[0].source_index = 2;
  if (mode === 'case') matrix.cases[1].id = matrix.cases[0].id;
  if (mode === 'declarations') matrix.cases[0].declarations = [];
  if (mode === 'status') matrix.cases[0].declarations[0].status = 'certified' as never;
  expect(() => acceptanceCoverage(plan(), matrix)).toThrow();
});
test('validates a full fifteen-case source even when its plan covers only one criterion', () => {
  expect(catalog.cases).toHaveLength(15);
  const source = reportsFor(fixtures.cases[0].reports); source[0].results.pop();
  expect(() => acceptanceMatrix(source, revision)).toThrow();
});

test('rejects duplicate round identities that differ only by ECMAScript exterior whitespace', () => {
  const one = reportsFor(fixtures.cases[0].reports)[0], two = JSON.parse(JSON.stringify(one));
  two.context.device = '\ufeffPC\u00a0'; two.context.browser = '\u2007Chrome\u2007';
  expect(() => acceptanceMatrix([one, two], revision)).toThrow();
});
