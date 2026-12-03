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
