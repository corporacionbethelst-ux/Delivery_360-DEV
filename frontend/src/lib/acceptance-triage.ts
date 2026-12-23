import { catalog, STATUSES, type CaseResult, type CaseStatus } from '@/lib/local-acceptance';
export type AcceptanceFilter = 'all' | 'issues' | 'not_run';
export const visibleAcceptanceCases = (rows: CaseResult[], filter: AcceptanceFilter) => rows.filter(r =>
  filter === 'all' || (filter === 'issues' ? r.status === 'failed' || r.status === 'blocked' : r.status === 'not_run'));

/** Editing can temporarily leave an observation empty; export still validates it. */
export function acceptanceCriteria(rows: CaseResult[]) {
  return catalog.pending.filter(p => catalog.cases.some(c => c.criterion === p.id)).map(criterion => {
    const ids = catalog.cases.filter(c => c.criterion === criterion.id).map(c => c.id);
    const selected = rows.filter(r => ids.includes(r.id));
    const counts = Object.fromEntries(STATUSES.map(s => [s, selected.filter(r => r.status === s).length])) as Record<CaseStatus, number>;
    return { ...criterion, total: ids.length, counts,
      missing_notes: selected.filter(r => ['failed', 'blocked'].includes(r.status) && !r.note.trim()).length,
      ready_for_responsible_review: selected.length === ids.length && counts.passed === ids.length };
  });
}
