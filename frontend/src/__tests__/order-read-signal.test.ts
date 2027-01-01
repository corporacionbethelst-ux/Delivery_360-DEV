import { readOrderCatalogPage, readOrderExport, readMyOrderCatalogPage } from "@/services/order-catalog-page.service";
import { api } from "@/lib/api";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn() } }));
const readers = [readOrderCatalogPage, readOrderExport, readMyOrderCatalogPage];
const body = (own: boolean, complete: boolean) => ({
  items: [], total: 0, offset: 0, limit: complete ? 1000 : 20,
  ...(own ? { owner_rider_id: "00000000-0000-4000-a000-000000000149" } : {}),
  ...(complete ? { scope: "complete_filtered_query" } : {}),
});
beforeEach(() => { jest.resetAllMocks(); storeTokens({ access_token: "signal-a", refresh_token: "signal-r" }); });
afterEach(() => clearStoredTokens());
it.each(readers)("rejects an already aborted request before HTTP: %p", async reader => {
  const c = new AbortController(); c.abort();
  await expect(reader({}, c.signal)).rejects.toThrow("retirada");
  expect(api.get).not.toHaveBeenCalled();
});
it.each(readers)("forwards the exact signal and accepts the original valid envelope: %p", async reader => {
  const c = new AbortController();
  jest.mocked(api.get).mockResolvedValue(body(reader === readMyOrderCatalogPage, reader === readOrderExport));
  await expect(reader({}, c.signal)).resolves.toMatchObject({ items: [], total: 0 });
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(jest.mocked(api.get).mock.calls[0][1]?.signal).toBe(c.signal);
});
it.each(readers)("rejects late success even if transport ignores abort: %p", async reader => {
  const c = new AbortController(); let finish!: (v: unknown) => void;
  jest.mocked(api.get).mockReturnValue(new Promise(resolve => { finish = resolve; }));
  const request = reader({}, c.signal); c.abort();
  finish(body(reader === readMyOrderCatalogPage, reader === readOrderExport));
  await expect(request).rejects.toThrow("retirada");
});
it.each(readers)("does not convert a retired failure into a normal page or export: %p", async reader => {
  const c = new AbortController(); let reject!: (v: unknown) => void;
  jest.mocked(api.get).mockReturnValue(new Promise((_yes, no) => { reject = no; }));
  const request = reader({}, c.signal); c.abort(); reject({ response: { status: 409 } });
  await expect(request).rejects.toThrow("retirada");
});
