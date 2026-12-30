import { act, fireEvent, render, screen } from '@testing-library/react';
import { TextEncoder } from 'util';
import Page from '@/app/(dashboard)/manager/admin/acceptance/page';
import { initialResults, makeReport, type RoundContext } from '@/lib/local-acceptance';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
const owner = '11111111-1111-4111-8111-111111111111';
let mockAuth = { isAuthenticated: true, user: { is_active: true, id: owner, role: 'SUPERADMIN' } };
jest.mock('@/stores/authStore', () => ({ useAuthStore: Object.assign((select?: (s: typeof mockAuth) => unknown) => select ? select(mockAuth) : mockAuth, { getState: () => mockAuth }) }));
jest.mock('next/navigation', () => ({ useRouter: () => ({ replace: jest.fn() }) }));
jest.mock('@/lib/feedback', () => ({ toast: { info: jest.fn() } }));
jest.mock('@/lib/acceptance-file', () => ({ ...jest.requireActual('@/lib/acceptance-file'), readAcceptanceFile: jest.fn() }));
import { readAcceptanceFile } from '@/lib/acceptance-file';
const read = jest.mocked(readAcceptanceFile);
const context: RoundContext = { revision: 'a'.repeat(40), device: 'Linux', browser: 'Chrome', operator_id: owner, operator_role: 'SUPERADMIN', started_at: '2026-12-23T00:00:00.000Z' };
const fixture = () => { const rows = initialResults(); rows[0] = { ...rows[0], status: 'failed', note: 'Incidencia conservada' }; return makeReport(context, rows, context.started_at); };
const click = (name: string) => act(() => { fireEvent.click(screen.getByRole('button', { name })); });
function identify() {
  fireEvent.change(screen.getByLabelText('Revisión Git (40 caracteres)'), { target: { value: context.revision } });
  fireEvent.change(screen.getByLabelText('Dispositivo'), { target: { value: context.device } });
  fireEvent.change(screen.getByLabelText('Navegador'), { target: { value: context.browser } });
}
async function select() { await act(async () => { fireEvent.change(screen.getByLabelText('Informe de aceptación a revisar'), { target: { files: [new File(['{}'], 'private.json')] } }); }); }
beforeEach(() => {
  jest.clearAllMocks(); clearStoredTokens(); storeTokens({ access_token: 'resume213', refresh_token: 'r213' });
  mockAuth = { isAuthenticated: true, user: { is_active: true, id: owner, role: 'SUPERADMIN' } };
  read.mockImplementation(async (_, __, guard) => { guard(); return fixture(); });
  URL.createObjectURL = jest.fn(() => 'blob:resume'); URL.revokeObjectURL = jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});
afterEach(() => { clearStoredTokens(); jest.restoreAllMocks(); });
it('previews without applying and resumes only after explicit review', async () => {
  render(<Page />); identify(); await select(); expect(screen.getByRole('dialog', { name: 'Revisar ronda guardada' })).toHaveTextContent('Fallos: 1');
  expect(screen.getAllByRole('combobox', { hidden: true })[0]).toBeDisabled(); click('Retomar ronda revisada');
  expect(screen.getAllByRole('combobox')[0]).toHaveValue('failed'); expect(screen.getByLabelText('Observación: Crear una orden USD')).toHaveValue('Incidencia conservada');
  expect(screen.getByLabelText('Avance verificado')).toHaveTextContent('66%'); click('Descargar informe JSON'); expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
});
it('cancel preserves the untouched form and permits reading the same file again', async () => {
  render(<Page />); identify(); await select(); click('Conservar formulario'); expect(screen.getByLabelText('Dispositivo')).toHaveValue('Linux');
  expect(screen.getAllByRole('combobox')[0]).toBeDisabled(); await select(); expect(read).toHaveBeenCalledTimes(2);
});
it('requires independent metadata before reading a file', async () => {
  render(<Page />); await select(); expect(read).not.toHaveBeenCalled(); expect(screen.getByRole('dialog', { name: 'Revisa la ronda' })).toBeInTheDocument();
});
it('does not display private parser failures', async () => {
  read.mockRejectedValueOnce(Error('private-token-213')); render(<Page />); identify(); await select();
  expect(screen.getByRole('dialog')).not.toHaveTextContent('private-token-213'); expect(screen.getAllByRole('combobox', { hidden: true })[0]).toBeDisabled();
});
it.each(['actor', 'role', 'credentials', 'unmount'])('discards a delayed read after %s', async change => {
  let resolve!: (v: ReturnType<typeof fixture>) => void; read.mockImplementationOnce(() => new Promise(r => { resolve = r; }));
  const view = render(<Page />); identify(); await select();
  if (change === 'actor') { mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: '22222222-2222-4222-8222-222222222222' } }; view.rerender(<Page />); }
  if (change === 'role') { mockAuth = { ...mockAuth, user: { ...mockAuth.user, role: 'GERENTE' } }; view.rerender(<Page />); }
  if (change === 'credentials') act(() => storeTokens({ access_token: 'changed213', refresh_token: 'r213b' }));
  if (change === 'unmount') view.unmount();
  await act(async () => resolve(fixture())); expect(screen.queryByRole('dialog', { name: 'Revisar ronda guardada' })).not.toBeInTheDocument();
});
it('refuses a reviewed report when the click first observes changed credentials', async () => {
  render(<Page />); identify(); await select(); localStorage.setItem('access_token', 'unobserved213'); click('Retomar ronda revisada');
  expect(screen.queryByRole('button', { name: 'Descargar informe JSON' })).not.toBeInTheDocument();
});
it('filters incidents without omitting hidden cases from the downloaded report', async () => {
  let blob: Blob | undefined; URL.createObjectURL = jest.fn(value => { blob = value as Blob; return 'blob:filtered'; });
  render(<Page />); identify(); await select(); click('Retomar ronda revisada'); click('Fallos y bloqueos');
  expect(screen.getAllByRole('combobox')).toHaveLength(1);
  expect(screen.getByRole('article', { name: 'Resumen: Aceptación del ciclo operativo' })).toHaveTextContent('Fallos: 1');
  click('Descargar informe JSON');
  const text = await new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result)); reader.onerror = reject; reader.readAsText(blob!); });
  const data = JSON.parse(text); expect(data.results).toHaveLength(15); expect(data.counts.not_run).toBe(14); expect(data.counts.failed).toBe(1); expect(data.changes_readiness).toBe(false);
  click('Todos los casos'); expect(screen.getAllByRole('combobox')).toHaveLength(15);
});
it('resets filters and highlights incomplete observations without accepting a criterion', () => {
  render(<Page />); identify(); click('Iniciar ronda'); fireEvent.change(screen.getAllByRole('combobox')[0], { target: { value: 'failed' } });
  expect(screen.getByRole('article', { name: 'Resumen: Aceptación del ciclo operativo' })).toHaveTextContent('Observaciones por completar: 1');
  click('Fallos y bloqueos'); click('Preparar otra ronda'); click('Retirar borrador y continuar');
  expect(screen.getByRole('button', { name: 'Todos los casos' })).toHaveAttribute('aria-pressed', 'true'); expect(screen.getAllByRole('combobox')).toHaveLength(15);
});
