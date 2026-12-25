import { act, renderHook } from "@testing-library/react";
import {
  useCancellableFleetRead,
  FLEET_READ_TIMEOUT_MS,
  type FleetReadLease,
} from "@/hooks/useCancellableFleetRead";

beforeEach(() => jest.useFakeTimers());
afterEach(() => jest.useRealTimers());

function start(
  result: { current: ReturnType<typeof useCancellableFleetRead> },
  timeout = jest.fn(),
) {
  let lease: FleetReadLease | null = null;
  act(() => {
    lease = result.current.start(timeout);
  });
  return lease!;
}

it("allows one active read and releases a completed read", () => {
  const { result } = renderHook(useCancellableFleetRead);
  const lease = start(result);
  expect(result.current.busy).toBe(true);
  expect(result.current.start(jest.fn())).toBeNull();
  expect(() => lease.assertCurrent()).not.toThrow();
  act(() => lease.finish());
  expect(result.current.busy).toBe(false);
  expect(() => lease.assertCurrent()).toThrow();
});

it("cancels an unresolved read immediately and aborts its transport", () => {
  const { result } = renderHook(useCancellableFleetRead);
  const lease = start(result);
  act(() => {
    expect(result.current.cancel()).toBe(true);
  });
  expect(lease.signal.aborted).toBe(true);
  expect(result.current.busy).toBe(false);
  expect(() => lease.assertCurrent()).toThrow();
  expect(result.current.cancel()).toBe(false);
});

it("an old completion cannot unlock or abort the replacement", () => {
  const { result } = renderHook(useCancellableFleetRead);
  const old = start(result);
  act(() => {
    result.current.cancel();
  });
  const current = start(result);
  act(() => old.finish());
  expect(result.current.busy).toBe(true);
  expect(current.signal.aborted).toBe(false);
  expect(() => current.assertCurrent()).not.toThrow();
});

it("enforces the total UI deadline without relying on a settling transport", () => {
  const { result } = renderHook(useCancellableFleetRead);
  const timeout = jest.fn(),
    lease = start(result, timeout);
  act(() => jest.advanceTimersByTime(FLEET_READ_TIMEOUT_MS - 1));
  expect(result.current.busy).toBe(true);
  act(() => jest.advanceTimersByTime(1));
  expect(result.current.busy).toBe(false);
  expect(lease.signal.aborted).toBe(true);
  expect(timeout).toHaveBeenCalledTimes(1);
  act(() => jest.advanceTimersByTime(FLEET_READ_TIMEOUT_MS));
  expect(timeout).toHaveBeenCalledTimes(1);
});

it("cancelled deadlines cannot report a timeout during a newer read", () => {
  const { result } = renderHook(useCancellableFleetRead);
  const oldTimeout = jest.fn();
  start(result, oldTimeout);
  act(() => jest.advanceTimersByTime(10_000));
  act(() => {
    result.current.cancel();
  });
  const current = start(result);
  act(() => jest.advanceTimersByTime(20_000));
  expect(oldTimeout).not.toHaveBeenCalled();
  expect(result.current.busy).toBe(true);
  expect(current.signal.aborted).toBe(false);
});

it("completion clears its deadline", () => {
  const { result } = renderHook(useCancellableFleetRead);
  const timeout = jest.fn(),
    lease = start(result, timeout);
  act(() => lease.finish());
  act(() => jest.advanceTimersByTime(FLEET_READ_TIMEOUT_MS));
  expect(timeout).not.toHaveBeenCalled();
  expect(lease.signal.aborted).toBe(false);
});

it("unmount aborts without a later notification", () => {
  const { result, unmount } = renderHook(useCancellableFleetRead);
  const timeout = jest.fn(),
    lease = start(result, timeout);
  unmount();
  expect(lease.signal.aborted).toBe(true);
  act(() => jest.advanceTimersByTime(FLEET_READ_TIMEOUT_MS));
  expect(timeout).not.toHaveBeenCalled();
  expect(() => lease.assertCurrent()).toThrow();
});

it("a late finish after timeout does not release the retry", () => {
  const { result } = renderHook(useCancellableFleetRead);
  const old = start(result);
  act(() => jest.advanceTimersByTime(FLEET_READ_TIMEOUT_MS));
  const retry = start(result);
  act(() => old.finish());
  expect(result.current.busy).toBe(true);
  expect(() => retry.assertCurrent()).not.toThrow();
});
