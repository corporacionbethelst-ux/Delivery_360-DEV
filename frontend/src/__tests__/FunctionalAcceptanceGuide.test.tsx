import { fireEvent, render, screen, within, waitFor } from '@testing-library/react';
import { FunctionalAcceptanceGuide } from '@/components/acceptance/FunctionalAcceptanceGuide';
import { FUNCTIONAL_STEPS, functionalAcceptance } from '@/lib/functional-acceptance';
import capacityReference from '@/data/capacity-reference.json';
import { baseline, catalog, initialResults, makeReport } from '@/lib/local-acceptance';

it('links eight existing priorities in operational order without duplicating or changing the fifteen cases', () => {
  const rows = initialResults(); const plan = functionalAcceptance(rows);
  expect(plan.steps.map(s => s.id)).toEqual(['fin.bcv', 'op.create', 'op.assign', 'op.deliver', 'fin.cash', 'fin.mobile', 'fin.refund', 'fin.reconcile']);
  expect(new Set(plan.steps.map(s => s.id)).size).toBe(8); expect(plan.completeRoundTotal).toBe(15);
  plan.steps.forEach(s => expect(catalog.cases.find(c => c.id === s.id)?.title).toBe(s.caseTitle));
  expect(plan.next).toBe('fin.bcv'); expect(baseline).toEqual({ verified: 22, total: 35 });
});
it('navigation reports a case id and cannot mutate frozen results or disclose observations', () => {
  const rows = initialResults().map(r => Object.freeze({ ...r, note: 'PRIVATE-NOTE' })); Object.freeze(rows);
  const select = jest.fn(); render(<FunctionalAcceptanceGuide results={rows} onSelect={select} />);
  fireEvent.click(screen.getByRole('button', { name: 'Revisar próximo caso prioritario' }));
  expect(select).toHaveBeenCalledTimes(1); expect(select).toHaveBeenCalledWith('fin.bcv');
  expect(rows.every(r => r.status === 'not_run')).toBe(true); expect(screen.queryByText('PRIVATE-NOTE')).not.toBeInTheDocument();
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
});
it('keeps an unresolved failure as next even when later priorities were declared conforming', () => {
  const rows = initialResults().map(r => ({ ...r, status: r.id === 'fin.bcv' ? 'failed' as const : r.id === 'op.create' ? 'passed' as const : r.status }));
  const before = JSON.stringify(rows); render(<FunctionalAcceptanceGuide results={rows} onSelect={jest.fn()} />);
  expect(functionalAcceptance(rows).next).toBe('fin.bcv'); expect(screen.getByTestId('functional-declared-count')).toHaveTextContent('1/8');
  expect(JSON.stringify(rows)).toBe(before); expect(within(screen.getByLabelText('Guía de validación funcional')).getByText('Falló')).toBeInTheDocument();
});
it('eight priority declarations leave the other seven cases unrun and cannot grant acceptance', () => {
  const ids = new Set<string>(FUNCTIONAL_STEPS.map(s => s.id)); const rows = initialResults().map(r => ({ ...r, status: ids.has(r.id) ? 'passed' as const : r.status }));
  render(<FunctionalAcceptanceGuide results={rows} onSelect={jest.fn()} />); expect(screen.queryByRole('button', { name: 'Revisar próximo caso prioritario' })).not.toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('no acreditan aceptación');
  const report = makeReport({ revision: 'a'.repeat(40), device: 'Test', browser: 'Chromium', operator_id: '11111111-1111-4111-8111-111111111111', operator_role: 'SUPERADMIN', started_at: '2026-12-25T00:00:00.000Z' }, rows, '2026-12-25T00:01:00.000Z');
  expect(report.counts).toEqual({ not_run: 7, passed: 8, failed: 0, blocked: 0 }); expect(report.ready_for_review).toBe(false);
  expect(report.acceptance_verified).toBe(false); expect(report.changes_readiness).toBe(false); expect(report.baseline).toEqual({ verified: 22, total: 35 });
});
it('distinguishes delivery and refund tracks and never invites bypassing an unavailable OTP', () => {
  render(<FunctionalAcceptanceGuide results={initialResults()} onSelect={jest.fn()} />);
  expect(screen.getByText(/Dos órdenes de prueba: A para entregar y B para devolver/)).toBeVisible();
  expect(screen.getByText(/código autorizado no está disponible/)).toHaveTextContent('Bloqueado');
  expect(screen.getByText(/Usa otra orden B cancelada o fallida/)).toHaveTextContent('moneda y tasa originales');
});
it('lets the reviewer navigate to a specific financial case without declaring it passed', () => {
  const select = jest.fn(); const rows = initialResults(); render(<FunctionalAcceptanceGuide results={rows} onSelect={select} />);
  fireEvent.click(screen.getByRole('button', { name: 'Revisar caso: Devolución con tasa original' }));
  expect(select).toHaveBeenCalledWith('fin.refund'); expect(functionalAcceptance(rows).passed).toBe(0);
});

