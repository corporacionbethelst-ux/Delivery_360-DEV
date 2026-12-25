import { act, renderHook } from "@testing-library/react";
import { useFleetCatalogRead } from "@/hooks/useFleetCatalogRead";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import type { CatalogReadLease } from "@/hooks/useFleetCatalogRead";

beforeEach(() => { jest.useFakeTimers(); clearStoredTokens(); storeTokens({ access_token: "catalog294", refresh_token: "refresh294" }); });
afterEach(() => { clearStoredTokens(); jest.useRealTimers(); });
function begin(result: {current:ReturnType<typeof useFleetCatalogRead>}, timeout=jest.fn(), replace=false) {
  let lease: CatalogReadLease | null = null;
  act(() => { lease = result.current.begin(timeout, replace); });
  return lease!;
}
it("admits one read and keeps stable actions across renders", () => {
  const {result,rerender}=renderHook(useFleetCatalogRead); const action=result.current.begin,cancel=result.current.cancel;
  const lease=begin(result); expect(result.current.busy).toBe(true); expect(result.current.begin(jest.fn())).toBeNull();
  rerender(); expect(result.current.begin).toBe(action); expect(result.current.cancel).toBe(cancel);
  act(()=>lease.finish()); expect(result.current.busy).toBe(false); expect(lease.isCurrent()).toBe(false);
});
it("aborts a cancelled transport immediately without waiting for a response", () => {
  const {result}=renderHook(useFleetCatalogRead); const lease=begin(result);
  act(()=>{expect(result.current.cancel()).toBe(true);}); expect(lease.signal.aborted).toBe(true); expect(lease.isCurrent()).toBe(false); expect(result.current.busy).toBe(false);
});
it("replacement invalidates the previous lease and its finalizer cannot release the new one", () => {
  const {result}=renderHook(useFleetCatalogRead); const old=begin(result),next=begin(result,jest.fn(),true);
  expect(old.signal.aborted).toBe(true); expect(()=>old.assertCurrent()).toThrow();
  act(()=>old.finish()); expect(result.current.busy).toBe(true); expect(next.signal.aborted).toBe(false); expect(next.isCurrent()).toBe(true);
});
it("uses one total deadline across sequential dependent reads", () => {
  const {result}=renderHook(useFleetCatalogRead); const timeout=jest.fn(),lease=begin(result,timeout);
  act(()=>jest.advanceTimersByTime(20000)); lease.assertCurrent();
  act(()=>jest.advanceTimersByTime(9999)); expect(timeout).not.toHaveBeenCalled();
  act(()=>jest.advanceTimersByTime(1)); expect(timeout).toHaveBeenCalledTimes(1); expect(lease.signal.aborted).toBe(true); expect(result.current.busy).toBe(false);
});
it("retired timers cannot report errors during the replacement read", () => {
  const {result}=renderHook(useFleetCatalogRead); const oldTimeout=jest.fn();begin(result,oldTimeout);
  act(()=>jest.advanceTimersByTime(15000));const nextTimeout=jest.fn();begin(result,nextTimeout,true);
  act(()=>jest.advanceTimersByTime(15000));expect(oldTimeout).not.toHaveBeenCalled();expect(nextTimeout).not.toHaveBeenCalled();expect(result.current.busy).toBe(true);
});
it("logout immediately aborts its transport and suppresses deadline notifications", () => {
  const {result}=renderHook(useFleetCatalogRead); const timeout=jest.fn(),lease=begin(result,timeout);
  act(()=>clearStoredTokens());expect(lease.signal.aborted).toBe(true);expect(lease.isCurrent()).toBe(false);expect(result.current.busy).toBe(false);
  act(()=>jest.advanceTimersByTime(60000));expect(timeout).not.toHaveBeenCalled();
});
it("credential replacement cannot make an old response current", () => {
  const {result}=renderHook(useFleetCatalogRead);const old=begin(result);
  act(()=>{clearStoredTokens();storeTokens({access_token:"next294",refresh_token:"nextRefresh294"});});
  expect(()=>result.current.begin(jest.fn())).toThrow();const fresh=renderHook(useFleetCatalogRead);const next=begin(fresh.result);expect(old.isCurrent()).toBe(false);expect(next.isCurrent()).toBe(true);act(()=>old.finish());expect(fresh.result.current.busy).toBe(true);
});
it("unmount aborts the request and prevents later timeout notifications", () => {
  const {result,unmount}=renderHook(useFleetCatalogRead); const timeout=jest.fn(),lease=begin(result,timeout);unmount();
  expect(lease.signal.aborted).toBe(true);expect(lease.isCurrent()).toBe(false);act(()=>jest.advanceTimersByTime(60000));expect(timeout).not.toHaveBeenCalled();
});
it("a successful completion clears its timer", () => {
  const {result}=renderHook(useFleetCatalogRead); const timeout=jest.fn(),lease=begin(result,timeout);
  act(()=>lease.finish());act(()=>jest.advanceTimersByTime(60000));expect(timeout).not.toHaveBeenCalled();expect(lease.signal.aborted).toBe(false);
});
it("never starts without credentials", () => {
  const {result}=renderHook(useFleetCatalogRead);act(()=>clearStoredTokens());expect(()=>result.current.begin(jest.fn())).toThrow();expect(result.current.busy).toBe(false);
});

it("observes credential withdrawal from another tab and expires the dashboard session",()=>{
 const {result}=renderHook(useFleetCatalogRead);const lease=begin(result),expired=jest.fn();window.addEventListener("delivery360-session-expired",expired);
 act(()=>{localStorage.removeItem("access_token");localStorage.removeItem("refresh_token");window.dispatchEvent(new StorageEvent("storage",{key:"access_token"}));});expect(lease.signal.aborted).toBe(true);expect(expired).toHaveBeenCalledTimes(1);window.removeEventListener("delivery360-session-expired",expired);
});
it("observes withdrawn credentials when the window regains focus",()=>{
 const {result}=renderHook(useFleetCatalogRead);const lease=begin(result);act(()=>{localStorage.removeItem("access_token");window.dispatchEvent(new Event("focus"));});expect(lease.signal.aborted).toBe(true);expect(lease.isCurrent()).toBe(false);
});
it("ignores unrelated storage keys and removes observers on unmount",()=>{
 const {result,unmount}=renderHook(useFleetCatalogRead);const lease=begin(result);act(()=>window.dispatchEvent(new StorageEvent("storage",{key:"unrelated294"})));expect(lease.isCurrent()).toBe(true);unmount();const expired=jest.fn();window.addEventListener("delivery360-session-expired",expired);act(()=>{localStorage.removeItem("access_token");window.dispatchEvent(new Event("focus"));});expect(expired).not.toHaveBeenCalled();window.removeEventListener("delivery360-session-expired",expired);
});
