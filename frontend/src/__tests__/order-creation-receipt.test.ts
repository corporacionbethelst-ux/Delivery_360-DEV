import { act, renderHook, waitFor } from "@testing-library/react";
import { useOrderCreation } from "@/hooks/useOrderCreation";
import type { OrderCreateInput } from "@/services/order.service";
import { api } from "@/lib/api";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
import {
  validateCreationReceipt,
  orderCreationService,
} from "@/services/order-creation.service";
import {
  creationRaw,
  saveCreationIntent,
  readCreationReview,
  saveReceiptedCreationIntent,
  clearCreationIntent,
} from "@/lib/order-creation-intent";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
const owner = "00000000-0000-4000-8000-000000000145",
  key = "00000000-0000-4000-8000-000000000146",
  oid = "00000000-0000-4000-8000-000000000147";
const receipt = () => ({
  version: 1,
  actor_id: owner,
  request_key: key,
  order_id: oid,
  created_at: "2026-12-01T00:00:00Z",
  pricing: {
    version: 1,
    revision: 1,
    currency: "USD",
    subtotal: "0.30",
    delivery_fee: "0.20",
    total: "0.50",
  },
});
beforeEach(() => {
  jest.resetAllMocks();
  sessionStorage.clear();
  storeTokens({ access_token: "test146", refresh_token: "refresh146" });
  Object.defineProperty(global.crypto, "randomUUID", {
    configurable: true,
    value: () => key,
  });
});
afterEach(() => {
  jest.restoreAllMocks();
  clearStoredTokens();
  sessionStorage.clear();
});
it("keeps the legacy marker manual and never overwrites it", () => {
  saveCreationIntent(owner);
  const r = readCreationReview(owner);
  expect(r.intent?.version).toBe(1);
  expect(() => saveReceiptedCreationIntent(owner)).toThrow();
  expect(creationRaw(owner)).toBe(r.raw);
});
it("persists only a verified account/key/version in the shared slot", () => {
  const r = saveReceiptedCreationIntent(owner);
  expect(JSON.parse(r.raw)).toEqual({ version: 2, owner, request_key: key });
  expect(readCreationReview(owner).intent).toEqual(r.intent);
  expect(() => saveCreationIntent(owner)).toThrow();
  clearCreationIntent(owner, r.raw);
  expect(creationRaw(owner)).toBeNull();
});
it("does not clear a marker that changed after capture", () => {
  const r = saveReceiptedCreationIntent(owner);
  sessionStorage.setItem(
    `delivery360-order-creation-review-v1:${owner}`,
    r.raw + " ",
  );
  expect(() => clearCreationIntent(owner, r.raw)).toThrow();
});
it.each([
  null,
  [],
  {},
  { version: 2, owner, request_key: "bad" },
  { version: 2, owner: "another", request_key: key },
  { version: 2, owner, request_key: key, payload: "private" },
])("blocks malformed markers %p", (value) => {
  sessionStorage.setItem(
    `delivery360-order-creation-review-v1:${owner}`,
    JSON.stringify(value),
  );
  expect(() => readCreationReview(owner)).toThrow();
});
it.each([
  { actor_id: oid },
  { request_key: oid },
  { order_id: "bad" },
  { version: 2 },
  { created_at: "bad" },
  { created_at: "2026-12-01T00:00:00" },
  { created_at: "2026-02-31T00:00:00Z" },
  { extra: "private" },
])("rejects contradictory receipt metadata %p", (change) =>
  expect(() =>
    validateCreationReceipt({ ...receipt(), ...change }, owner, key),
  ).toThrow(),
);
it.each([
  { currency: "VES" },
  { revision: 2 },
  { total: "0.51" },
  { total: 0.5 },
  { subtotal: "0.3" },
  { items: [] },
  { version: true },
])("rejects non-original or malformed pricing %p", (change) =>
  expect(() =>
    validateCreationReceipt(
      { ...receipt(), pricing: { ...receipt().pricing, ...change } },
      owner,
      key,
    ),
  ).toThrow(),
);
it("GET recovery is actor/key bound and never POSTs", async () => {
  jest.mocked(api.get).mockResolvedValue(receipt());
  expect(await orderCreationService.receipt(owner, key)).toEqual(receipt());
  expect(api.get).toHaveBeenCalledWith(`/orders/creation-requests/${key}`);
  expect(api.post).not.toHaveBeenCalled();
});
it("rejects a late receipt after credentials change", async () => {
  let resolve!: (v: unknown) => void;
  jest
    .mocked(api.get)
    .mockImplementation(() => new Promise((yes) => (resolve = yes)));
  const task = orderCreationService.receipt(owner, key);
  storeTokens({ access_token: "other146", refresh_token: "otherrefresh" });
  resolve(receipt());
  await expect(task).rejects.toThrow();
});

const body = {
  customer_name: "private customer",
  customer_phone: "123",
  pickup_address: "A",
  delivery_address: "B",
  delivery_contact: "C",
  items: [{ quantity: 3, unit_price: "0.10" }],
  delivery_fee: "0.20",
} as OrderCreateInput;
it("does not send a creation invoked after its workspace unmounted", async () => {
  const view = renderHook(() => useOrderCreation(owner));
  await waitFor(() => expect(view.result.current.checking).toBe(false));
  const retired = view.result.current.create;
  view.unmount();
  await act(async () => retired(body));
  expect(api.post).not.toHaveBeenCalled();
  expect(creationRaw(owner)).toBeNull();
});
it("does not submit an old proposal using newly changed credentials", async () => {
  const view = renderHook(() => useOrderCreation(owner));
  await waitFor(() => expect(view.result.current.checking).toBe(false));
  const retired = view.result.current.create;
  storeTokens({ access_token: "new-account", refresh_token: "new-refresh" });
  await act(async () => retired(body));
  expect(api.post).not.toHaveBeenCalled();
  expect(creationRaw(owner)).toBeNull();
});
it("does not query an old account key after credentials changed", async () => {
  const saved = saveReceiptedCreationIntent(owner);
  const view = renderHook(() => useOrderCreation(owner));
  await waitFor(() => expect(view.result.current.checking).toBe(false));
  const retired = view.result.current.recover;
  storeTokens({ access_token: "new-account", refresh_token: "new-refresh" });
  await act(async () => retired());
  expect(api.get).not.toHaveBeenCalled();
  expect(creationRaw(owner)).toBe(saved.raw);
});
it("does not remove the previous account reminder from a retired session action", async () => {
  const saved = saveReceiptedCreationIntent(owner);
  const view = renderHook(() => useOrderCreation(owner));
  await waitFor(() => expect(view.result.current.checking).toBe(false));
  const retired = view.result.current.forget;
  storeTokens({ access_token: "new-account", refresh_token: "new-refresh" });
  expect(retired()).toBe(false);
  expect(creationRaw(owner)).toBe(saved.raw);
});
