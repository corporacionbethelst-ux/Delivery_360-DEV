import { act, renderHook, waitFor } from "@testing-library/react";
import { useOperatorOrderPage } from "@/hooks/useOperatorOrderPage";
import { readOrderCatalogPage } from "@/services/order-catalog-page.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
jest.mock("@/services/order-catalog-page.service", () => ({
  readOrderCatalogPage: jest.fn(),
}));
const read = jest.mocked(readOrderCatalogPage);
const page = (offset = 0, total = 1, ids = ["one"]) => ({
  items: ids.map((id) => ({ id })),
  total,
  limit: 20,
  offset,
});
const defer = () => {
  let resolve!: (v: any) => void, reject!: (v: any) => void;
  const promise = new Promise<any>((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
};
beforeEach(() => {
  jest.resetAllMocks();
  storeTokens({ access_token: "a", refresh_token: "ra" });
  read.mockResolvedValue(page() as never);
});
afterEach(() => clearStoredTokens());
it("late actions cannot start reads after unmount", async () => {
  const view = renderHook(() => useOperatorOrderPage({}));
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  const retired = view.result.current;
  view.unmount();
  await act(async () => {
    await retired.load();
    await retired.refresh();
    await retired.apply();
    await retired.retry();
  });
  expect(read).toHaveBeenCalledTimes(1);
});
it("late actions cannot use replacement credentials even before the caller remounts", async () => {
  const view = renderHook(() => useOperatorOrderPage({}));
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  const retired = view.result.current;
  storeTokens({ access_token: "b", refresh_token: "rb" });
  await act(async () => {
    await retired.load();
    await retired.refresh();
    await retired.apply();
    await retired.retry();
  });
  expect(read).toHaveBeenCalledTimes(1);
});
it("an older response cannot replace the newer query or release its loading state", async () => {
  const first = defer(),
    second = defer();
  read.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
  const view = renderHook(() => useOperatorOrderPage({}));
  let pending!: Promise<void>;
  act(() => {
    pending = view.result.current.load({ search: "new" });
  });
  await act(async () => first.resolve(page(0, 1, ["old"])));
  expect(view.result.current.snapshot).toBeNull();
  expect(view.result.current.loading).toBe(true);
  await act(async () => {
    second.resolve(page(0, 1, ["new"]));
    await pending;
  });
  expect(view.result.current.snapshot?.items[0].id).toBe("new");
  expect(view.result.current.snapshot?.query.search).toBe("new");
});
it("a late access denial cannot erase a newer confirmed response", async () => {
  const old = defer();
  read
    .mockReturnValueOnce(old.promise)
    .mockResolvedValueOnce(page(0, 1, ["new"]) as never);
  const view = renderHook(() => useOperatorOrderPage({}));
  await act(async () => view.result.current.load({ search: "new" }));
  await act(async () => old.reject({ response: { status: 403 } }));
  expect(view.result.current.snapshot?.items[0].id).toBe("new");
  expect(view.result.current.error).toBeNull();
});
it("rejects repeated identities across adjacent reads and preserves the earlier page", async () => {
  read
    .mockResolvedValueOnce(page(0, 40, ["same"]) as never)
    .mockResolvedValueOnce(page(20, 40, ["same"]) as never);
  const view = renderHook(() => useOperatorOrderPage({}));
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  await act(async () => view.result.current.load({ offset: 20 }));
  expect(view.result.current.snapshot?.offset).toBe(0);
  expect(view.result.current.error).toContain("No se pudo");
});
it("does not publish an intermediate empty result before corrective read succeeds", async () => {
  const correction = defer();
  read
    .mockResolvedValueOnce(page() as never)
    .mockResolvedValueOnce(page(40, 0, []) as never)
    .mockReturnValueOnce(correction.promise);
  const view = renderHook(() => useOperatorOrderPage({}));
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  let pending!: Promise<void>;
  act(() => {
    pending = view.result.current.load({ offset: 40 });
  });
  await waitFor(() => expect(read).toHaveBeenCalledTimes(3));
  expect(view.result.current.snapshot?.items[0].id).toBe("one");
  await act(async () => {
    correction.resolve(page(0, 0, []));
    await pending;
  });
  expect(view.result.current.snapshot?.total).toBe(0);
  expect(view.result.current.snapshot?.offset).toBe(0);
});
it("does not loop if the total shrinks again during the one corrective read", async () => {
  read
    .mockResolvedValueOnce(page() as never)
    .mockResolvedValueOnce(page(40, 21, []) as never)
    .mockResolvedValueOnce(page(20, 0, []) as never);
  const view = renderHook(() => useOperatorOrderPage({}));
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  await act(async () => view.result.current.load({ offset: 40 }));
  expect(read).toHaveBeenCalledTimes(3);
  expect(view.result.current.snapshot?.offset).toBe(20);
  expect(view.result.current.snapshot?.total).toBe(0);
});
it("access denial during corrective read removes old private data", async () => {
  read
    .mockResolvedValueOnce(page() as never)
    .mockResolvedValueOnce(page(40, 0, []) as never)
    .mockRejectedValueOnce({ response: { status: 401 } });
  const view = renderHook(() => useOperatorOrderPage({}));
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  await act(async () => view.result.current.load({ offset: 40 }));
  expect(view.result.current.snapshot).toBeNull();
  expect(view.result.current.error).toContain("Acceso no confirmado");
});
it("invalid input never reaches the service and does not drop a verified page", async () => {
  const view = renderHook(() => useOperatorOrderPage({}));
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  await act(async () => view.result.current.load({ search: "x".repeat(201) }));
  expect(read).toHaveBeenCalledTimes(1);
  expect(view.result.current.snapshot?.total).toBe(1);
  expect(view.result.current.message).toContain("200 caracteres");
});

it("manual cancellation aborts transport and retains only the last confirmed page", async () => {
  const view = renderHook(() => useOperatorOrderPage({}));
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  const held = defer(); read.mockReturnValueOnce(held.promise); let work!: Promise<void>;
  act(() => { work = view.result.current.load({ search: "cancelled" }); });
  const signal = read.mock.calls[1][1]!; act(() => view.result.current.cancel());
  expect(signal.aborted).toBe(true); expect(view.result.current.loading).toBe(false);
  expect(view.result.current.snapshot?.items[0].id).toBe("one");
  expect(view.result.current.error).toContain("retirada"); expect(view.result.current.message).toBeNull();
  await act(async () => { held.resolve(page(0, 1, ["late"])); await work; });
  expect(view.result.current.snapshot?.items[0].id).toBe("one"); expect(read).toHaveBeenCalledTimes(2);
});
it("the deadline covers the original and corrective reads together", async () => {
  jest.useFakeTimers();
  try {
    const held = defer();
    const view = renderHook(() => useOperatorOrderPage({}));
    await act(async () => {});
    read.mockResolvedValueOnce(page(40, 0, []) as never).mockReturnValueOnce(held.promise);
    let work!: Promise<void>; act(() => { work = view.result.current.load({ offset: 40 }); });
    await act(async () => {});
    expect(read).toHaveBeenCalledTimes(3);
    expect(read.mock.calls[1][1]).toBe(read.mock.calls[2][1]);
    act(() => jest.advanceTimersByTime(30000));
    expect(read.mock.calls[2][1]!.aborted).toBe(true);
    expect(view.result.current.message).toContain("30 segundos"); expect(view.result.current.loading).toBe(false);
    await act(async () => { held.resolve(page(0, 0, [])); await work; });
    expect(view.result.current.snapshot?.items[0].id).toBe("one");
    expect(read).toHaveBeenCalledTimes(3);
  } finally { jest.useRealTimers(); }
});
it("unmount aborts the pending transport immediately", async () => {
  const held = defer(); read.mockReturnValueOnce(held.promise);
  const view = renderHook(() => useOperatorOrderPage({})); const signal = read.mock.calls[0][1]!;
  view.unmount(); expect(signal.aborted).toBe(true);
  await act(async () => held.resolve(page()));
});

it("a corrective read throttle never repeats automatically and captured actions respect the same pause", async () => {
  jest.useFakeTimers();
  try {
    const view = renderHook(() => useOperatorOrderPage({}));
    await act(async () => {});
    const old = view.result.current;
    read.mockResolvedValueOnce(page(40, 0, []) as never)
      .mockRejectedValueOnce({ response: { status: 429, headers: { "Retry-After": "2" } } });
    await act(async () => { await old.load({ offset: 40 }); });
    expect(view.result.current.waitSeconds).toBe(2);
    expect(view.result.current.snapshot?.items[0].id).toBe("one");
    await act(async () => { await old.load(); await old.refresh(); await old.apply(); await old.retry(); });
    expect(read).toHaveBeenCalledTimes(3);
    act(() => jest.advanceTimersByTime(2000));
    expect(read).toHaveBeenCalledTimes(3); expect(view.result.current.blocked).toBe(true);
    await act(async () => { await view.result.current.retry(); });
    expect(read).toHaveBeenCalledTimes(4); expect(read.mock.calls[3][0]?.offset).toBe(0);
    expect(view.result.current.error).toBeNull();
  } finally { jest.useRealTimers(); }
});
