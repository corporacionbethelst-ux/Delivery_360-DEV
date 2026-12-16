import { StrictMode, type PropsWithChildren } from "react";
import { act, renderHook } from "@testing-library/react";
import { useRiderPresence } from "@/hooks/useRiderPresence";
import { riderService } from "@/services/rider.service";
import { showAlert, toast } from "@/lib/feedback";
import { captureAuthSession, clearStoredTokens, commitRefreshedTokens, storeTokens } from "@/lib/auth-session";

jest.mock("@/services/rider.service", () => ({ riderService: { sendHeartbeat: jest.fn(), toggleOnline: jest.fn() } }));
jest.mock("@/lib/feedback", () => ({ showAlert: jest.fn(), toast: { success: jest.fn() } }));
const rider = "00000000-0000-4000-8000-000000000181";
const other = "00000000-0000-4000-8000-000000000182";
const point = { coords: { latitude: 0, longitude: 0 } } as GeolocationPosition;
const geo = { getCurrentPosition: jest.fn(), watchPosition: jest.fn(), clearWatch: jest.fn() };
const original = Object.getOwnPropertyDescriptor(navigator, "geolocation");
let watch: PositionCallback, now: number;
const flush = async () => { for (let i = 0; i < 12; i++) await Promise.resolve(); };
beforeEach(() => {
  jest.resetAllMocks(); now = 0;
  jest.spyOn(performance, "now").mockImplementation(() => now);
  storeTokens({ access_token: "owner181", refresh_token: "refresh181" });
  jest.mocked(riderService.sendHeartbeat).mockResolvedValue();
  jest.mocked(riderService.toggleOnline).mockResolvedValue({ is_online: false });
  geo.getCurrentPosition.mockImplementation(success => success(point));
  geo.watchPosition.mockImplementation(success => { watch = success; return 0; });
  Object.defineProperty(navigator, "geolocation", { value: geo, configurable: true });
});
afterEach(() => {
  clearStoredTokens(); jest.restoreAllMocks();
  if (original) Object.defineProperty(navigator, "geolocation", original);
  else delete (navigator as unknown as Record<string, unknown>).geolocation;
});
it("waits for a profile and credentials before collecting location", async () => {
  const { result, rerender } = renderHook(({ id }) => useRiderPresence(id, false), { initialProps: { id: null as string | null } });
  await act(async () => { await result.current.toggleOnlineMode(); });
  expect(geo.getCurrentPosition).not.toHaveBeenCalled();
  rerender({ id: rider });
  await act(async () => { await result.current.toggleOnlineMode(); });
  expect(riderService.sendHeartbeat).toHaveBeenCalledWith(rider, 0, 0);
});
it("observes a previously online profile and activates GPS only after an explicit action", async () => {
  const { result } = renderHook(() => useRiderPresence(rider, true));
  await act(flush);
  expect(result.current.phase).toBe("paused"); expect(geo.getCurrentPosition).not.toHaveBeenCalled();
  expect(riderService.sendHeartbeat).not.toHaveBeenCalled(); expect(riderService.toggleOnline).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
  await act(async () => { await result.current.toggleOnlineMode(); });
  expect(result.current.phase).toBe("online"); expect(geo.watchPosition).toHaveBeenCalledTimes(1);
  expect(riderService.sendHeartbeat).toHaveBeenCalledTimes(1);
  expect(toast.success).toHaveBeenCalledWith("Tu ubicación fue confirmada. Estás en línea.");
});
it("does not resurrect a disconnected intent from a refreshed online profile", async () => {
  const { result, rerender } = renderHook(({ online }) => useRiderPresence(rider, online), { initialProps: { online: false } });
  await act(async () => { await result.current.toggleOnlineMode(); });
  await act(async () => { await result.current.toggleOnlineMode(); });
  rerender({ online: true }); await act(flush);
  expect(result.current.phase).toBe("offline"); expect(geo.watchPosition).toHaveBeenCalledTimes(1);
  expect(riderService.sendHeartbeat).toHaveBeenCalledTimes(1);
});
it("reports an uncertain disconnect through the shared modal and confirms only after explicit retry", async () => {
  const { result } = renderHook(() => useRiderPresence(rider, false));
  await act(async () => { await result.current.toggleOnlineMode(); });
  jest.mocked(toast.success).mockClear();
  jest.mocked(riderService.toggleOnline).mockRejectedValueOnce(new Error("PRIVATE_INTERNAL_VALUE"));
  await act(async () => { await result.current.toggleOnlineMode(); });
  expect(result.current.phase).toBe("unconfirmed"); expect(toast.success).not.toHaveBeenCalled();
  expect(showAlert).toHaveBeenCalledWith("No se pudo confirmar la desconexión. Vuelve a intentarlo.", { title: "Desconexión sin confirmar" });
  await act(async () => { await result.current.toggleOnlineMode(); });
  expect(result.current.phase).toBe("offline");
  expect(toast.success).toHaveBeenCalledTimes(1); expect(toast.success).toHaveBeenCalledWith("Desconexión confirmada.");
});
it("stops watch ID zero immediately on credential change and sends no old-account write or notice", async () => {
  const { result } = renderHook(() => useRiderPresence(rider, false));
  await act(async () => { await result.current.toggleOnlineMode(); });
  const retired = watch; jest.mocked(toast.success).mockClear();
  act(() => storeTokens({ access_token: "other181", refresh_token: "other-refresh181" }));
  expect(geo.clearWatch).toHaveBeenCalledWith(0);
  now = 60000; await act(async () => { retired(point); await result.current.toggleOnlineMode(); });
  expect(riderService.sendHeartbeat).toHaveBeenCalledTimes(1);
  expect(riderService.toggleOnline).not.toHaveBeenCalled(); expect(toast.success).not.toHaveBeenCalled();
});
it("keeps the watch on a verified refresh within the same credential generation", async () => {
  const { result } = renderHook(() => useRiderPresence(rider, false));
  await act(async () => { await result.current.toggleOnlineMode(); });
  const session = captureAuthSession();
  act(() => commitRefreshedTokens(session, { access_token: "rotated181", refresh_token: "rotated-refresh181" }));
  expect(geo.clearWatch).not.toHaveBeenCalled(); now = 15000;
  await act(async () => watch(point));
  expect(riderService.sendHeartbeat).toHaveBeenCalledTimes(2);
});
it("retires old rider callbacks when a verified profile identity changes", async () => {
  const { result, rerender } = renderHook(({ id }) => useRiderPresence(id, false), { initialProps: { id: rider } });
  await act(async () => { await result.current.toggleOnlineMode(); });
  const retired = watch; rerender({ id: other });
  now = 60000; await act(async () => retired(point));
  expect(riderService.sendHeartbeat).toHaveBeenCalledTimes(1);
  await act(async () => { await result.current.toggleOnlineMode(); });
  expect(riderService.sendHeartbeat).toHaveBeenLastCalledWith(other, 0, 0);
  expect(geo.clearWatch).toHaveBeenCalledWith(0);
});
it("retires pending GPS and cannot publish a notification after unmount", async () => {
  let initial!: PositionCallback;
  geo.getCurrentPosition.mockImplementation(success => { initial = success; });
  const { result, unmount } = renderHook(() => useRiderPresence(rider, false));
  let pending: Promise<void> | undefined;
  act(() => { pending = result.current.toggleOnlineMode(); });
  unmount(); await act(async () => { initial(point); await pending; });
  expect(riderService.sendHeartbeat).not.toHaveBeenCalled(); expect(toast.success).not.toHaveBeenCalled();
});
it("keeps StrictMode mounts read-only and admits only an explicit activation", async () => {
  const wrapper = ({ children }: PropsWithChildren) => <StrictMode>{children}</StrictMode>;
  const { result, unmount } = renderHook(() => useRiderPresence(rider, true), { wrapper });
  await act(flush);
  expect(result.current.phase).toBe("paused"); expect(geo.getCurrentPosition).not.toHaveBeenCalled();
  await act(async () => { await result.current.toggleOnlineMode(); });
  expect(result.current.phase).toBe("online"); expect(riderService.sendHeartbeat).toHaveBeenCalledTimes(1);
  expect(geo.watchPosition).toHaveBeenCalledTimes(1); unmount(); expect(geo.clearWatch).toHaveBeenCalledWith(0);
});
it("does not start collection from a profile without current credentials", async () => {
  clearStoredTokens(); renderHook(() => useRiderPresence(rider, true)); await act(flush);
  expect(geo.getCurrentPosition).not.toHaveBeenCalled(); expect(riderService.sendHeartbeat).not.toHaveBeenCalled();
});
it("can disconnect a paused profile without a location permission request", async () => {
  const { result } = renderHook(() => useRiderPresence(rider, true));
  await act(async () => { await result.current.disconnectOnlineMode(); });
  expect(result.current.phase).toBe("offline"); expect(geo.getCurrentPosition).not.toHaveBeenCalled();
  expect(riderService.sendHeartbeat).not.toHaveBeenCalled();
  expect(riderService.toggleOnline).toHaveBeenCalledWith(rider, false);
});
