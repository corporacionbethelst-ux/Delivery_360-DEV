import { act, renderHook, waitFor } from "@testing-library/react";
import { useManagerOrderPage } from "@/hooks/useManagerOrderPage";
import { readOrderCatalogPage, readOrderExport } from "@/services/order-catalog-page.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { downloadCSV } from "@/lib/csv-export";
jest.mock("@/services/order-catalog-page.service", () => ({
  readOrderCatalogPage: jest.fn(), readOrderExport: jest.fn(),
  OrderExportTooLarge: class extends Error {},
}));
jest.mock("@/lib/csv-export", () => ({ downloadCSV: jest.fn(() => true) }));
const read = jest.mocked(readOrderCatalogPage), exp = jest.mocked(readOrderExport);
const page = (id = "confirmed") => ({ items: [{ id }], total: 1, limit: 20, offset: 0 });
const defer = () => {
  let resolve!: (v: any) => void, reject!: (v: any) => void;
  const promise = new Promise<any>((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
};
const events = { retire: jest.fn(), read: jest.fn() };
const mount = () => renderHook(() => useManagerOrderPage({}, events));
beforeEach(() => {
  jest.resetAllMocks(); storeTokens({ access_token: "control-a", refresh_token: "control-r" });
  read.mockResolvedValue(page() as never); exp.mockResolvedValue(page("exported") as never);
  jest.mocked(downloadCSV).mockReturnValue(true);
});
afterEach(() => { clearStoredTokens(); jest.useRealTimers(); });
it("starts no work after unmount or credential replacement", async () => {
  const v = mount(); await act(async () => { await v.result.current.load(); });
  const retired = v.result.current; v.unmount();
  await act(async () => { await retired.load(); await retired.exportRows("complete"); });
  expect(read).toHaveBeenCalledTimes(1); expect(exp).not.toHaveBeenCalled();
  const w = mount(); await act(async () => { await w.result.current.load(); });
  const old = w.result.current; act(() => storeTokens({ access_token: "new", refresh_token: "new-r" }));
  await act(async () => { await old.load(); await old.exportRows("complete"); });
  expect(read).toHaveBeenCalledTimes(2); expect(exp).not.toHaveBeenCalled();
});
it("cancels a pending read, retains the confirmed page and never retries automatically", async () => {
  const v = mount(); await act(async () => { await v.result.current.load(); });
  const held = defer(); read.mockReturnValueOnce(held.promise);
  let work!: Promise<unknown>; act(() => { work = v.result.current.load({ search: "new" }); });
  const signal = read.mock.calls[1][1]!; act(() => v.result.current.cancel());
  expect(signal.aborted).toBe(true); expect(v.result.current.loading).toBe(false);
  expect(v.result.current.snapshot?.items[0].id).toBe("confirmed");
  expect(v.result.current.blocked).toBe(true); expect(v.result.current.message).toBeNull();
  expect(v.result.current.notice).toContain("No se repetirán");
  await act(async () => { held.resolve(page("retired")); await work; });
  expect(v.result.current.snapshot?.items[0].id).toBe("confirmed"); expect(read).toHaveBeenCalledTimes(2);
  await act(async () => { await v.result.current.load(); });
  expect(read.mock.calls[2][0]?.search).toBe("new"); expect(v.result.current.error).toBeNull();
});
it("one total deadline retires a non-cooperative transport and allows explicit recovery", async () => {
  jest.useFakeTimers(); const held = defer(); read.mockReturnValueOnce(held.promise);
  const v = mount(); let work!: Promise<unknown>; act(() => { work = v.result.current.load(); });
  const signal = read.mock.calls[0][1]!;
  act(() => jest.advanceTimersByTime(30000));
  expect(signal.aborted).toBe(true); expect(v.result.current.loading).toBe(false);
  expect(v.result.current.message).toContain("30 segundos"); expect(v.result.current.snapshot).toBeNull();
  expect(read).toHaveBeenCalledTimes(1);
  await act(async () => { held.resolve(page("late")); await work; });
  expect(v.result.current.snapshot).toBeNull();
  await act(async () => { await v.result.current.load(); });
  expect(v.result.current.snapshot?.items[0].id).toBe("confirmed"); expect(v.result.current.error).toBeNull();
});
it("superseding aborts the old request and its finally cannot release the replacement", async () => {
  const a = defer(), b = defer(); read.mockReturnValueOnce(a.promise).mockReturnValueOnce(b.promise);
  const v = mount(); let first!: Promise<unknown>, second!: Promise<unknown>;
  act(() => { first = v.result.current.load(); });
  const old = read.mock.calls[0][1]!;
  act(() => { second = v.result.current.load({ search: "current" }); });
  expect(old.aborted).toBe(true); const fresh = read.mock.calls[1][1]!;
  await act(async () => { a.resolve(page("old")); await first; });
  expect(v.result.current.loading).toBe(true); expect(fresh.aborted).toBe(false);
  await act(async () => { b.resolve(page("new")); await second; });
  expect(v.result.current.snapshot?.items[0].id).toBe("new");
});
it.each(["unmount", "credentials"])("aborts the read on %s before it can publish", async why => {
  const held = defer(); read.mockReturnValueOnce(held.promise);
  const v = mount(); let work!: Promise<unknown>; act(() => { work = v.result.current.load(); });
  const signal = read.mock.calls[0][1]!;
  act(() => { if (why === "unmount") v.unmount(); else clearStoredTokens(); });
  expect(signal.aborted).toBe(true);
  await act(async () => { held.resolve(page("late")); await work; });
  expect(events.read).not.toHaveBeenCalled();
});
it("cancelling an export never discards a verified query or downloads its late result", async () => {
  const v = mount(); await act(async () => { await v.result.current.load(); });
  const held = defer(); exp.mockReturnValueOnce(held.promise); let work!: Promise<unknown>;
  act(() => { work = v.result.current.exportRows("complete"); });
  const signal = exp.mock.calls[0][1]!; act(() => v.result.current.cancel());
  expect(signal.aborted).toBe(true); expect(v.result.current.exporting).toBe(false);
  expect(v.result.current.error).toBeNull(); expect(v.result.current.snapshot?.total).toBe(1);
  await act(async () => { held.resolve(page("late")); await work; });
  expect(downloadCSV).not.toHaveBeenCalled(); expect(v.result.current.lastExport).toBeNull();
});
it("a cancelled export's finally cannot unlock a newer export", async () => {
  const v = mount(); await act(async () => { await v.result.current.load(); });
  const a = defer(), b = defer(); exp.mockReturnValueOnce(a.promise).mockReturnValueOnce(b.promise);
  let first!: Promise<unknown>, second!: Promise<unknown>;
  act(() => { first = v.result.current.exportRows("complete"); });
  act(() => v.result.current.cancel());
  act(() => { second = v.result.current.exportRows("complete"); });
  await act(async () => { a.resolve(page("old")); await first; });
  expect(v.result.current.exporting).toBe(true); expect(downloadCSV).not.toHaveBeenCalled();
  await act(async () => { b.resolve(page("new")); await second; });
  expect(downloadCSV).toHaveBeenCalledTimes(1); expect(v.result.current.lastExport?.rows).toBe(1);
  const guard = jest.mocked(downloadCSV).mock.calls[0][2]!;
  expect(() => guard()).toThrow();
});
it("export timeout preserves the query and requires another explicit action", async () => {
  jest.useFakeTimers(); const v = mount(); await act(async () => { await v.result.current.load(); });
  const held = defer(); exp.mockReturnValueOnce(held.promise); let work!: Promise<unknown>;
  act(() => { work = v.result.current.exportRows("complete"); });
  act(() => jest.advanceTimersByTime(30000));
  expect(exp.mock.calls[0][1]!.aborted).toBe(true);
  expect(v.result.current.exporting).toBe(false); expect(v.result.current.message).toContain("30 segundos");
  expect(v.result.current.error).toBeNull(); expect(v.result.current.snapshot?.total).toBe(1);
  await act(async () => { held.resolve(page("late")); await work; });
  expect(downloadCSV).not.toHaveBeenCalled(); expect(exp).toHaveBeenCalledTimes(1);
});
it("access denial still removes private rows after signal-aware export", async () => {
  const v = mount(); await act(async () => { await v.result.current.load(); });
  exp.mockRejectedValueOnce({ response: { status: 403 } });
  await act(async () => { await v.result.current.exportRows("complete"); });
  expect(v.result.current.snapshot).toBeNull(); expect(v.result.current.exporting).toBe(false);
});

it("a 429 retains the confirmed page, prevents every captured read action and requires explicit recovery", async () => {
  jest.useFakeTimers(); const v = mount();
  await act(async () => { await v.result.current.load(); });
  const old = v.result.current;
  read.mockRejectedValueOnce({ response: { status: 429, headers: { "Retry-After": "3" } } });
  await act(async () => { await old.load({ search: "limited" }); });
  expect(v.result.current.waitSeconds).toBe(3); expect(v.result.current.snapshot?.items[0].id).toBe("confirmed");
  await act(async () => { await old.load(); await old.apply(); await old.go(20); await old.resize(50); await old.exportRows("complete"); });
  expect(read).toHaveBeenCalledTimes(2); expect(exp).not.toHaveBeenCalled();
  act(() => jest.advanceTimersByTime(3000));
  expect(v.result.current.waiting).toBe(false); expect(read).toHaveBeenCalledTimes(2);
  expect(v.result.current.blocked).toBe(true);
  await act(async () => { await old.exportRows("page"); await old.go(20); await old.resize(50); });
  expect(downloadCSV).not.toHaveBeenCalled(); expect(read).toHaveBeenCalledTimes(2);
  await act(async () => { await v.result.current.load(); });
  expect(read.mock.calls[2][0]?.search).toBe("limited"); expect(v.result.current.error).toBeNull();
});
it("a throttled export preserves its query and captured callbacks cannot bypass the pause", async () => {
  jest.useFakeTimers(); const v = mount();
  await act(async () => { await v.result.current.load(); });
  const exportAgain = v.result.current.exportRows;
  exp.mockRejectedValueOnce({ response: { status: 503, headers: { "Retry-After": "2" } } });
  await act(async () => { await exportAgain("complete"); });
  expect(v.result.current.waitSeconds).toBe(2); expect(v.result.current.snapshot?.total).toBe(1);
  expect(v.result.current.error).toBeNull(); expect(downloadCSV).not.toHaveBeenCalled();
  await act(async () => { await exportAgain("complete"); await v.result.current.load(); });
  expect(exp).toHaveBeenCalledTimes(1); expect(read).toHaveBeenCalledTimes(1);
  act(() => jest.advanceTimersByTime(2000));
  expect(exp).toHaveBeenCalledTimes(1); expect(downloadCSV).not.toHaveBeenCalled();
  await act(async () => { await v.result.current.exportRows("complete"); });
  expect(exp).toHaveBeenCalledTimes(2); expect(downloadCSV).toHaveBeenCalledTimes(1);
});
it("a retired request's late throttle cannot postpone a newer successful query", async () => {
  const a = defer(); read.mockReturnValueOnce(a.promise);
  const v = mount(); let old!: Promise<unknown>;
  act(() => { old = v.result.current.load(); });
  act(() => v.result.current.cancel());
  await act(async () => { await v.result.current.load(); });
  await act(async () => { a.reject({ response: { status: 429, headers: { "Retry-After": "60" } } }); await old; });
  expect(v.result.current.waiting).toBe(false); expect(v.result.current.snapshot?.items[0].id).toBe("confirmed");
  expect(v.result.current.error).toBeNull();
});

it("a captured export callback cannot publish an older page after a failed read", async () => {
  const v = mount(); await act(async () => { await v.result.current.load(); });
  const old = v.result.current;
  read.mockRejectedValueOnce({ response: { status: 500 } });
  await act(async () => { await v.result.current.load(); });
  await act(async () => { await old.exportRows("page"); await old.go(20); await old.resize(50); });
  expect(downloadCSV).not.toHaveBeenCalled(); expect(read).toHaveBeenCalledTimes(2);
  expect(v.result.current.snapshot?.items[0].id).toBe("confirmed");
  await act(async () => { await v.result.current.load(); });
  await act(async () => { await v.result.current.exportRows("page"); });
  expect(downloadCSV).toHaveBeenCalledTimes(1);
});
