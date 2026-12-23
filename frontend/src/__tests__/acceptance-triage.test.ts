import { acceptanceCriteria, visibleAcceptanceCases } from '@/lib/acceptance-triage';
import { initialResults } from '@/lib/local-acceptance';
it('keeps three five-case criteria distinct from global readiness', () => {
  const groups = acceptanceCriteria(initialResults()); expect(groups).toHaveLength(3);
  for (const group of groups) { expect(group.total).toBe(5); expect(group.counts.not_run).toBe(5); expect(group.ready_for_responsible_review).toBe(false); }
});
it('shows missing observations while editing without changing or approving the row', () => {
  const rows=initialResults();rows[0].status='failed'; const before=JSON.stringify(rows),groups=acceptanceCriteria(rows);
  expect(groups[0].counts.failed).toBe(1);expect(groups[0].missing_notes).toBe(1);expect(JSON.stringify(rows)).toBe(before);
});
it('counts complete declarations as ready only for responsible review', () => {
  const rows=initialResults().map(r=>({...r,status:'passed' as const}));
  expect(acceptanceCriteria(rows).every(g=>g.ready_for_responsible_review)).toBe(true);
});
it.each(['all','issues','not_run'] as const)('filters %s without losing hidden results', filter => {
  const rows=initialResults();rows[0].status='failed';rows[0].note='Fallo';rows[1].status='blocked';rows[1].note='Bloqueo';rows[2].status='passed';
  const before=JSON.stringify(rows),visible=visibleAcceptanceCases(rows,filter);
  expect(visible).toHaveLength(filter==='all'?15:filter==='issues'?2:12);expect(JSON.stringify(rows)).toBe(before);
});
