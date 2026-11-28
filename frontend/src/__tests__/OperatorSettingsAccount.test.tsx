import '@testing-library/jest-dom';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import Page from '@/app/(dashboard)/operator/settings/page';
import { api } from '@/lib/api';
import { storeTokens, clearStoredTokens } from '@/lib/auth-session';
import { toast } from '@/lib/feedback';
let mockUser: { id: string; role: string } | null;
let mockRevision = 1;
jest.mock('@/stores/authStore', () => ({
  useAuthStore: () => ({ user: mockUser, sessionRevision: mockRevision }),
}));
jest.mock('@/lib/api', () => ({ api: { get: jest.fn(), put: jest.fn() } }));
jest.mock('@/lib/feedback', () => ({ toast: { success: jest.fn() } }));
const get = jest.mocked(api.get),
  put = jest.mocked(api.put);
const legacyKey = 'operator_preferences_operator-owner';
const legacy = JSON.stringify({
  soundAlerts: false,
  desktopNotifications: true,
  autoAcceptShifts: true,
  mapLiveTracking: false,
  unexpected: 'PRIVATE_LEGACY',
});
const original = [
  { event_code: 'payout_aprobado', channel: 'EMAIL', enabled: false },
  { event_code: 'payout_aprobado', channel: 'IN_APP', enabled: false },
];
let rows = original.map((row) => ({ ...row }));
const email = () => screen.getByRole('checkbox', { name: 'Retiro aprobado contablemente: Correo' });
const save = () => screen.getByRole('button', { name: 'Guardar cambios' });
function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { resolve, promise };
}
beforeEach(() => {
  jest.resetAllMocks();
  mockUser = { id: 'operator-owner', role: 'OPERADOR' };
  mockRevision = 1;
  storeTokens({ access_token: 'operator-a', refresh_token: 'operator-refresh-a' });
  localStorage.setItem(legacyKey, legacy);
  rows = original.map((row) => ({ ...row }));
  get.mockImplementation(async (url) =>
    url === '/notifications/preferences'
      ? { preferences: rows }
      : { templates: [{ code: 'payout_aprobado', channel: 'EMAIL', is_active: true }] },
  );
  put.mockImplementation(async (_url, body) => {
    const changes = (body as { preferences: typeof rows }).preferences;
    rows = [
      ...rows.filter(
        (row) =>
          !changes.some(
            (change) => change.event_code === row.event_code && change.channel === row.channel,
          ),
      ),
      ...changes,
    ];
    return { status: 'ok', updated: changes.length };
  });
});
afterEach(() => {
  clearStoredTokens();
  delete process.env.NEXT_PUBLIC_FEATURE_NOTIFICATIONS;
  jest.restoreAllMocks();
});
async function mount() {
  const view = render(<Page />);
  await screen.findByRole('checkbox', { name: 'Retiro aprobado contablemente: Correo' });
  return view;
}
it.each(['OPERADOR', 'GERENTE', 'SUPERADMIN'])(
  'edits account preferences for verified %s while leaving obsolete local options untouched',
  async (role) => {
    mockUser = { id: 'operator-owner', role };
    localStorage.setItem('user', JSON.stringify({ role: 'REPARTIDOR' }));
    await mount();
    expect(email()).not.toBeChecked();
    expect(
      screen.getByRole('checkbox', { name: 'Retiro aprobado contablemente: SMS' }),
    ).toBeEnabled();
    expect(
      screen.getByRole('heading', { name: 'Configuración de operador', level: 1 }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { name: 'Preferencias de notificación', level: 2 }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
    expect(localStorage.getItem(legacyKey)).toBe(legacy);
    expect(put).not.toHaveBeenCalled();
  },
);
it.each(['REPARTIDOR', 'CLIENTE', 'AUDITOR', 'UNKNOWN', null])(
  'does not mount private settings for %s',
  (role) => {
    mockUser = role ? { id: 'operator-owner', role } : null;
    render(<Page />);
    expect(get).not.toHaveBeenCalled();
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  },
);
it('disabled notifications keep the operational tools available without fetching preferences', () => {
  process.env.NEXT_PUBLIC_FEATURE_NOTIFICATIONS = 'false';
  render(<Page />);
  expect(get).not.toHaveBeenCalled();
  expect(screen.getByText(/notificaciones están deshabilitadas/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Abrir mapa' })).toHaveAttribute(
    'href',
    '/operator/live-map',
  );
  expect(screen.getByRole('link', { name: 'Abrir turnos' })).toHaveAttribute(
    'href',
    '/operator/shifts',
  );
});
it('saves only the changed external cell to the API and preserves historical internal and local values', async () => {
  await mount();
  fireEvent.click(email());
  fireEvent.click(save());
  await waitFor(() =>
    expect(toast.success).toHaveBeenCalledWith('Preferencias guardadas y verificadas'),
  );
  expect(put).toHaveBeenCalledWith('/notifications/preferences', {
    preferences: [{ event_code: 'payout_aprobado', channel: 'EMAIL', enabled: true }],
  });
  expect(rows.find((row) => row.channel === 'IN_APP')?.enabled).toBe(false);
  expect(localStorage.getItem(legacyKey)).toBe(legacy);
  expect(save()).toBeDisabled();
});
it('does not render unsupported sound, browser popup, map interval or automatic shift acceptance switches', async () => {
  await mount();
  for (const name of [
    'Sonido de Alertas',
    'Notificaciones de Escritorio',
    'Seguimiento en Vivo',
    'Auto-aceptar Turnos Sugeridos',
  ])
    expect(screen.queryByRole('checkbox', { name })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Guardar Preferencias' })).not.toBeInTheDocument();
  expect(screen.queryByText('PRIVATE_LEGACY')).not.toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Abrir bandeja' })).toHaveAttribute(
    'href',
    '/notifications',
  );
});
it('does not read or rewrite a legacy key even when that key throws on access', async () => {
  const originalGet = Storage.prototype.getItem;
  const spy = jest.spyOn(Storage.prototype, 'getItem').mockImplementation(function (
    this: Storage,
    key: string,
  ) {
    if (key.startsWith('operator_preferences_')) throw Error('legacy blocked');
    return originalGet.call(this, key);
  });
  await mount();
  fireEvent.click(email());
  fireEvent.click(save());
  await waitFor(() => expect(toast.success).toHaveBeenCalled());
  expect(spy.mock.calls.some(([key]) => key.startsWith('operator_preferences_'))).toBe(false);
});
it('uses the shared central error and no fake catalog on a failed request', async () => {
  get.mockRejectedValueOnce(Error('PRIVATE_SERVER_ERROR'));
  render(<Page />);
  const modal = await screen.findByRole('dialog', {
    name: 'No se pudieron consultar las preferencias',
  });
  expect(modal).toBeInTheDocument();
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  expect(screen.queryByText('PRIVATE_SERVER_ERROR')).not.toBeInTheDocument();
  expect(put).not.toHaveBeenCalled();
});
it('a lost acknowledgement recovers by GET without a second PUT', async () => {
  put.mockImplementationOnce(async () => {
    rows = [...rows.map((row) => (row.channel === 'EMAIL' ? { ...row, enabled: true } : row))];
    throw Error('lost');
  });
  await mount();
  fireEvent.click(email());
  fireEvent.click(save());
  const modal = await screen.findByRole('dialog', { name: 'No se pudo confirmar el guardado' });
  expect(toast.success).not.toHaveBeenCalled();
  fireEvent.click(within(modal).getByRole('button', { name: 'Consultar de nuevo' }));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Estado actual verificado'));
  expect(put).toHaveBeenCalledTimes(1);
  expect(email()).toBeChecked();
});
it('preserves an unsaved draft across a metadata-only auth refresh', async () => {
  const view = await mount();
  fireEvent.click(email());
  mockUser = { id: 'operator-owner', role: 'OPERADOR' };
  view.rerender(<Page />);
  expect(email()).toBeChecked();
  expect(get).toHaveBeenCalledTimes(2);
  expect(save()).toBeEnabled();
});
it('replaces private form state on a verified identity revision even with unchanged raw tokens', async () => {
  const view = await mount();
  fireEvent.click(email());
  mockUser = { id: 'next-owner', role: 'OPERADOR' };
  mockRevision++;
  rows = [];
  view.rerender(<Page />);
  await waitFor(() => expect(get).toHaveBeenCalledTimes(4));
  await waitFor(() => expect(save()).toBeDisabled());
  expect(toast.success).not.toHaveBeenCalled();
  expect(put).not.toHaveBeenCalled();
});
it('blocks an old settings draft if raw credentials change before React observes storage', async () => {
  await mount();
  fireEvent.click(email());
  localStorage.setItem('access_token', 'raw-next');
  localStorage.setItem('refresh_token', 'raw-refresh');
  fireEvent.click(save());
  expect(put).not.toHaveBeenCalled();
});
it('ignores a late save after the operator settings page unmounts', async () => {
  const gate = deferred<unknown>();
  put.mockReturnValueOnce(gate.promise);
  const view = await mount();
  fireEvent.click(email());
  fireEvent.click(save());
  view.unmount();
  await act(async () => gate.resolve({ status: 'ok', updated: 1 }));
  expect(toast.success).not.toHaveBeenCalled();
  expect(get).toHaveBeenCalledTimes(2);
});
