import { checkedFinancialReminder, financialReminderKey, financialReminderSnapshot, reserveFinancialReminder, clearFinancialReminder, validateFinancialRequestReference, type FinancialRequestReminder } from "@/lib/financial-request-reminder";
import { actorId, nextId } from "../../test-utils/currency-fixtures";
import { orderId } from "../../test-utils/order-currency-fixtures";
import { reviewerId } from "../../test-utils/customer-collection-fixtures";

const intent = (extra: Partial<FinancialRequestReminder> = {}): FinancialRequestReminder => ({
  version: 1, owner: actorId, order: orderId, domain: "collections",
  kind: "collection_declare", key: nextId, target: null, action: null, revision: null, ...extra,
});
const reference = (i = intent()) => ({
  version: 1, scope: "manual_financial_request", bank_verified: false, kind: i.kind,
  request_key: i.key, actor_id: i.owner, order_id: i.order, record_id: nextId,
  collection_id: i.kind === "collection_declare" ? nextId : reviewerId,
  refund_id: i.domain === "refunds" ? nextId : null,
  action: i.action, revision: i.revision,
});
beforeEach(() => { sessionStorage.clear(); jest.restoreAllMocks(); });

it("stores identifiers only and preserves the exact warning across reload snapshots", () => {
  const raw = reserveFinancialReminder(intent());
  expect(JSON.parse(raw)).toEqual(intent());
  expect(Object.keys(JSON.parse(raw)).sort()).toEqual(["action","domain","key","kind","order","owner","revision","target","version"]);
  expect(financialReminderSnapshot(actorId, orderId, "collections")).toEqual({ ready: true, raw, intent: intent(), invalid: false });
  expect(reserveFinancialReminder(intent())).toBe(raw);
});
it("isolates accounts, orders and domains without erasing another warning", () => {
  const raw = reserveFinancialReminder(intent());
  for (const [owner, order, domain] of [[reviewerId,orderId,"collections"],[actorId,reviewerId,"collections"],[actorId,orderId,"refunds"]] as const)
    expect(financialReminderSnapshot(owner, order, domain).raw).toBeNull();
  expect(financialReminderSnapshot(actorId,orderId,"collections").raw).toBe(raw);
});
it("refuses another request while the same scoped warning exists", () => {
  reserveFinancialReminder(intent());
  expect(() => reserveFinancialReminder(intent({ key: reviewerId }))).toThrow(/otra solicitud/);
});
it.each(["{broken", JSON.stringify({ secret: "PRIVATE_REFERENCE" }), "x".repeat(2049)])("keeps malformed bodies opaque and unmodified", raw => {
  sessionStorage.setItem(financialReminderKey(actorId,orderId,"collections"),raw);
  expect(financialReminderSnapshot(actorId,orderId,"collections")).toEqual({ ready: true, raw, intent: null, invalid: true });
  expect(() => reserveFinancialReminder(intent())).toThrow();
  expect(sessionStorage.getItem(financialReminderKey(actorId,orderId,"collections"))).toBe(raw);
});
it("cannot retire changed bytes and never creates a replay payload", () => {
  const raw = reserveFinancialReminder(intent());
  sessionStorage.setItem(financialReminderKey(actorId,orderId,"collections"),raw+" ");
  expect(() => clearFinancialReminder(actorId,orderId,"collections",raw)).toThrow(/cambió/);
  expect(financialReminderSnapshot(actorId,orderId,"collections").raw).toBe(raw+" ");
});
it("reports unavailable storage and refuses writes before dispatch", () => {
  jest.spyOn(Storage.prototype,"getItem").mockImplementation(() => { throw Error("denied"); });
  expect(financialReminderSnapshot(actorId,orderId,"collections").ready).toBe(false);
  expect(() => reserveFinancialReminder(intent())).toThrow();
});
it.each([
  { owner: "not-an-owner" }, { key: "not-a-key" }, { target: nextId },
  { action: "APROBAR" }, { revision: 1 }, { domain: "refunds" }, { note: "PRIVATE" },
])("rejects contradictory or additional persisted fields %p", patch => {
  expect(() => checkedFinancialReminder({ ...intent(), ...patch }, actorId,orderId,"collections")).toThrow();
});
it.each([
  { actor_id: reviewerId }, { order_id: reviewerId }, { request_key: reviewerId },
  { kind: "collection_review" }, { bank_verified: true }, { refund_id: nextId },
  { record_id: reviewerId }, { revision: 0 },
])("rejects a reference from another identity or scope %p", patch => {
  expect(() => validateFinancialRequestReference({ ...reference(), ...patch },intent())).toThrow();
});
it("requires the original target and expected event revision even after later state changes", () => {
  const i = intent({ domain:"refunds",kind:"refund_event",target:nextId,action:"APROBAR",revision:2 });
  const ref = reference(i);
  expect(validateFinancialRequestReference(ref,i)).toEqual(ref);
  for (const patch of [{ revision:3 },{ action:"VERIFICAR_DEVOLUCION" },{ refund_id:reviewerId },{ revision:1.5 }])
    expect(() => validateFinancialRequestReference({ ...ref,...patch },i)).toThrow();
});
it("validates refund request origin and collection review targets without monetary inference", () => {
  const refund = intent({ domain:"refunds",kind:"refund_request",target:reviewerId });
  expect(validateFinancialRequestReference(reference(refund),refund).collection_id).toBe(reviewerId);
  const review = intent({ kind:"collection_review",target:reviewerId });
  expect(validateFinancialRequestReference(reference(review),review).record_id).toBe(nextId);
});
