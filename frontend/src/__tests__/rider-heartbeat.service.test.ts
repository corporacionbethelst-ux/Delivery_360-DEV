import { api } from '@/lib/api';
import { HeartbeatPayload, riderService } from '@/services/rider.service';

jest.mock('@/lib/api', () => ({ api: { patch: jest.fn() } }));
const patch = jest.mocked(api.patch);
const rider = '00000000-0000-4000-8000-000000000163';

beforeEach(() => {
  jest.clearAllMocks();
  patch.mockResolvedValue({ status: 'ok' });
});
afterEach(() => jest.restoreAllMocks());

it.each([
  { accuracy: -1 }, { accuracy: Infinity }, { speed: -1 }, { speed: NaN },
  { battery_level: -1 }, { battery_level: 101 }, { battery_level: 2.5 },
  { heading: 361 }, { heading: Infinity },
])('rejects invalid optional telemetry before HTTP: %p', async telemetry => {
  await expect(riderService.sendHeartbeat(rider, 0, 0, telemetry)).rejects.toMatchObject({
    status: 400, message: 'Telemetría GPS inválida',
  });
  expect(patch).not.toHaveBeenCalled();
});

it('keeps validated coordinates when an untyped telemetry object contains coordinate keys', async () => {
  const telemetry = { lat: 91, lng: 181, accuracy: 0 } as unknown as Omit<HeartbeatPayload, 'lat' | 'lng'>;
  await riderService.sendHeartbeat(rider, 0, 0, telemetry);
  expect(patch).toHaveBeenCalledTimes(1);
  expect(patch).toHaveBeenCalledWith(`/riders/${rider}/heartbeat`, { lat: 0, lng: 0, accuracy: 0 });
});

it('preserves absent telemetry and sends the zero coordinates once', async () => {
  await riderService.sendHeartbeat(rider, 0, 0);
  expect(patch).toHaveBeenCalledTimes(1);
  expect(patch).toHaveBeenCalledWith(`/riders/${rider}/heartbeat`, { lat: 0, lng: 0 });
});

it.each([
  { accuracy: 0, speed: 0, battery_level: 0, heading: 0 },
  { accuracy: 7.25, speed: 3.5, battery_level: 100, heading: 360 },
])('preserves valid measurements and units: %p', async telemetry => {
  await riderService.sendHeartbeat(rider, -90, 180, telemetry);
  expect(patch).toHaveBeenCalledTimes(1);
  expect(patch).toHaveBeenCalledWith(`/riders/${rider}/heartbeat`, { ...telemetry, lat: -90, lng: 180 });
});

it.each([NaN, Infinity, -91, 91, null, '0'])('rejects a malformed latitude without HTTP: %p', async lat => {
  await expect(riderService.sendHeartbeat(rider, lat as number, 0)).rejects.toMatchObject({ status: 400 });
  expect(patch).not.toHaveBeenCalled();
});

it('propagates an uncertain HTTP failure without automatically sending another heartbeat', async () => {
  const error = { response: { status: 503 } };
  patch.mockRejectedValue(error);
  jest.spyOn(console, 'warn').mockImplementation(() => undefined);
  await expect(riderService.sendHeartbeat(rider, 0, 0)).rejects.toBe(error);
  expect(patch).toHaveBeenCalledTimes(1);
});

it('preserves the quiet authentication failure and does not replay the request', async () => {
  const error = { response: { status: 401 } };
  patch.mockRejectedValue(error);
  const warning = jest.spyOn(console, 'warn').mockImplementation(() => undefined);
  await expect(riderService.sendHeartbeat(rider, 0, 0)).rejects.toBe(error);
  expect(warning).not.toHaveBeenCalled();
  expect(patch).toHaveBeenCalledTimes(1);
});
