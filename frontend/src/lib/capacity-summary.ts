import profile from '@/data/business-worker-reference.json';
import { parseOperationalJson } from '@/lib/operational-report-file';
import { readLocalEvidence } from '@/lib/local-evidence-file';

const endpoints = ['heartbeat', 'profile', 'owned_orders'] as const;
export type CapacityEndpoint = typeof endpoints[number];
const measuredEndpoints = [...endpoints, 'session_refresh', 'session_identity'] as const;
type MeasuredEndpoint = typeof measuredEndpoints[number];
export type CapacitySummary = {
  schema: 1; format: 'delivery360.capacity-summary'; evidence_kind: 'local_worker_review';
  source_revision: string; profile_id: string; scope: string;
  observed: { riders: number; duration_seconds: number; rounds: number; requests: number; gps_owned_requests: number;
    order_cycles: number; business_requests: number; sla_tasks: number; alerts: number; deduplicated_tasks: number; worker_concurrency: number; protected_tables: number };
  latency: { basis: string; limit_ms: number; endpoint_p95_ms: Record<MeasuredEndpoint, number>;
    worst_round_p95_ms: Record<CapacityEndpoint, number>; within_reference: boolean };
  preservation: { database: true; uploads: true; fixtures_removed: true; worker_stopped: true };
  resources: { samples: number; seconds: number; affinity_cpus: number; api_cpu_peak_percent: number;
    api_memory_peak_bytes: number; maximum_database_connections: number };
  authenticity_verified: false; acceptance_verified: false; production_capacity_verified: false; changes_readiness: false;
};
const invalid = (): never => { throw Error('Resumen de capacidad no verificable.'); };
const exact = (value: unknown, keys: readonly string[]): value is Record<string, unknown> => !!value && typeof value === 'object'
  && !Array.isArray(value) && Object.keys(value).length === keys.length && keys.every(key => Object.prototype.hasOwnProperty.call(value, key));
const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 1e12;
const integer = (value: unknown): value is number => finite(value) && Number.isSafeInteger(value);

/** Inspect only the declared aggregate. This cannot authenticate or recompute the original samples. */
export function readCapacitySummary(raw: string, revision: string): CapacitySummary {
  if (!/^[a-f0-9]{40}$/.test(revision)) return invalid();
  const d = parseOperationalJson(raw);
  if (!exact(d, ['schema', 'format', 'evidence_kind', 'source_revision', 'profile_id', 'scope', 'observed', 'latency', 'preservation', 'resources',
    'authenticity_verified', 'acceptance_verified', 'production_capacity_verified', 'changes_readiness'])
    || d.schema !== 1 || d.format !== 'delivery360.capacity-summary' || d.evidence_kind !== 'local_worker_review'
    || d.source_revision !== revision || d.profile_id !== profile.id || d.scope !== profile.scope
    || ['authenticity_verified', 'acceptance_verified', 'production_capacity_verified', 'changes_readiness'].some(k => d[k] !== false)) return invalid();
  const expected = { riders: 50, duration_seconds: 900, rounds: 61, requests: 9350, gps_owned_requests: 9150,
    order_cycles: 15, business_requests: 90, sla_tasks: 30, alerts: 15, deduplicated_tasks: 15, worker_concurrency: 1 };
  if (!exact(d.observed, [...Object.keys(expected), 'protected_tables'])) return invalid();
  const observed = d.observed;
  if (Object.entries(expected).some(([key, value]) => observed[key] !== value)
    || !integer(observed.protected_tables) || observed.protected_tables < 55 || observed.protected_tables > 10000) return invalid();
  if (!exact(d.latency, ['basis', 'limit_ms', 'endpoint_p95_ms', 'worst_round_p95_ms', 'within_reference'])
    || d.latency.basis !== profile.latency_basis || d.latency.limit_ms !== profile.maximum_p95_ms
    || !exact(d.latency.endpoint_p95_ms, measuredEndpoints) || !exact(d.latency.worst_round_p95_ms, endpoints)) return invalid();
  const latency = d.latency, p95 = latency.endpoint_p95_ms as Record<string, unknown>, worst = latency.worst_round_p95_ms as Record<string, unknown>;
  if (measuredEndpoints.some(key => !finite(p95[key])) || endpoints.some(key => !finite(worst[key]))
    || latency.within_reference !== measuredEndpoints.every(key => (p95[key] as number) <= profile.maximum_p95_ms)) return invalid();
  if (!exact(d.preservation, ['database', 'uploads', 'fixtures_removed', 'worker_stopped']) || Object.values(d.preservation).some(v => v !== true)) return invalid();
  if (!exact(d.resources, ['samples', 'seconds', 'affinity_cpus', 'api_cpu_peak_percent', 'api_memory_peak_bytes', 'maximum_database_connections'])) return invalid();
  const resources = d.resources;
  if (['samples', 'affinity_cpus', 'api_memory_peak_bytes', 'maximum_database_connections'].some(key => !integer(resources[key]) || (resources[key] as number) < 1)
    || (resources.samples as number) < 30 || (resources.affinity_cpus as number) > 1024
    || !finite(resources.seconds) || resources.seconds < 900 || !finite(resources.api_cpu_peak_percent)) return invalid();
  return d as unknown as CapacitySummary;
}

export async function readCapacityFile(file: File, revision: string, guard: () => void) {
  const raw = await readLocalEvidence(file, guard);
  guard(); const report = readCapacitySummary(raw, revision); guard(); return report;
}
