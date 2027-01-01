import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { AcceptanceDraftProtection } from '@/components/acceptance/AcceptanceDraftProtection';
import Page from '@/app/(dashboard)/manager/admin/acceptance/page';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
import { initialResults, makeReport, type RoundContext } from '@/lib/local-acceptance';

const owner = '11111111-1111-4111-8111-111111111111';
let mockAuth = { isAuthenticated: true, user: { is_active: true, id: owner, role: 'SUPERADMIN' } };
const mockPush = jest.fn(), mockReplace = jest.fn();
jest.mock('@/stores/authStore', () => ({ useAuthStore: Object.assign((select?: (s: typeof mockAuth) => unknown) => select ? select(mockAuth) : mockAuth, { getState: () => mockAuth }) }));
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: mockPush, replace: mockReplace }) }));
jest.mock('@/lib/feedback', () => ({ toast: { info: jest.fn() } }));
jest.mock('@/lib/acceptance-file', () => ({ ...jest.requireActual('@/lib/acceptance-file'), readAcceptanceFile: jest.fn() }));
import { readAcceptanceFile } from '@/lib/acceptance-file';

const click = (name: string) => act(() => { fireEvent.click(screen.getByRole('button', { name })); });
const saveLabel = 'He guardado el informe JSON actualizado';
function start() {
  fireEvent.change(screen.getByLabelText('Revisión Git (40 caracteres)'), { target: { value: 'a'.repeat(40) } });
  fireEvent.change(screen.getByLabelText('Dispositivo'), { target: { value: 'PC Windows' } });
  fireEvent.change(screen.getByLabelText('Navegador'), { target: { value: 'Chrome de prueba' } });
  click('Iniciar ronda');
}
function unload() {
  const event = new Event('beforeunload', { cancelable: true });
  act(() => { window.dispatchEvent(event); });
  return event.defaultPrevented;
}
beforeEach(() => {
  jest.clearAllMocks(); clearStoredTokens(); storeTokens({ access_token: 'draft-test', refresh_token: 'draft-refresh' });
  mockAuth = { isAuthenticated: true, user: { is_active: true, id: owner, role: 'SUPERADMIN' } };
  URL.createObjectURL = jest.fn(() => 'blob:draft'); URL.revokeObjectURL = jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});
afterEach(() => { clearStoredTokens(); jest.restoreAllMocks(); });

