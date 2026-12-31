import { TextEncoder } from 'util';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { AcceptanceCoverageReview } from '@/components/acceptance/AcceptanceCoverageReview';
import { ManagerPageBoundary } from '@/components/layout/ManagerPageBoundary';
import { acceptanceMatrix } from '@/lib/acceptance-matrix';
import { coverageCriteria } from '@/lib/acceptance-coverage';
import { initialResults, makeReport } from '@/lib/local-acceptance';
import { readLocalEvidence } from '@/lib/local-evidence-file';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
import { useAuthStore } from '@/stores/authStore';
import { credentials, deferred, profile } from '../../test-utils/realtime';
jest.mock('@/lib/local-evidence-file', () => ({ readLocalEvidence: jest.fn() }));
jest.mock('@/lib/feedback', () => ({ toast: { info: jest.fn() } }));
jest.mock('next/navigation', () => ({ useRouter: () => ({ replace: jest.fn() }) }));
Object.assign(globalThis, { TextEncoder });
const sha = 'a'.repeat(40), read = jest.mocked(readLocalEvidence);
const matrix = () => acceptanceMatrix([makeReport({ revision: sha, device: 'PC', browser: 'Chrome', operator_id: '11111111-1111-4111-8111-111111111111', operator_role: 'GERENTE', started_at: '2026-12-23T00:00:00.000Z' }, initialResults().map(r => ({ ...r, status: 'passed' as const })), '2026-12-23T00:01:00.000Z')], sha);
const plan = () => ({ schema: 1, format: 'delivery360.acceptance-coverage-plan', revision: sha, targets: coverageCriteria.map(c => ({ criterion: c.id, device: 'PC', browser: 'Chrome', operator_role: 'GERENTE' })) });
const click = (name: string) => fireEvent.click(screen.getByRole('button', { name }));
const open = () => fireEvent.click(screen.getByText('Planificar cobertura local'));
function add(device = 'PC') {
  fireEvent.change(screen.getByLabelText('Dispositivo esperado'), { target: { value: device } });
  fireEvent.change(screen.getByLabelText('Navegador esperado'), { target: { value: 'Chrome' } });
  click('Agregar objetivo de cobertura');
}
beforeEach(() => {
  localStorage.clear(); storeTokens(credentials); useAuthStore.setState({ user: profile, isAuthenticated: true, sessionRevision: 1 });
  read.mockReset(); URL.createObjectURL = jest.fn(() => 'blob:coverage'); URL.revokeObjectURL = jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});
