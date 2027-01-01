import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { AcceptanceRetestReview } from '@/components/acceptance/AcceptanceRetestReview';
import { ManagerPageBoundary } from '@/components/layout/ManagerPageBoundary';
import { compareAcceptanceRetest } from '@/lib/acceptance-retest';
import { readAcceptanceRetest } from '@/lib/acceptance-retest-file';
import { initialResults, makeReport, type CaseStatus, type RoundContext } from '@/lib/local-acceptance';
import { useAuthStore } from '@/stores/authStore';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
import { credentials, deferred, profile } from '../../test-utils/realtime';
jest.mock('@/lib/acceptance-retest-file', () => ({ readAcceptanceRetest: jest.fn() }));
jest.mock('@/lib/feedback', () => ({ toast: { info: jest.fn() } }));
jest.mock('next/navigation', () => ({ useRouter: () => ({ replace: jest.fn() }) }));
const read = jest.mocked(readAcceptanceRetest), a = 'a'.repeat(40), b = 'b'.repeat(40);
function model() {
  const build = (after: boolean) => {
    const context: RoundContext = { revision: after ? b : a, device: 'PC', browser: 'Chrome', operator_id: '11111111-1111-4111-8111-111111111111',
      operator_role: 'GERENTE', started_at: after ? '2026-12-23T00:02:00.000Z' : '2026-12-23T00:00:00.000Z' };
    const rows = initialResults().map(r => {
      const status: CaseStatus = !after && ['op.create', 'fin.cash'].includes(r.id) ? 'failed' : after && r.id === 'ui.mobile' ? 'failed' : 'passed';
      return { ...r, status, note: status === 'failed' ? 'PRIVATE NOTE' : '' };
    });
    return makeReport(context, rows, after ? '2026-12-23T00:03:00.000Z' : '2026-12-23T00:01:00.000Z');
  };
  return compareAcceptanceRetest(build(false), build(true), a, b, 'sha256:' + 'c'.repeat(64), 'sha256:' + 'd'.repeat(64));
}
const click = (name: string) => fireEvent.click(screen.getByRole('button', { name }));
function select() {
  fireEvent.click(screen.getByText('Comparar dos rondas de aceptación'));
  fireEvent.change(screen.getByLabelText('Revisión Git anterior'), { target: { value: a } });
  fireEvent.change(screen.getByLabelText('Revisión Git posterior'), { target: { value: b } });
  for (const name of ['Ronda anterior JSON', 'Ronda posterior JSON']) fireEvent.change(screen.getByLabelText(name), { target: { files: [new File(['{}'], 'PRIVATE.json')] } });
  click('Revisar dos rondas');
}
async function apply() { await screen.findByRole('dialog', { name: 'Revisar corrección declarada' }); click('Mostrar correcciones revisadas'); }
beforeEach(() => {
  localStorage.clear(); storeTokens(credentials); useAuthStore.setState({ user: profile, isAuthenticated: true, sessionRevision: 1 });
  read.mockReset(); read.mockResolvedValue(model()); URL.createObjectURL = jest.fn(() => 'blob:retest'); URL.revokeObjectURL = jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});
afterEach(() => { cleanup(); clearStoredTokens(); jest.restoreAllMocks(); });
test('requires confirmation and preserves all fifteen rows while filtering', async () => {
  render(<AcceptanceRetestReview />); select();
  await screen.findByRole('dialog', { name: 'Revisar corrección declarada' });
  expect(screen.queryByTestId('acceptance-retest')).not.toBeInTheDocument(); click('Mostrar correcciones revisadas');
  expect(screen.getByTestId('retest-recovered')).toHaveTextContent('2'); expect(screen.getByTestId('retest-regressions')).toHaveTextContent('1');
  expect(document.querySelectorAll('[data-retest-case]')).toHaveLength(15);
  click('Pendientes de nueva revisión'); expect(document.querySelectorAll('[data-retest-case]')).toHaveLength(1);
  expect(screen.getByTestId('acceptance-retest')).toHaveTextContent('66%');
  click('Todos los cambios'); expect(document.querySelectorAll('[data-retest-case]')).toHaveLength(15);
  expect(screen.queryByText('PRIVATE NOTE')).not.toBeInTheDocument();
});
test('reset cancel preserves results and confirmed reset retires files', async () => {
  render(<AcceptanceRetestReview />); select(); await apply();
  click('Retirar comparación de correcciones'); click('Conservar comparación'); expect(screen.getByTestId('acceptance-retest')).toBeInTheDocument();
  click('Retirar comparación de correcciones'); click('Retirar correcciones revisadas');
  expect(screen.queryByTestId('acceptance-retest')).not.toBeInTheDocument(); expect(screen.getByLabelText('Revisión Git anterior')).toHaveValue('');
});
test.each(['actor', 'role', 'inactive', 'credentials', 'logout'])('refuses a retained download after %s', async change => {
  render(<AcceptanceRetestReview />); select(); await apply();
  if (change === 'actor') act(() => useAuthStore.setState({ user: { ...profile, id: 'other' } }));
  if (change === 'role') act(() => useAuthStore.setState({ user: { ...profile, role: 'OPERADOR' } }));
  if (change === 'inactive') act(() => useAuthStore.setState({ user: { ...profile, is_active: false } }));
  if (change === 'credentials') localStorage.setItem('access_token', 'unobserved-retest');
  if (change === 'logout') act(() => useAuthStore.setState({ isAuthenticated: false, user: null }));
  click('Descargar correcciones JSON'); expect(URL.createObjectURL).not.toHaveBeenCalled();
});
test('retiring a pending pair prevents its late preview', async () => {
  const pending = deferred<ReturnType<typeof model>>(); read.mockReturnValue(pending.promise);
  render(<AcceptanceRetestReview />); select(); click('Retirar comparación de correcciones'); click('Retirar correcciones revisadas');
  await act(async () => pending.resolve(model()));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument(); expect(screen.queryByTestId('acceptance-retest')).not.toBeInTheDocument();
});
test('invalid pairs show a private central error without partial results', async () => {
  read.mockRejectedValue(Error('PRIVATE.json PRIVATE PAYLOAD'));
  render(<AcceptanceRetestReview />); select();
  const dialog = await screen.findByRole('dialog', { name: 'No se pudo revisar la corrección' });
  expect(dialog).not.toHaveTextContent('PRIVATE'); expect(screen.queryByTestId('acceptance-retest')).not.toBeInTheDocument();
});
test('deactivation retires an open preview through the page boundary', async () => {
  render(<ManagerPageBoundary scope="retest" requireActive><AcceptanceRetestReview /></ManagerPageBoundary>);
  select(); await screen.findByRole('dialog', { name: 'Revisar corrección declarada' });
  act(() => useAuthStore.setState({ user: { ...profile, is_active: false } }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument(); expect(screen.queryByRole('region', { name: 'Revisar correcciones de aceptación' })).not.toBeInTheDocument();
});
