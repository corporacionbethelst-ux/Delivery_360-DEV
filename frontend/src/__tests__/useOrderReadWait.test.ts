import { act, renderHook } from "@testing-library/react";
import { useOrderReadWait } from "@/hooks/useOrderReadWait";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
const limited = (seconds = "3", status = 429) => ({ response: { status, headers: { "Retry-After": seconds } } });
beforeEach(() => { jest.useFakeTimers(); storeTokens({ access_token: "wait-a", refresh_token: "wait-r" }); });
afterEach(() => { clearStoredTokens(); jest.useRealTimers(); });
it("blocks immediately before React paints, expires monotonically and never starts a request", () => {
  const v = renderHook(() => useOrderReadWait()), old = v.result.current;
  act(() => {
    expect(old.hold(limited())).toBe(true);
    expect(old.canRead()).toBe(false);
  });
  expect(v.result.current.seconds).toBe(3);
  act(() => jest.setSystemTime(Date.now() + 86400000));
  expect(v.result.current.canRead()).toBe(false);
  act(() => jest.advanceTimersByTime(2000));
  expect(v.result.current.seconds).toBe(1);
  act(() => jest.advanceTimersByTime(1000));
  expect(v.result.current.waiting).toBe(false); expect(v.result.current.canRead()).toBe(true);
});
it("later shorter hints cannot shorten a pause and later longer hints extend it", () => {
  const v = renderHook(() => useOrderReadWait());
  act(() => { v.result.current.hold(limited("5")); });
  act(() => jest.advanceTimersByTime(1000));
  act(() => { v.result.current.hold(limited("1")); });
  expect(v.result.current.seconds).toBe(4);
  act(() => { v.result.current.hold(limited("6")); });
  expect(v.result.current.seconds).toBe(6);
});
it("credential withdrawal retires the original callbacks and does not transfer the pause", () => {
  const v = renderHook(() => useOrderReadWait()), old = v.result.current;
  act(() => { old.hold(limited()); });
  act(() => storeTokens({ access_token: "wait-b", refresh_token: "wait-b-r" }));
  expect(old.canRead()).toBe(false);
  act(() => { expect(old.hold(limited("10"))).toBe(false); });
  const replacement = renderHook(() => useOrderReadWait());
  expect(replacement.result.current.canRead()).toBe(true); expect(replacement.result.current.seconds).toBe(0);
  act(() => jest.advanceTimersByTime(10000));
  expect(v.result.current.seconds).toBe(0); expect(replacement.result.current.waiting).toBe(false);
});
it("unmount clears its timer and a captured hold cannot start another one", () => {
  const v = renderHook(() => useOrderReadWait()), old = v.result.current;
  act(() => { old.hold(limited()); });
  v.unmount();
  expect(old.canRead()).toBe(false); expect(old.hold(limited())).toBe(false);
  expect(jest.getTimerCount()).toBe(0);
});
it("a long hint is counted by one second ticks without a long overflowing timer", () => {
  const v = renderHook(() => useOrderReadWait());
  act(() => { v.result.current.hold(limited("2147483647")); });
  act(() => jest.advanceTimersByTime(1000));
  expect(v.result.current.seconds).toBe(2147483646); expect(jest.getTimerCount()).toBe(1);
});
it("503 without a valid hint, access denial and success never introduce a pause", () => {
  const v = renderHook(() => useOrderReadWait());
  act(() => {
    expect(v.result.current.hold(limited("invalid", 503))).toBe(false);
    expect(v.result.current.hold(limited("60", 403))).toBe(false);
    expect(v.result.current.hold(limited("0"))).toBe(false);
  });
  expect(v.result.current.canRead()).toBe(true); expect(jest.getTimerCount()).toBe(0);
});