it('explains recipient delivery and local private mail without generating or declaring a code', () => {
  const rows = initialResults().map(r => Object.freeze({ ...r, note: 'PRIVATE-OTP-NOTE' })); Object.freeze(rows);
  const select = jest.fn(); render(<FunctionalAcceptanceGuide results={rows} onSelect={select} />);
  fireEvent.click(screen.getByRole('button', { name: '¿Dónde recibo el OTP de prueba?' }));
  const dialog = screen.getByRole('dialog', { name: 'Recibir el OTP autorizado' });
  expect(dialog).toHaveTextContent('Gerente o Superadmin'); expect(dialog).toHaveTextContent('buzón local privado');
  expect(dialog).toHaveTextContent('registra Bloqueado'); expect(dialog).toHaveTextContent('no cambies la base de datos');
  expect(within(dialog).queryByRole('textbox')).not.toBeInTheDocument(); expect(dialog).not.toHaveTextContent('PRIVATE-OTP-NOTE');
  expect(select).not.toHaveBeenCalled(); expect(rows.every(r => r.status === 'not_run')).toBe(true);
});
it('closes OTP guidance with Escape and returns keyboard focus to its trigger', async () => {
  render(<FunctionalAcceptanceGuide results={initialResults()} onSelect={jest.fn()} />);
  const trigger = screen.getByRole('button', { name: '¿Dónde recibo el OTP de prueba?' }); fireEvent.click(trigger);
  fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  await waitFor(() => expect(trigger).toHaveFocus());
});
it('closes explanatory guidance without clearing an existing failed declaration', () => {
  const rows = initialResults().map(r => ({ ...r, status: r.id === 'op.create' ? 'failed' as const : r.status, note: r.id === 'op.create' ? 'Incidencia conservada' : '' }));
  const before = JSON.stringify(rows); render(<FunctionalAcceptanceGuide results={rows} onSelect={jest.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: '¿Dónde recibo el OTP de prueba?' }));
  fireEvent.click(screen.getByRole('button', { name: 'Entendido' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument(); expect(JSON.stringify(rows)).toBe(before);
  expect(screen.getByTestId('functional-declared-count')).toHaveTextContent('0/8');
});


it('shows the agreed one-second reference without mutating declarations or granting production capacity', () => {
  const rows = initialResults().map(row => Object.freeze({ ...row })); Object.freeze(rows);
  const before = JSON.stringify(rows); const select = jest.fn(); render(<FunctionalAcceptanceGuide results={rows} onSelect={select} />);
  const reference = screen.getByRole('complementary', { name: 'Referencia de capacidad' });
  expect(reference).toHaveTextContent('50 repartidores'); expect(reference).toHaveTextContent('p95 ≤ 1 segundo');
  expect(reference).toHaveTextContent(`${capacityReference.minimum_duration_seconds / 60} minutos`); expect(reference).toHaveTextContent('puede incumplir');
  expect(reference).toHaveTextContent('servidor definitivo'); expect(reference).toHaveTextContent('no cambia los criterios verificados');
  expect(within(reference).queryByRole('textbox')).not.toBeInTheDocument(); expect(select).not.toHaveBeenCalled();
  expect(JSON.stringify(rows)).toBe(before); expect(functionalAcceptance(rows).passed).toBe(0);
});
it('keeps the approved response goal visible while OTP guidance closes without replacing existing incidents', () => {
  const rows = initialResults().map(row => ({ ...row, status: row.id === 'op.create' ? 'failed' as const : row.status, note: row.id === 'op.create' ? 'Incidencia conservada' : '' }));
  const before = JSON.stringify(rows); render(<FunctionalAcceptanceGuide results={rows} onSelect={jest.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: '¿Dónde recibo el OTP de prueba?' })); fireEvent.click(screen.getByRole('button', { name: 'Entendido' }));
  expect(screen.getByRole('complementary', { name: 'Referencia de capacidad' })).toBeVisible();
  expect(JSON.stringify(rows)).toBe(before); expect(screen.getByTestId('functional-declared-count')).toHaveTextContent('0/8');
});
