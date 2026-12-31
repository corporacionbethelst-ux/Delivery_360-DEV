import { createHash, webcrypto } from 'crypto';
import { TextDecoder, TextEncoder } from 'util';
import { readAcceptanceRetest } from '@/lib/acceptance-retest-file';
import { initialResults, makeReport, type RoundContext } from '@/lib/local-acceptance';
Object.assign(globalThis, { TextDecoder, TextEncoder });
const cryptoDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'crypto');
beforeAll(() => Object.defineProperty(globalThis, 'crypto', { value: webcrypto, configurable: true }));
afterAll(() => { if (cryptoDescriptor) Object.defineProperty(globalThis, 'crypto', cryptoDescriptor); });
const beforeRevision = 'a'.repeat(40), afterRevision = 'b'.repeat(40);
function original(after = false) {
  const c: RoundContext = { revision: after ? afterRevision : beforeRevision, device: 'PC', browser: 'Chrome', operator_id: '11111111-1111-4111-8111-111111111111',
    operator_role: 'GERENTE', started_at: after ? '2026-12-23T00:02:00.000Z' : '2026-12-23T00:00:00.000Z' };
  return makeReport(c, initialResults().map(r => ({ ...r, status: after ? 'passed' as const : 'failed' as const, note: after ? '' : 'Privado 🚚' })), after ? '2026-12-23T00:03:00.000Z' : '2026-12-23T00:01:00.000Z');
}
const file = (raw: string) => { const bytes = new TextEncoder().encode(raw); return { size: bytes.length, arrayBuffer: jest.fn(async () => bytes.buffer) } as unknown as File; };
test('identifies the exact original UTF8 bytes including JSON formatting', async () => {
  const before = JSON.stringify(original(), null, 2) + '\n', after = JSON.stringify(original(true));
  const result = await readAcceptanceRetest(file(before), file(after), beforeRevision, afterRevision, () => {});
  expect(result.sources.before.sha256).toBe('sha256:' + createHash('sha256').update(before).digest('hex'));
  expect(result.sources.after.sha256).toBe('sha256:' + createHash('sha256').update(after).digest('hex'));
  expect(result.counts.declared_recovered).toBe(15);
});
test('checks both sizes before beginning either private read', async () => {
  const before = file('{}');
  await expect(readAcceptanceRetest(before, { size: 65537 } as File, beforeRevision, afterRevision, () => {})).rejects.toThrow();
  expect(before.arrayBuffer).not.toHaveBeenCalled();
});
test('rejects an invalid member without publishing a valid subset', async () => {
  await expect(readAcceptanceRetest(file(JSON.stringify(original())), file('{"x":1,"x":2}'), beforeRevision, afterRevision, () => {})).rejects.toThrow();
});
test('does not normalize an exterior UTF8 BOM into a different original', async () => {
  await expect(readAcceptanceRetest(file('\ufeff' + JSON.stringify(original())), file(JSON.stringify(original(true))), beforeRevision, afterRevision, () => {})).rejects.toThrow();
});
test('rejects session withdrawal during an asynchronous read', async () => {
  let current = true;
  const before = file(JSON.stringify(original())), after = file(JSON.stringify(original(true)));
  const read = before.arrayBuffer;
  before.arrayBuffer = async () => { const bytes = await read(); current = false; return bytes; };
  await expect(readAcceptanceRetest(before, after, beforeRevision, afterRevision, () => { if (!current) throw Error('retired'); })).rejects.toThrow();
});
