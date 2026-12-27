import { TextDecoder, TextEncoder } from 'util';
import { initialResults, makeReport, type RoundContext } from '@/lib/local-acceptance';
import { parseAcceptanceJson, readAcceptanceReport, readAcceptanceFile, validateAcceptanceReport } from '@/lib/acceptance-file';
Object.assign(global, { TextDecoder, TextEncoder });
const context: RoundContext = { revision: 'a'.repeat(40), device: 'Linux', browser: 'Chrome', operator_id: '11111111-1111-4111-8111-111111111111', operator_role: 'SUPERADMIN', started_at: '2026-12-23T00:00:00.000Z' };
const { started_at: _start, ...identity } = context;
const report = () => makeReport(context, initialResults(), context.started_at);
it('round trips a previous v1 declaration without approving it', () => {
  const input = report(), raw = JSON.stringify(input), result = readAcceptanceReport(raw, identity);
  expect(result).toEqual(input); expect(result.acceptance_verified).toBe(false); expect(result.changes_readiness).toBe(false);
  result.results[0].note = 'changed'; expect(input.results[0].note).toBe('');
});
it('preserves historical catalog-v1 reports and requires the matching baseline for each version', () => {
  const old = { ...report(), catalog_schema: 1, baseline: { verified: 22, total: 35 } };
  const result = validateAcceptanceReport(old);
  expect(result.catalog_schema).toBe(1);
  expect(result.baseline).toEqual(old.baseline);
  expect(result.acceptance_verified).toBe(false);
  expect(validateAcceptanceReport(report()).catalog_schema).toBe(2);
  for (const data of [
    { ...old, baseline: { verified: 23, total: 35 } },
    { ...report(), baseline: { verified: 22, total: 35 } },
    { ...report(), catalog_schema: 3 },
    { ...old, catalog_schema: true },
  ]) expect(() => validateAcceptanceReport(data)).toThrow();
});
it.each(['operator_id', 'operator_role', 'revision', 'device', 'browser'] as const)('refuses a different %s', key => {
  expect(() => readAcceptanceReport(JSON.stringify(report()), { ...identity, [key]: 'different' })).toThrow();
});
it.each(['root', 'context', 'counts', 'row', 'escaped'])('rejects duplicate decoded keys at %s', where => {
  let raw = JSON.stringify(report());
  if (where === 'root') raw = raw.replace('"schema":1', '"schema":1,"schema":1');
  if (where === 'context') raw = raw.replace('"device":"Linux"', '"device":"Linux","device":"Linux"');
  if (where === 'counts') raw = raw.replace('"not_run":15', '"not_run":15,"not_run":15');
  if (where === 'row') raw = raw.replace('"status":"not_run"', '"status":"not_run","status":"not_run"');
  if (where === 'escaped') raw = raw.replace('"schema":1', '"schema":1,"\\u0073chema":1');
  expect(() => readAcceptanceReport(raw, identity)).toThrow();
});
it.each(['', 'null', '[1,2,]', '{"a":1,}', '{"a":NaN}', '{"a":Infinity}', '{"a":1e0}', '{"a":1.0}', '{"a":01}', '{} {}', '\ufeff{}', '['.repeat(10) + '0' + ']'.repeat(10)])('rejects malformed or out-of-contract JSON %s', raw => {
  expect(() => readAcceptanceReport(raw, identity)).toThrow();
});
it('parses escaped punctuation without treating string data as object keys', () => {
  const data = report(); data.results[0].note = 'Texto: "schema":1, { [ ] } \\ y 🙂';
  expect(readAcceptanceReport(JSON.stringify(data), identity).results[0].note).toBe(data.results[0].note);
});
it.each(['extra', 'approval', 'baseline', 'counts', 'missing', 'duplicate', 'note', 'date', 'ready'])('rejects %s tampering', mode => {
  const data = report();
  if (mode === 'extra') Object.assign(data, { token: 'private' });
  if (mode === 'approval') data.acceptance_verified = true;
  if (mode === 'baseline') data.baseline.verified = 35;
  if (mode === 'counts') data.counts.passed = 15;
  if (mode === 'missing') data.results.pop();
  if (mode === 'duplicate') data.results[1].id = data.results[0].id;
  if (mode === 'note') data.results[0].status = 'failed';
  if (mode === 'date') data.context.started_at = '2026-02-31T00:00:00.000Z';
  if (mode === 'ready') data.ready_for_review = true;
  expect(() => validateAcceptanceReport(data)).toThrow();
});
it('bounds UTF-8 bytes, nodes and empty identity', () => {
  expect(() => parseAcceptanceJson(' '.repeat(65537))).toThrow();
  expect(() => parseAcceptanceJson('[' + new Array(1201).fill('0').join(',') + ']')).toThrow();
  expect(() => readAcceptanceReport(JSON.stringify(report()), {} as never)).toThrow();
});
it('guards before and after file IO and refuses invalid UTF-8', async () => {
  const bytes = new TextEncoder().encode(JSON.stringify(report())); const guard = jest.fn();
  await expect(readAcceptanceFile({ size: bytes.length, arrayBuffer: async () => bytes.buffer } as File, identity, guard)).resolves.toEqual(report());
  expect(guard).toHaveBeenCalledTimes(3);
  const invalid = new Uint8Array([0xff]);
  await expect(readAcceptanceFile({ size: 1, arrayBuffer: async () => invalid.buffer } as File, identity, guard)).rejects.toThrow();
  const stale = jest.fn().mockImplementationOnce(() => {}).mockImplementation(() => { throw Error('changed'); });
  await expect(readAcceptanceFile({ size: bytes.length, arrayBuffer: async () => bytes.buffer } as File, identity, stale)).rejects.toThrow();
});
it('bounds a stalled file read and does not accept a late result', async () => {
  jest.useFakeTimers();
  try {
    const promise = readAcceptanceFile({ size: 1, arrayBuffer: () => new Promise(() => {}) } as File, identity, () => {});
    const rejected = expect(promise).rejects.toThrow('Lectura local agotada');
    jest.advanceTimersByTime(5000); await rejected; expect(jest.getTimerCount()).toBe(0);
  } finally { jest.useRealTimers(); }
});
