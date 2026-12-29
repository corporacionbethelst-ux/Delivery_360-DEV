import { act, fireEvent, render, screen, cleanup } from '@testing-library/react';
import Page from '@/app/(dashboard)/rider/page';
import { riderService } from '@/services/rider.service';
import { storeTokens, clearStoredTokens } from '@/lib/auth-session';
import mockFixture from '../../test-fixtures/rider-exact.json';

const mockRouter = { push: jest.fn() };
const mockUser = { id: mockFixture.report.user_id, role: 'REPARTIDOR' };
jest.mock('next/navigation', () => ({ useRouter: () => mockRouter }));
jest.mock('@/stores/authStore', () => ({ useAuthStore: () => ({ user: mockUser, isAuthenticated: true }) }));
jest.mock('@/services/rider.service', () => ({ riderService: { getProfile: jest.fn(), sendHeartbeat: jest.fn(), toggleOnline: jest.fn() } }));
jest.mock('@/services/rider-earnings-exact.service', () => ({ riderExactService: { report: async () => mockFixture.report, balance: async () => mockFixture.balance } }));
jest.mock('@/services/rider-order-overview.service', () => ({ readRiderOrderOverview: async () => ({ schema: 1, scope: 'own_operational_orders', owner_rider_id: mockFixture.report.rider_id, active_count: 0, delivered_today_count: 0, next_order: null, timezone: 'America/Caracas', period_start: mockFixture.report.generated_at, period_end: mockFixture.report.generated_at, generated_at: mockFixture.report.generated_at }) }));
jest.mock('@/services/order.service', () => ({ orderService: { getAll: async () => [] } }));
let watch: PositionCallback;
const point = { coords: { latitude: 0, longitude: 0 } } as GeolocationPosition;
const geo = { getCurrentPosition: jest.fn(), watchPosition: jest.fn(), clearWatch: jest.fn() };
const original = Object.getOwnPropertyDescriptor(navigator, 'geolocation');
function deferred() {
  let resolve!: () => void;
  const promise = new Promise<void>(r => { resolve = r; });
  return { promise, resolve };
}
beforeEach(() => {
  jest.useFakeTimers();
  jest.setSystemTime(new Date('2026-12-16T00:00:00Z'));
  jest.clearAllMocks();
  storeTokens({ access_token: 'synthetic181', refresh_token: 'synthetic-refresh181' });
  jest.mocked(riderService.getProfile).mockResolvedValue({ id: mockFixture.report.rider_id, user_id: mockFixture.report.user_id, is_online: false } as any);
  jest.mocked(riderService.sendHeartbeat).mockResolvedValue();
  jest.mocked(riderService.toggleOnline).mockResolvedValue({ is_online: false });
  geo.getCurrentPosition.mockImplementation(success => success(point));
  geo.watchPosition.mockImplementation(success => { watch = success; return 0; });
  Object.defineProperty(navigator, 'geolocation', { value: geo, configurable: true });
});
afterEach(() => {
  cleanup();
  clearStoredTokens();
  jest.useRealTimers();
  jest.restoreAllMocks();
  if (original) Object.defineProperty(navigator, 'geolocation', original);
  else delete (navigator as any).geolocation;
});
async function connect() {
  const view = render(<Page />);
  const button = await screen.findByRole('button', { name: 'Conectarse' });
  await act(async () => { fireEvent.click(button); });
  await screen.findByRole('button', { name: 'Desconectarse' });
  return view;
}
it('does not admit another heartbeat while the previous GPS write is pending', async () => {
  await connect();
  const pending = deferred();
  jest.mocked(riderService.sendHeartbeat).mockReturnValue(pending.promise);
  await act(async () => { jest.advanceTimersByTime(15000); watch(point); watch(point); });
  expect(riderService.sendHeartbeat).toHaveBeenCalledTimes(2);
  await act(async () => pending.resolve());
});
it('waits for the admitted GPS write before sending the offline mutation', async () => {
  await connect();
  const pending = deferred();
  jest.mocked(riderService.sendHeartbeat).mockReturnValue(pending.promise);
  await act(async () => { jest.advanceTimersByTime(15000); watch(point); });
  fireEvent.click(screen.getByRole('button', { name: 'Desconectarse' }));
  expect(riderService.toggleOnline).not.toHaveBeenCalled();
  await act(async () => pending.resolve());
  expect(riderService.toggleOnline).toHaveBeenCalledTimes(1);
});
it('retires a pending initial GPS callback before it can send after unmount', async () => {
  let initial!: PositionCallback;
  geo.getCurrentPosition.mockImplementation(success => { initial = success; });
  const view = render(<Page />);
  fireEvent.click(await screen.findByRole('button', { name: 'Conectarse' }));
  view.unmount();
  await act(async () => initial(point));
  expect(riderService.sendHeartbeat).not.toHaveBeenCalled();
  expect(geo.watchPosition).not.toHaveBeenCalled();
});
it('keeps the admission interval after a 429 without replaying every GPS callback', async () => {
  await connect();
  jest.mocked(riderService.sendHeartbeat).mockRejectedValue({ response: { status: 429 } });
  await act(async () => { jest.advanceTimersByTime(15000); watch(point); });
  await act(async () => watch(point));
  expect(riderService.sendHeartbeat).toHaveBeenCalledTimes(2);
  expect(riderService.toggleOnline).not.toHaveBeenCalled();
});
it('uses elapsed time rather than the wall clock to admit another GPS write', async () => {
  await connect();
  jest.setSystemTime(new Date('2026-12-16T03:00:00Z'));
  await act(async () => watch(point));
  expect(riderService.sendHeartbeat).toHaveBeenCalledTimes(1);
});
it('does not report disconnected when the server returns a contradictory online state', async () => {
  await connect();
  jest.mocked(riderService.toggleOnline).mockResolvedValue({ is_online: true });
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Desconectarse' })); });
  expect(screen.queryByRole('button', { name: 'Conectarse' })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Reintentar desconexión' })).toBeEnabled();
});
it.each([
  { id: mockFixture.report.rider_id, user_id: '00000000-0000-4000-8000-000000000199' },
  { id: '00000000-0000-4000-8000-000000000199', user_id: mockFixture.report.user_id },
])('does not resume GPS from a contradictory profile identity: %p', async identity => {
  jest.spyOn(console, 'error').mockImplementation(() => undefined);
  jest.mocked(riderService.getProfile).mockResolvedValue({ ...identity, is_online: true } as any);
  render(<Page />);
  await screen.findByText('No se pudieron cargar tus datos. Revisa tu conexión.');
  expect(geo.getCurrentPosition).not.toHaveBeenCalled();
  expect(riderService.sendHeartbeat).not.toHaveBeenCalled();
});
it('keeps verified financial reads while disabling GPS for a historical profile without an owner', async () => {
  jest.mocked(riderService.getProfile).mockResolvedValue({ id: mockFixture.report.rider_id, is_online: true } as any);
  render(<Page />);
  await screen.findByText('Perfil de ubicación por confirmar');
  expect(screen.getByText('USD 25,30')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Conectarse' })).toBeDisabled();
  expect(geo.getCurrentPosition).not.toHaveBeenCalled();
  expect(riderService.sendHeartbeat).not.toHaveBeenCalled();
});
it('shows online availability with GPS paused and allows explicit offline without collecting location', async () => {
  jest.mocked(riderService.getProfile).mockResolvedValue({ id: mockFixture.report.rider_id, user_id: mockFixture.report.user_id, is_online: true } as any);
  render(<Page />);
  await screen.findByText('En línea; ubicación pausada');
  expect(screen.getByRole('button', { name: 'Activar ubicación' })).toBeEnabled();
  expect(geo.getCurrentPosition).not.toHaveBeenCalled(); expect(riderService.toggleOnline).not.toHaveBeenCalled();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Desconectarse' })); });
  expect(screen.getByRole('button', { name: 'Conectarse' })).toBeEnabled();
  expect(geo.getCurrentPosition).not.toHaveBeenCalled(); expect(riderService.sendHeartbeat).not.toHaveBeenCalled();
  expect(riderService.toggleOnline).toHaveBeenCalledWith(mockFixture.report.rider_id, false);
});
it('forbidden profile refresh disposes the owned GPS watch without declaring an offline server acknowledgement', async () => {
  await connect();
  jest.mocked(riderService.getProfile).mockRejectedValueOnce({ status: 403 });
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar' }));
  await screen.findByRole('dialog', { name: 'Panel por confirmar' });
  expect(geo.clearWatch).toHaveBeenCalledWith(0);
  expect(riderService.toggleOnline).not.toHaveBeenCalled();
  expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
});
it('transient profile refresh does not restart or discard the current GPS intent', async () => {
  await connect();
  jest.mocked(riderService.getProfile).mockRejectedValueOnce({ status: 503 });
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar' }));
  await screen.findByRole('dialog', { name: 'Panel por confirmar' });
  expect(geo.clearWatch).not.toHaveBeenCalled();
  expect(riderService.toggleOnline).not.toHaveBeenCalled();
  expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
  expect(geo.watchPosition).toHaveBeenCalledTimes(1);
});
