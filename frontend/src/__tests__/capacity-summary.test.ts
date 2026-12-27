import { TextEncoder } from 'util';
Object.assign(global, { TextEncoder });
import fixture from '../../e2e/capacity-summary.fixture.json';
import { readCapacitySummary, readCapacityFile } from '@/lib/capacity-summary';
import { readLocalEvidence } from '@/lib/local-evidence-file';
jest.mock('@/lib/local-evidence-file', () => ({ readLocalEvidence: jest.fn() }));
const sha = 'a'.repeat(40), clone = () => JSON.parse(JSON.stringify(fixture));
test('shared CLI contract retains whole-run p95, slower burst and multicore CPU without approval', () => {
  expect(readCapacitySummary(JSON.stringify(fixture), sha)).toEqual(fixture);
  expect(fixture.latency.worst_round_p95_ms.heartbeat).toBeGreaterThan(1000);
  expect(fixture.resources.api_cpu_peak_percent).toBeGreaterThan(100);
});
test('valid failed SLO remains inspectable and a contradictory green flag is rejected', () => {
  const d = clone(); d.latency.endpoint_p95_ms.heartbeat = 1001; d.latency.within_reference = false;
  expect(readCapacitySummary(JSON.stringify(d), sha).latency.within_reference).toBe(false);
  d.latency.within_reference = true; expect(() => readCapacitySummary(JSON.stringify(d), sha)).toThrow();
  const session = clone(); session.latency.endpoint_p95_ms.session_refresh = 1001; session.latency.within_reference = false;
  expect(readCapacitySummary(JSON.stringify(session), sha).latency.within_reference).toBe(false);
});
test('foreign revision, partial workload, private fields and production claims fail closed', () => {
  const mutations = [(d: ReturnType<typeof clone>) => { d.source_revision = 'b'.repeat(40); },
    (d: ReturnType<typeof clone>) => { d.observed.riders = 49; }, (d: ReturnType<typeof clone>) => { d.observed.worker_concurrency = true; },
    (d: ReturnType<typeof clone>) => { d.otp = 'private'; }, (d: ReturnType<typeof clone>) => { d.production_capacity_verified = true; },
    (d: ReturnType<typeof clone>) => { d.resources.samples = 1; }, (d: ReturnType<typeof clone>) => { d.resources.seconds = 899; },
    (d: ReturnType<typeof clone>) => { d.preservation.database = false; }, (d: ReturnType<typeof clone>) => { delete d.latency.worst_round_p95_ms.profile; }];
  mutations.forEach(mutate => { const d = clone(); mutate(d); expect(() => readCapacitySummary(JSON.stringify(d), sha)).toThrow(); });
  expect(() => readCapacitySummary(JSON.stringify(fixture), 'short')).toThrow();
});
test('duplicate decoded keys, nonfinite numbers, oversized and invalid JSON are rejected', () => {
  const raw = JSON.stringify(fixture);
  for (const text of [raw.replace('"schema":1', '"schema":1,"sch\\u0065ma":1'), raw.replace('"heartbeat":750', '"heartbeat":1e999'), raw+'x', ' '.repeat(65537), '{'])
    expect(() => readCapacitySummary(text, sha)).toThrow();
});
test('the mounted credential guard runs after a slow local read and before publication', async () => {
  jest.mocked(readLocalEvidence).mockResolvedValue(JSON.stringify(fixture));
  const guard = jest.fn(() => { throw Error('retired'); });
  await expect(readCapacityFile(new File(['{}'], 'private.json'), sha, guard)).rejects.toThrow('retired');
});