afterEach(() => { cleanup(); clearStoredTokens(); jest.restoreAllMocks(); });
test('requires explicit targets and preserves source matrix, missing equipment and baseline', () => {
  const source = matrix(), before = JSON.stringify(source);
  render(<AcceptanceCoverageReview matrix={source} isCurrent={() => true} />); open();
  expect(screen.getByText(/No hay objetivos definidos/)).toBeVisible();
  add(); expect(screen.getByTestId('coverage-matched')).toHaveTextContent('1/1');
  expect(screen.getByTestId('coverage-ready')).toHaveTextContent('1/1');
  expect(screen.getByTestId('acceptance-coverage')).toHaveTextContent('faltan objetivos');
  fireEvent.change(screen.getByLabelText('Criterio de cobertura'), { target: { value: 'frontend.devices' } }); add('Phone');
  expect(screen.getByText('Sin informe compatible')).toBeVisible();
  expect(screen.getByTestId('coverage-matched')).toHaveTextContent('1/2');
  expect(JSON.stringify(source)).toBe(before); expect(screen.getByTestId('acceptance-coverage')).toHaveTextContent('66%');
});
test('rejects duplicates centrally and clears only after explicit confirmation', () => {
  render(<AcceptanceCoverageReview matrix={matrix()} isCurrent={() => true} />); open(); add(); add();
  expect(screen.getByRole('dialog', { name: 'No se pudo revisar la cobertura' })).toBeVisible(); click('Entendido');
  click('Retirar objetivos de cobertura'); click('Conservar objetivos'); expect(screen.getByTestId('coverage-matched')).toHaveTextContent('1/1');
  click('Retirar objetivos de cobertura'); click('Retirar objetivos'); expect(screen.queryByTestId('acceptance-coverage')).not.toBeInTheDocument();
});
test.each(['actor', 'role', 'inactive', 'credentials', 'selection'])('refuses captured coverage downloads after %s', change => {
  let current = true; render(<AcceptanceCoverageReview matrix={matrix()} isCurrent={() => current} />); open(); add();
  if (change === 'actor') act(() => useAuthStore.setState({ user: { ...profile, id: 'other' } }));
  if (change === 'role') act(() => useAuthStore.setState({ user: { ...profile, role: 'OPERADOR' } }));
  if (change === 'inactive') act(() => useAuthStore.setState({ user: { ...profile, is_active: false } }));
  if (change === 'credentials') localStorage.setItem('access_token', 'unobserved-coverage-change');
  if (change === 'selection') current = false;
  click('Descargar cobertura JSON'); expect(URL.createObjectURL).not.toHaveBeenCalled();
});
test('does not apply a complete imported plan until confirmation and keeps existing targets on cancel', async () => {
  read.mockResolvedValue(JSON.stringify(plan()));
  render(<AcceptanceCoverageReview matrix={matrix()} isCurrent={() => true} />); open(); add('Phone');
  fireEvent.change(screen.getByLabelText('Importar plan de cobertura'), { target: { files: [new File(['{}'], 'plan.json')] } });
  await screen.findByRole('dialog', { name: 'Revisar plan de cobertura' });
  expect(screen.getByTestId('coverage-matched')).toHaveTextContent('0/1'); click('Conservar plan actual');
  expect(screen.getByText('Sin informe compatible')).toBeVisible();
  fireEvent.change(screen.getByLabelText('Importar plan de cobertura'), { target: { files: [new File(['{}'], 'plan.json')] } });
  await screen.findByRole('dialog', { name: 'Revisar plan de cobertura' }); click('Aplicar plan revisado');
  expect(screen.getByTestId('coverage-ready')).toHaveTextContent('3/3');
  expect(screen.getByTestId('acceptance-coverage')).toHaveTextContent('lista para revisión responsable');
});
test('clearing invalidates a pending import without losing the original matrix', async () => {
  const pending = deferred<string>(); read.mockReturnValue(pending.promise);
  render(<AcceptanceCoverageReview matrix={matrix()} isCurrent={() => true} />); open(); add();
  fireEvent.change(screen.getByLabelText('Importar plan de cobertura'), { target: { files: [new File(['{}'], 'private.json')] } });
  click('Retirar objetivos de cobertura'); click('Retirar objetivos');
  await act(async () => pending.resolve(JSON.stringify(plan())));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument(); expect(screen.queryByTestId('acceptance-coverage')).not.toBeInTheDocument();
});
test('invalid imports retain the complete current plan and omit the file payload', async () => {
  read.mockResolvedValue('{"private":"PRIVATE PAYLOAD"}');
  render(<AcceptanceCoverageReview matrix={matrix()} isCurrent={() => true} />); open(); add();
  fireEvent.change(screen.getByLabelText('Importar plan de cobertura'), { target: { files: [new File(['{}'], 'PRIVATE NAME.json')] } });
  const dialog = await screen.findByRole('dialog', { name: 'No se pudo revisar la cobertura' });
  expect(dialog).not.toHaveTextContent('PRIVATE'); expect(screen.getByTestId('coverage-matched')).toHaveTextContent('1/1');
});
test('credential withdrawal removes an open plan review through the private boundary', async () => {
  read.mockResolvedValue(JSON.stringify(plan()));
  render(<ManagerPageBoundary scope="coverage" requireActive><AcceptanceCoverageReview matrix={matrix()} isCurrent={() => true} /></ManagerPageBoundary>);
  open(); add(); fireEvent.change(screen.getByLabelText('Importar plan de cobertura'), { target: { files: [new File(['{}'], 'plan.json')] } });
  await screen.findByRole('dialog', { name: 'Revisar plan de cobertura' });
  act(() => { localStorage.removeItem('access_token'); localStorage.removeItem('refresh_token'); window.dispatchEvent(new StorageEvent('storage', { key: 'access_token' })); });
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument(); expect(screen.queryByTestId('acceptance-coverage')).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Descargar cobertura JSON' })).not.toBeInTheDocument();
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});

test('deactivation retires an open private coverage review and its export controls', async () => {
  read.mockResolvedValue(JSON.stringify(plan()));
  render(<ManagerPageBoundary scope="coverage-active" requireActive><AcceptanceCoverageReview matrix={matrix()} isCurrent={() => true} /></ManagerPageBoundary>);
  open(); add();
  fireEvent.change(screen.getByLabelText('Importar plan de cobertura'), { target: { files: [new File(['{}'], 'plan.json')] } });
  await screen.findByRole('dialog', { name: 'Revisar plan de cobertura' });
  act(() => useAuthStore.setState({ user: { ...profile, is_active: false } }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'Cobertura de aceptación local' })).not.toBeInTheDocument();
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});
