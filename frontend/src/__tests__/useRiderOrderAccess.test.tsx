import { act, renderHook } from "@testing-library/react";
import { useRiderOrderAccess } from "@/hooks/useRiderOrderAccess";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { reserveRiderTransition } from "@/lib/rider-transition-reminder";
let mockUser = { id: "owner", role: "REPARTIDOR" }, mockAuthenticated = true, mockActive = true;
const mockRouter = { push: jest.fn() };
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter }));
jest.mock("@/stores/authStore", () => ({ useAuthStore: Object.assign(() => ({ user: mockUser }), { getState: () => ({ isAuthenticated: mockAuthenticated, user: { ...mockUser, is_active: mockActive } }) }) }));
beforeEach(() => {
  jest.clearAllMocks(); sessionStorage.clear(); clearStoredTokens();
  storeTokens({ access_token: "phase1", refresh_token: "phase1-refresh" });
  mockUser = { id: "owner", role: "REPARTIDOR" }; mockAuthenticated = true; mockActive = true;
});
afterEach(() => { jest.restoreAllMocks(); clearStoredTokens(); });
it("opens only canonical read paths and never removes the pending warning", () => {
  const raw = reserveRiderTransition("owner", "o/?", "d", "COMPLETADA");
  const { result } = renderHook(() => useRiderOrderAccess());
  expect(result.current.snapshot.entries).toEqual([{ orderId: "o/?", valid: true }]);
  act(() => { expect(result.current.open("o/?")).toBe(true); });
  expect(mockRouter.push).toHaveBeenCalledWith("/rider/my-orders/o%2F%3F");
  expect(sessionStorage.getItem("delivery360-rider-transition-v1:owner:o%2F%3F")).toBe(raw);
});
it.each(["credential", "account", "role", "unmount"])("retires a captured navigation callback after %s", change => {
  const view = renderHook(() => useRiderOrderAccess()), open = view.result.current.open;
  if (change === "credential") act(() => storeTokens({ access_token: "changed", refresh_token: "changed-refresh" }));
  if (change === "account") { mockUser = { id: "another", role: "REPARTIDOR" }; view.rerender(); }
  if (change === "role") { mockUser = { id: "owner", role: "CLIENTE" }; view.rerender(); }
  if (change === "unmount") view.unmount();
  act(() => { expect(open("o")).toBe(false); });
  expect(mockRouter.push).not.toHaveBeenCalled();
});
it("refreshes discovery on focus, without dispatching navigation or clearing a malformed body", () => {
  const view = renderHook(() => useRiderOrderAccess());
  sessionStorage.setItem("delivery360-rider-transition-v1:owner:o", "PRIVATE");
  act(() => window.dispatchEvent(new Event("focus")));
  expect(view.result.current.snapshot.entries).toEqual([{ orderId: "o", valid: false }]);
  expect(mockRouter.push).not.toHaveBeenCalled();
  expect(sessionStorage.getItem("delivery360-rider-transition-v1:owner:o")).toBe("PRIVATE");
});
it("forgets discovered identities if storage becomes unavailable and recovers through local refresh", () => {
  reserveRiderTransition("owner", "o", "d", "COMPLETADA");
  const view = renderHook(() => useRiderOrderAccess());
  const original = Storage.prototype.getItem;
  const get = jest.spyOn(Storage.prototype, "getItem").mockImplementation(function (this: Storage, key) {
    if (key.startsWith("delivery360-rider-transition-v1:")) throw Error("PRIVATE");
    return original.call(this, key);
  });
  act(() => { view.result.current.refresh(); });
  expect(view.result.current.snapshot).toMatchObject({ ready: false, error: true, entries: [] });
  get.mockRestore();
  act(() => { view.result.current.refresh(); });
  expect(view.result.current.snapshot.entries).toHaveLength(1);
});

it.each(["account", "role", "logout", "disabled"])("observes a live-store %s change before React commits another render", change => {
  const view = renderHook(() => useRiderOrderAccess()), open = view.result.current.open;
  if (change === "account") mockUser = { id: "new-owner", role: "REPARTIDOR" };
  if (change === "role") mockUser = { id: "owner", role: "CLIENTE" };
  if (change === "logout") mockAuthenticated = false;
  if (change === "disabled") mockActive = false;
  act(() => { expect(open("o")).toBe(false); });
  expect(mockRouter.push).not.toHaveBeenCalled();
});
