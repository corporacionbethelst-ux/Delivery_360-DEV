import { assertNoCancellationReminder, beginCancellationReminder, cancellationSnapshot, clearCancellationReminder, readCancellationReminder } from "@/lib/order-cancellation-reminder";

const owner = "manager-317", order = "order-317";
const key = (account = owner, id = order) => `delivery360:order-cancel:v1:${encodeURIComponent(account)}:${encodeURIComponent(id)}`;
beforeEach(() => sessionStorage.clear());
afterEach(() => jest.restoreAllMocks());

it("persists only a nonce and version, scopes account/order, and never overwrites an unresolved attempt", () => {
  const raw = beginCancellationReminder(owner, order);
  expect(JSON.parse(raw)).toEqual({ version: 1, nonce: expect.stringMatching(/^[0-9a-f]{32}$/) });
  expect(readCancellationReminder(owner, order)).toEqual({ orderId: order, raw, valid: true });
  expect(cancellationSnapshot("another-manager").entries).toEqual([]);
  expect(() => assertNoCancellationReminder(owner, order)).toThrow();
  expect(() => beginCancellationReminder(owner, order)).toThrow();
  expect(sessionStorage.getItem(key())).toBe(raw);
  expect(() => assertNoCancellationReminder(owner, "another-order")).not.toThrow();
});
it.each(["{", "null", "[]", JSON.stringify({ version: 2, nonce: "a".repeat(32) }), JSON.stringify({ version: 1, nonce: "x".repeat(32) }), JSON.stringify({ version: 1, nonce: "a".repeat(32), reason: "private" })])("preserves malformed evidence and blocks that order: %s", raw => {
  sessionStorage.setItem(key(), raw);
  expect(cancellationSnapshot(owner)).toMatchObject({ ready: true, error: null, entries: [{ orderId: order, valid: false }] });
  expect(() => assertNoCancellationReminder(owner, order)).toThrow();
  expect(sessionStorage.getItem(key())).toBe(raw);
});
it("refuses to remove a newer reminder using an older read, including when the prior read found none", () => {
  const first = beginCancellationReminder(owner, order);
  sessionStorage.removeItem(key());
  const next = beginCancellationReminder(owner, order);
  expect(() => clearCancellationReminder(owner, order, first)).toThrow();
  expect(() => clearCancellationReminder(owner, order, null)).toThrow();
  expect(sessionStorage.getItem(key())).toBe(next);
  clearCancellationReminder(owner, order, next);
  expect(readCancellationReminder(owner, order)).toBeNull();
});
it.each(["getItem", "setItem", "removeItem"] as const)("fails closed on storage %s failure without replacing evidence", method => {
  const raw = beginCancellationReminder(owner, order);
  jest.spyOn(Storage.prototype, method).mockImplementation(() => { throw Error("private browser error"); });
  if (method === "getItem") {
    expect(cancellationSnapshot(owner).error).toBeTruthy();
    expect(() => assertNoCancellationReminder(owner, order)).toThrow();
  } else if (method === "setItem") expect(() => beginCancellationReminder(owner, "new-order")).toThrow();
  else expect(() => clearCancellationReminder(owner, order, raw)).toThrow();
  jest.restoreAllMocks();
  expect(sessionStorage.getItem(key())).toBe(raw);
});
it("does not issue an attempt when storage claims to save but does not retain the marker", () => {
  jest.spyOn(Storage.prototype, "setItem").mockImplementation(() => {});
  expect(() => beginCancellationReminder(owner, order)).toThrow();
});
it("preserves an unknown scoped key and refuses new commands while its scope cannot be read", () => {
  sessionStorage.setItem(key(owner, order).replace(order, "%"), "keep");
  expect(cancellationSnapshot(owner).error).toBeTruthy();
  expect(() => assertNoCancellationReminder(owner, "other")).toThrow();
  expect(sessionStorage.length).toBe(1);
});
it("bounds the visible reminders and fails closed without deleting overflow", () => {
  for (let i = 0; i < 101; i++) sessionStorage.setItem(key(owner, "o-" + i), "{");
  expect(cancellationSnapshot(owner).entries).toHaveLength(100);
  expect(cancellationSnapshot(owner).error).toBeTruthy();
  expect(sessionStorage.length).toBe(101);
});
it.each(["", " ", "\\u0000", "x".repeat(201)])("rejects an invalid account before creating evidence", value => {
  expect(() => beginCancellationReminder(value === "\\u0000" ? "\u0000" : value, order)).toThrow();
  expect(sessionStorage.length).toBe(0);
});
