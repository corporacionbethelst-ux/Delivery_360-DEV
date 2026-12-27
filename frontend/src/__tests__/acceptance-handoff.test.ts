import { acceptanceHandoff } from '@/lib/acceptance-handoff';
import { catalog, initialResults, type RoundContext } from '@/lib/local-acceptance';

const context: RoundContext = { revision: 'a'.repeat(40), device: 'PRIVATE_DEVICE', browser: 'PRIVATE_BROWSER', operator_id: '00000000-0000-4000-8000-000000000001', operator_role: 'GERENTE', started_at: '2026-12-01T00:00:00.000Z' };
const at = '2026-12-01T00:01:00.000Z';

test('exports every case once with its action, route and expectation in three review groups', () => {
  const text = acceptanceHandoff(context, initialResults(), at);
  expect(text.match(/^### /gm)).toHaveLength(15);
  expect(text.match(/^Responsable: /gm)).toHaveLength(3);
  for (const item of catalog.cases) {
    expect(text).toContain(`### ${item.id}: `);
    expect(text).toContain(`Página: ${item.route}`);
  }
  expect(text).toContain('0/15 conformes declarados');
  expect(text).toContain('no aprueba producción');
  expect(text).toContain('/manager/admin/review');
});

test('preserves partial results while omitting notes, account identity and device details', () => {
  const rows = initialResults();
  rows[0] = { ...rows[0], status: 'failed', note: 'PRIVATE_OTP_TOKEN_OR_BANK_DETAILS' };
  rows[1] = { ...rows[1], status: 'passed' };
  const original = JSON.stringify(rows);
  const text = acceptanceHandoff(context, rows, at);
  expect(text).toContain('1/15 conformes declarados; 1 fallos; 0 bloqueos; 13 sin ejecutar');
  expect(text).toContain('Estado declarado: Falló.');
  expect(text).not.toContain('PRIVATE');
  expect(text).not.toContain(context.operator_id);
  expect(JSON.stringify(rows)).toBe(original);
});

test('uses the same identity, result and timestamp guards as the private JSON export', () => {
  expect(() => acceptanceHandoff({ ...context, revision: 'bad' }, initialResults(), at)).toThrow();
  expect(() => acceptanceHandoff(context, [], at)).toThrow();
  const rows = initialResults(); rows[0].status = 'blocked';
  expect(() => acceptanceHandoff(context, rows, at)).toThrow();
  expect(() => acceptanceHandoff(context, initialResults(), '2026-11-01T00:00:00.000Z')).toThrow();
});
