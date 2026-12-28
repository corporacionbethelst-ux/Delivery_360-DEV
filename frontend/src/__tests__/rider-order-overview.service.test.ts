import { readRiderOrderOverview, validateRiderOrderOverview } from "@/services/rider-order-overview.service";
import { api } from "@/lib/api";
import { priceOrder } from "@/lib/order-pricing";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn() } }));
const RID = "00000000-0000-4000-a000-000000000309";
const order = { id: "oldest", status: "EN_RUTA", assigned_rider_id: RID, rider_id: RID, currency: "USD", items: [], pricing: { ...priceOrder([],"0"), revision: 1 }, subtotal: 0, delivery_fee: 0, total: 0 };
const base = () => ({ schema: 1, scope: "own_operational_orders", owner_rider_id: RID, active_count: 235, delivered_today_count: 4, next_order: order, timezone: "America/Caracas", period_start: "2026-10-29T04:00:00Z", period_end: "2026-10-30T03:30:00.123456Z", generated_at: "2026-10-30T03:30:00.123456Z" });
beforeEach(() => { jest.resetAllMocks(); clearStoredTokens(); storeTokens({ access_token: "overview-test", refresh_token: "refresh-test" }); });
afterEach(clearStoredTokens);
test("makes one owner-derived read without filters and preserves complete counts and exact zero", async () => {
  jest.mocked(api.get).mockResolvedValue(base());
  const data = await readRiderOrderOverview();
  expect(api.get).toHaveBeenCalledWith("/orders/my/overview");
  expect(data.active_count).toBe(235);
  expect(data.next_order?.pricing?.total).toBe("0.00");
});
test("distinguishes confirmed empty queue from a missing preview", () => {
  expect(validateRiderOrderOverview({ ...base(), active_count: 0, next_order: null }).active_count).toBe(0);
  expect(() => validateRiderOrderOverview({ ...base(), next_order: null })).toThrow();
  expect(() => validateRiderOrderOverview({ ...base(), active_count: 0 })).toThrow();
});
test.each([-1, 1.5, "1", Number.NaN, Number.MAX_SAFE_INTEGER+1])("rejects unsafe counts: %s", (active_count) => {
  expect(() => validateRiderOrderOverview({ ...base(), active_count })).toThrow();
});
test.each([
  { schema: 2 }, { scope: "all_orders" }, { owner_rider_id: "missing" }, { timezone: "Invalid/Zone" },
  { period_start: "2026-02-30T00:00:00Z" }, { generated_at: "2026-10-30T03:30:01Z" },
  { period_start: "2026-10-30T04:00:00Z" }, { period_start: "2026-10-30T03:30:00.123457Z" },
  { period_start: "2026-10-25T00:00:00Z" },
])("rejects incoherent metadata: %j", (extra) => {
  expect(() => validateRiderOrderOverview({ ...base(), ...extra })).toThrow();
});
test("rejects another owner or a terminal order in the active preview", () => {
  expect(() => validateRiderOrderOverview({ ...base(), next_order: { ...order, assigned_rider_id: "other", rider_id: "other" } })).toThrow();
  expect(() => validateRiderOrderOverview({ ...base(), next_order: { ...order, status: "ENTREGADO" } })).toThrow();
});
test("allows an empty interval at midnight", () => {
  const stamp = "2026-10-30T04:00:00Z";
  expect(validateRiderOrderOverview({ ...base(), period_start: stamp, period_end: stamp, generated_at: stamp })).toBeDefined();
});
test("retires a response from the previous credentials", async () => {
  let finish!: (value: unknown) => void;
  jest.mocked(api.get).mockReturnValue(new Promise(resolve => { finish = resolve; }));
  const work = readRiderOrderOverview();
  storeTokens({ access_token: "another", refresh_token: "another-refresh" });
  finish(base());
  await expect(work).rejects.toThrow();
});
