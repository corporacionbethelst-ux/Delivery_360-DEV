import { RiderPresence, type PresenceState } from "@/lib/rider-presence";

function deferred<T>() {
  let resolve!: (value: T) => void, reject!: (reason: unknown) => void;
  const promise = new Promise<T>((a, b) => { resolve = a; reject = b; });
  return { promise, resolve, reject };
}
const point = (latitude = 0, longitude = 0) =>
  ({ coords: { latitude, longitude } }) as GeolocationPosition;
const failure = (code: number) => ({ code }) as GeolocationPositionError;
let initialSuccess: PositionCallback, initialFailure: PositionErrorCallback;
let watchSuccess: PositionCallback, watchFailure: PositionErrorCallback;
let state: PresenceState, history: PresenceState[], now: number, current: boolean;
let presence: RiderPresence;
const send = jest.fn<Promise<void>, [number, number]>();
const offline = jest.fn<Promise<unknown>, []>();
const geo = { getCurrentPosition: jest.fn(), watchPosition: jest.fn(), clearWatch: jest.fn() };
const flush = async () => { for (let i = 0; i < 12; i++) await Promise.resolve(); };
function create(geolocation: typeof geo | undefined = geo, initiallyOnline = false) {
  return new RiderPresence({
    geolocation, now: () => now, isCurrent: () => current,
    sendHeartbeat: send, setOffline: offline,
    publish: next => { state = next; history.push(next); },
  }, initiallyOnline);
}
beforeEach(() => {
  jest.resetAllMocks(); now = 0; current = true;
  state = { phase: "offline", locationError: null }; history = [];
  send.mockResolvedValue(); offline.mockResolvedValue({ is_online: false });
  geo.getCurrentPosition.mockImplementation((success, error) => { initialSuccess = success; initialFailure = error; });
  geo.watchPosition.mockImplementation((success, error) => { watchSuccess = success; watchFailure = error; return 0; });
  presence = create();
});
async function connect() {
  const pending = presence.connect();
  initialSuccess(point()); await pending;
  expect(state.phase).toBe("online");
}
it("waits for the initial heartbeat ACK before starting a watch and preserves zero coordinates", async () => {
  const ack = deferred<void>(); send.mockReturnValue(ack.promise);
  const pending = presence.connect(); initialSuccess(point()); await flush();
  expect(state.phase).toBe("connecting"); expect(geo.watchPosition).not.toHaveBeenCalled();
  expect(send).toHaveBeenCalledWith(0, 0);
  ack.resolve(); await pending;
  expect(state.phase).toBe("online");
  expect(geo.getCurrentPosition).toHaveBeenCalledWith(expect.any(Function), expect.any(Function), { enableHighAccuracy: true, timeout: 20000, maximumAge: 30000 });
});
it("admits one connection attempt even before GPS returns", async () => {
  const pending = presence.toggle(); await presence.toggle(); await presence.connect();
  expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
  initialSuccess(point()); await pending; expect(send).toHaveBeenCalledTimes(1);
});
it("throttles from admission at monotonic zero and admits exactly at fifteen seconds", async () => {
  await connect(); now = 14999; watchSuccess(point(1, 2)); await flush();
  expect(send).toHaveBeenCalledTimes(1);
  now = 15000; watchSuccess(point(3, 4)); await flush();
  expect(send.mock.calls).toEqual([[0, 0], [3, 4]]);
});
it("keeps a slow GPS write exclusive and drops queued coordinates without a catch-up send", async () => {
  await connect(); const ack = deferred<void>(); send.mockReturnValue(ack.promise);
  now = 15000; watchSuccess(point(1, 2)); await flush();
  now = 60000; watchSuccess(point(3, 4)); watchSuccess(point(5, 6)); await flush();
  expect(send).toHaveBeenCalledTimes(2);
  ack.resolve(); await flush(); expect(send).toHaveBeenCalledTimes(2);
  send.mockResolvedValue(); watchSuccess(point(7, 8)); await flush();
  expect(send.mock.calls).toEqual([[0, 0], [1, 2], [7, 8]]);
});
it("reserves the interval on 429 and recovers only on a later fresh GPS callback", async () => {
  await connect(); send.mockRejectedValueOnce({ response: { status: 429 } });
  now = 15000; watchSuccess(point()); await flush();
  expect(state).toEqual({ phase: "online", locationError: "Demasiadas solicitudes. Espera." });
  for (let i = 0; i < 20; i++) watchSuccess(point()); await flush();
  expect(send).toHaveBeenCalledTimes(2); expect(offline).not.toHaveBeenCalled();
  now = 30000; watchSuccess(point(8, 9)); await flush();
  expect(send).toHaveBeenCalledTimes(3); expect(state.locationError).toBeNull();
});
it("does not start a watcher or automatic retry after an initial 429", async () => {
  send.mockRejectedValueOnce({ response: { status: 429 } });
  const pending = presence.connect(); initialSuccess(point()); await pending;
  expect(state.phase).toBe("offline"); expect(geo.watchPosition).not.toHaveBeenCalled();
  expect(send).toHaveBeenCalledTimes(1); expect(offline).not.toHaveBeenCalled();
  await connect(); expect(send).toHaveBeenCalledTimes(2);
});
it.each([401, 403, 500, 503, undefined])("retires GPS and confirms offline after heartbeat failure %s without exposing server data", async status => {
  await connect(); send.mockRejectedValue({ response: { status, data: "PRIVATE_INTERNAL_VALUE" } });
  now = 15000; watchSuccess(point()); await flush();
  expect(geo.clearWatch).toHaveBeenCalledWith(0); expect(offline).toHaveBeenCalledTimes(1);
  expect(state.phase).toBe("offline");
  expect(JSON.stringify(history)).not.toContain("PRIVATE_INTERNAL_VALUE");
  watchSuccess(point()); await flush(); expect(send).toHaveBeenCalledTimes(2);
});
it("serializes offline after the pending heartbeat and never republishes a retired online ACK", async () => {
  await connect(); const ack = deferred<void>(), end = deferred<unknown>();
  send.mockReturnValue(ack.promise); offline.mockReturnValue(end.promise);
  now = 15000; watchSuccess(point()); await flush();
  const pending = presence.toggle(); await presence.toggle();
  expect(state.phase).toBe("disconnecting"); expect(offline).not.toHaveBeenCalled();
  const start = history.length;
  watchSuccess(point()); ack.resolve(); await flush();
  expect(offline).toHaveBeenCalledTimes(1); expect(state.phase).toBe("disconnecting");
  expect(history.slice(start).some(s => s.phase === "online")).toBe(false);
  end.resolve({ is_online: false }); await pending;
  expect(state.phase).toBe("offline"); expect(send).toHaveBeenCalledTimes(2);
});
it("drains a rejected heartbeat without a second compensating offline request", async () => {
  await connect(); const ack = deferred<void>(); send.mockReturnValue(ack.promise);
  now = 15000; watchSuccess(point()); await flush(); const pending = presence.toggle();
  ack.reject({ response: { status: 503 } }); await pending; await flush();
  expect(offline).toHaveBeenCalledTimes(1); expect(state.phase).toBe("offline");
});
it.each([undefined, null, {}, { is_online: true }, { is_online: 0 }, { is_online: "false" }, { data: { is_online: false } }])("does not publish an offline success from malformed ACK %p", async response => {
  await connect(); offline.mockResolvedValueOnce(response); await presence.toggle();
  expect(state.phase).toBe("unconfirmed"); expect(geo.clearWatch).toHaveBeenCalledWith(0);
  expect(offline).toHaveBeenCalledTimes(1);
  await presence.toggle(); expect(offline).toHaveBeenCalledTimes(2);
  expect(state).toEqual({ phase: "offline", locationError: null });
  expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
});
it("preserves uncertainty after a lost offline ACK without automatically replaying it", async () => {
  await connect(); offline.mockRejectedValueOnce(new Error("network")); await presence.toggle(); await flush();
  expect(state.phase).toBe("unconfirmed"); expect(offline).toHaveBeenCalledTimes(1);
  watchSuccess(point()); await flush(); expect(send).toHaveBeenCalledTimes(1);
  await presence.toggle(); expect(state.phase).toBe("offline");
});
it.each([1, 2, 3, 9])("retires an active watch on browser GPS error %s", async code => {
  await connect(); watchFailure(failure(code)); await flush();
  expect(state.phase).toBe("offline"); expect(geo.clearWatch).toHaveBeenCalledWith(0);
  expect(offline).toHaveBeenCalledTimes(1); expect(history.some(s => s.locationError)).toBe(true);
});
it("falls back only once on initial timeout with the previous documented GPS options", async () => {
  const pending = presence.connect(); initialFailure(failure(3)); await flush();
  expect(geo.getCurrentPosition).toHaveBeenCalledTimes(2);
  expect(geo.getCurrentPosition.mock.calls[1][2]).toEqual({ enableHighAccuracy: false, timeout: 15000, maximumAge: 120000 });
  initialSuccess(point(5, 6)); await pending; expect(send).toHaveBeenCalledWith(5, 6);
});
it.each([1, 2, 9])("does not retry initial GPS failure %s", async code => {
  const pending = presence.connect(); initialFailure(failure(code)); await pending;
  expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1); expect(send).not.toHaveBeenCalled();
  expect(offline).toHaveBeenCalledTimes(1); expect(state.phase).toBe("offline");
});
it("ends a failed fallback without a third GPS request", async () => {
  const pending = presence.connect(); initialFailure(failure(3)); await flush(); initialFailure(failure(3)); await pending;
  expect(geo.getCurrentPosition).toHaveBeenCalledTimes(2); expect(send).not.toHaveBeenCalled();
  expect(offline).toHaveBeenCalledTimes(1);
});
it("retires initial callbacks and timeout fallback before network after disposal", async () => {
  const pending = presence.connect(); presence.dispose(); initialFailure(failure(3)); await pending;
  expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1); expect(send).not.toHaveBeenCalled(); expect(offline).not.toHaveBeenCalled();
});
it("does not create a watcher after a retired initial heartbeat ACK", async () => {
  const ack = deferred<void>(); send.mockReturnValue(ack.promise);
  const pending = presence.connect(); initialSuccess(point()); await flush(); presence.dispose();
  const count = history.length; ack.resolve(); await pending;
  expect(history).toHaveLength(count); expect(geo.watchPosition).not.toHaveBeenCalled(); expect(offline).not.toHaveBeenCalled();
});
it("retires active watch callbacks and writes when its account is no longer current", async () => {
  await connect(); current = false; now = 60000;
  watchSuccess(point()); watchFailure(failure(1)); await presence.toggle(); presence.dispose();
  expect(send).toHaveBeenCalledTimes(1); expect(offline).not.toHaveBeenCalled(); expect(geo.clearWatch).toHaveBeenCalledWith(0);
});
it("does not send old-account offline after credentials change while draining HTTP", async () => {
  await connect(); const ack = deferred<void>(); send.mockReturnValue(ack.promise);
  now = 15000; watchSuccess(point()); await flush(); const pending = presence.toggle();
  current = false; presence.dispose(); ack.resolve(); await pending;
  expect(offline).not.toHaveBeenCalled();
});
it("retires a pending offline ACK without publishing to a new session", async () => {
  await connect(); const ack = deferred<unknown>(); offline.mockReturnValue(ack.promise);
  const pending = presence.toggle(); await flush(); const count = history.length;
  presence.dispose(); ack.resolve({ is_online: false }); await pending;
  expect(history).toHaveLength(count);
});
it("clears a synchronously failed watch even when its ID arrives after retirement", async () => {
  geo.watchPosition.mockImplementation((_success, error) => { error(failure(1)); return 0; });
  const pending = presence.connect(); initialSuccess(point()); await pending; await flush();
  expect(geo.clearWatch).toHaveBeenCalledWith(0); expect(offline).toHaveBeenCalledTimes(1); expect(state.phase).toBe("offline");
});
it("preserves retirement even if browser clearWatch throws", async () => {
  await connect(); geo.clearWatch.mockImplementation(() => { throw new Error("browser cleanup"); });
  expect(() => presence.dispose()).not.toThrow(); now = 60000; watchSuccess(point()); await flush();
  expect(send).toHaveBeenCalledTimes(1); expect(offline).not.toHaveBeenCalled();
});
it("handles unavailable geolocation with a confirmed offline state and a safe message", async () => {
  presence = new RiderPresence({ now: () => now, isCurrent: () => current, sendHeartbeat: send, setOffline: offline, publish: next => { state = next; history.push(next); } });
  await presence.connect(); expect(send).not.toHaveBeenCalled(); expect(offline).toHaveBeenCalledTimes(1);
  expect(history.some(s => s.locationError === "Geolocalización no soportada")).toBe(true);
});
it("observes an online profile without location collection or writes until activation", async () => {
  presence = create(geo, true);
  expect(geo.getCurrentPosition).not.toHaveBeenCalled(); expect(send).not.toHaveBeenCalled(); expect(offline).not.toHaveBeenCalled();
  const pending = presence.toggle(); initialSuccess(point()); await pending;
  expect(state.phase).toBe("online"); expect(send).toHaveBeenCalledTimes(1);
});
it("can explicitly disconnect a paused online profile without activating GPS", async () => {
  presence = create(geo, true); await presence.goOffline();
  expect(geo.getCurrentPosition).not.toHaveBeenCalled(); expect(send).not.toHaveBeenCalled();
  expect(offline).toHaveBeenCalledTimes(1); expect(state.phase).toBe("offline");
  await presence.goOffline(); expect(offline).toHaveBeenCalledTimes(1);
});