it('guards refresh until the current JSON is downloaded and explicitly confirmed as saved', () => {
  render(<Page />); expect(unload()).toBe(false); start();
  expect(unload()).toBe(true);
  expect(screen.getByRole('button', { name: saveLabel })).toBeDisabled();
  click('Descargar informe JSON');
  expect(unload()).toBe(true);
  expect(screen.getByRole('button', { name: saveLabel })).toBeEnabled();
  click(saveLabel);
  expect(unload()).toBe(false);
  expect(screen.getByLabelText('Conservación del borrador')).toHaveTextContent('Copia conservada');
  expect(screen.getByLabelText('Avance verificado')).toHaveTextContent('66%');
});
it('invalidates an exported snapshot on any result or note change, even if the row is filtered out', () => {
  render(<Page />); start(); click('Descargar informe JSON');
  fireEvent.change(screen.getByLabelText('Resultado: Crear una orden USD'), { target: { value: 'passed' } });
  expect(screen.getByRole('button', { name: saveLabel })).toBeDisabled();
  click('Descargar informe JSON'); click(saveLabel);
  fireEvent.change(screen.getByLabelText('Observación: Crear una orden USD'), { target: { value: 'New test observation' } });
  click('Trabajar fase 2 · 5 casos');
  expect(screen.queryByLabelText('Observación: Crear una orden USD')).not.toBeInTheDocument();
  expect(unload()).toBe(true);
  expect(screen.getByRole('button', { name: saveLabel })).toBeDisabled();
});
it.each(['Descargar recorrido de aceptación', 'Descargar plan de cierre'])('%s never certifies a saved private declaration', name => {
  render(<Page />); start(); click(name);
  expect(screen.getByRole('button', { name: saveLabel })).toBeDisabled();
  expect(unload()).toBe(true);
});
it('keeps edits and the exit guard after generation or validation failures', () => {
  render(<Page />); start();
  fireEvent.change(screen.getByLabelText('Resultado: Crear una orden USD'), { target: { value: 'failed' } });
  click('Descargar informe JSON');
  expect(URL.createObjectURL).not.toHaveBeenCalled(); click('Entendido');
  expect(screen.getByRole('button', { name: saveLabel })).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Observación: Crear una orden USD'), { target: { value: 'Controlled issue' } });
  jest.mocked(URL.createObjectURL).mockImplementationOnce(() => { throw new Error('private draft error'); });
  click('Descargar informe JSON');
  expect(screen.getByRole('dialog')).not.toHaveTextContent('private draft error'); click('Entendido');
  expect(screen.getByRole('button', { name: saveLabel })).toBeDisabled();
  expect(unload()).toBe(true);
});
it('cancels navigation in a central modal, preserves results, and leaves only after explicit confirmation', () => {
  render(<Page />); start();
  fireEvent.change(screen.getByLabelText('Resultado: Crear una orden USD'), { target: { value: 'passed' } });
  fireEvent.click(screen.getByRole('link', { name: 'Revisar informes de varios responsables' }));
  let dialog = screen.getByRole('dialog', { name: '¿Salir de la ronda sin guardar?' });
  expect(mockPush).not.toHaveBeenCalled();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Continuar con la ronda' }));
  expect(screen.getByTestId('declared-count')).toHaveTextContent('1/15');
  fireEvent.click(screen.getByRole('link', { name: 'Revisar informes de varios responsables' }));
  dialog = screen.getByRole('dialog', { name: '¿Salir de la ronda sin guardar?' });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Salir y retirar borrador' }));
  expect(mockPush).toHaveBeenCalledTimes(1); expect(mockPush).toHaveBeenCalledWith('/manager/admin/review');
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});
it.each(['actor', 'inactive', 'logout', 'credentials'])('rejects a captured save confirmation after %s', change => {
  render(<Page />); start(); click('Descargar informe JSON');
  const button = screen.getByRole('button', { name: saveLabel });
  if (change === 'actor') mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: '22222222-2222-4222-8222-222222222222' } };
  if (change === 'inactive') mockAuth.user.is_active = false;
  if (change === 'logout') mockAuth.isAuthenticated = false;
  if (change === 'credentials') localStorage.setItem('access_token', 'unobserved-draft');
  act(() => { fireEvent.click(button); });
  expect(screen.queryByText('Copia conservada de esta versión de la ronda')).not.toBeInTheDocument();
  expect(mockPush).not.toHaveBeenCalled();
});
it('does not block logout or retain guards after unmount', () => {
  const view = render(<Page />); start(); expect(unload()).toBe(true);
  mockAuth.isAuthenticated = false; expect(unload()).toBe(false);
  view.unmount(); expect(unload()).toBe(false);
});
it('reset discards only after confirmation and makes the next round require a new download', () => {
  render(<Page />); start(); click('Descargar informe JSON'); click(saveLabel);
  click('Preparar otra ronda'); click('Conservar ronda'); expect(unload()).toBe(false);
  click('Preparar otra ronda'); click('Retirar borrador y continuar'); expect(unload()).toBe(false);
  start(); expect(unload()).toBe(true); expect(screen.getByRole('button', { name: saveLabel })).toBeDisabled();
});
it('an imported file already preserves its original results; subsequent edits need a new copy', async () => {
  const context: RoundContext = { revision: 'a'.repeat(40), device: 'PC Windows', browser: 'Chrome de prueba', operator_id: owner, operator_role: 'SUPERADMIN', started_at: '2026-12-23T00:00:00.000Z' };
  const rows = initialResults(); rows[0].status = 'passed';
  jest.mocked(readAcceptanceFile).mockResolvedValueOnce(makeReport(context, rows, context.started_at));
  render(<Page />);
  fireEvent.change(screen.getByLabelText('Revisión Git (40 caracteres)'), { target: { value: context.revision } });
  fireEvent.change(screen.getByLabelText('Dispositivo'), { target: { value: context.device } });
  fireEvent.change(screen.getByLabelText('Navegador'), { target: { value: context.browser } });
  await act(async () => { fireEvent.change(screen.getByLabelText('Informe de aceptación a revisar'), { target: { files: [new File(['{}'], 'round.json')] } }); });
  click('Retomar ronda revisada'); expect(unload()).toBe(false);
  fireEvent.change(screen.getByLabelText('Observación: Crear una orden USD'), { target: { value: 'New observation' } });
  expect(unload()).toBe(true); expect(screen.getByRole('button', { name: saveLabel })).toBeDisabled();
});
it.each([
  { href: '/manager/admin/review', target: '_blank' },
  { href: '/manager/admin/review', download: true },
  { href: '#same-page' },
  { href: 'https://example.test/help' },
  { href: '/manager/admin/review', ctrlKey: true },
  { href: '/manager/admin/review', metaKey: true },
])('preserves native link semantics: %j', spec => {
  render(<AcceptanceDraftProtection dirty assertOwner={() => {}} onError={jest.fn()} />);
  const anchor = document.createElement('a'); anchor.href = spec.href;
  if ('target' in spec) anchor.target = spec.target!;
  if ('download' in spec) anchor.download = 'copy.json';
  const event = new MouseEvent('click', { cancelable: true, button: 0, ctrlKey: 'ctrlKey' in spec, metaKey: 'metaKey' in spec });
  Object.defineProperty(event, 'target', { value: anchor });
  act(() => { document.dispatchEvent(event); });
  expect(event.defaultPrevented).toBe(false);
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});
it('rechecks the owner at confirmed navigation and does not reuse a stale destination', () => {
  const guard = jest.fn(), error = jest.fn();
  render(<AcceptanceDraftProtection dirty assertOwner={guard} onError={error} />);
  const anchor = document.createElement('a'); anchor.href = '/manager/admin/review';
  const event = new MouseEvent('click', { cancelable: true, button: 0 });
  Object.defineProperty(event, 'target', { value: anchor });
  act(() => { document.dispatchEvent(event); });
  guard.mockImplementationOnce(() => { throw new Error('Session changed'); });
  click('Salir y retirar borrador');
  expect(error).toHaveBeenCalledTimes(1); expect(mockPush).not.toHaveBeenCalled();
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});
