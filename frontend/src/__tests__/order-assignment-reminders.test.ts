import { assignmentReminders, assertNoAssignmentIntent, assignmentRaw, saveAssignmentIntent } from "@/lib/manager-order-assignment";

const owner = "staff-318";
const key = (account: string, order: string) => `delivery360-manager-assignment-v1:${encodeURIComponent(account)}:${encodeURIComponent(order)}`;
const save = (order = "o") => saveAssignmentIntent({ version: 1, owner, order, key: "existing-key", mode: "manual", rider: "r" });
beforeEach(() => sessionStorage.clear());
afterEach(() => jest.restoreAllMocks());

it("discovers the existing detail-flow reminder without introducing a second record or exposing its rider", () => {
  const raw = save();
  expect(assignmentReminders(owner)).toEqual({ ready: true, error: null, entries: [{ orderId: "o", valid: true }] });
  expect(Object.keys(assignmentReminders(owner).entries[0]).sort()).toEqual(["orderId", "valid"]);
  expect(() => assertNoAssignmentIntent(owner, "o")).toThrow();
  expect(() => assertNoAssignmentIntent(owner, "other")).not.toThrow();
  expect(sessionStorage.length).toBe(1);
  expect(assignmentRaw(owner, "o")).toBe(raw);
});
it("isolates accounts, including delimiter characters in their identifiers", () => {
  save(); sessionStorage.setItem(key("staff:318", "o"), "malformed");
  expect(assignmentReminders("someone-else").entries).toEqual([]);
  expect(assignmentReminders(owner).entries).toEqual([{ orderId: "o", valid: true }]);
  expect(assignmentReminders("staff:318").entries).toEqual([{ orderId: "o", valid: false }]);
});
it.each(["{", "null", "{}", JSON.stringify({ version: 1, owner: "foreign", order: "o" }), "x".repeat(4097)])("keeps malformed evidence visible and blocks its order: %s", raw => {
  sessionStorage.setItem(key(owner, "o"), raw);
  expect(assignmentReminders(owner).entries).toEqual([{ orderId: "o", valid: false }]);
  expect(() => assertNoAssignmentIntent(owner, "o")).toThrow();
  expect(sessionStorage.getItem(key(owner, "o"))).toBe(raw);
});
it.each(["%", "%2f", ""])("preserves an unidentifiable scoped key and blocks new commands: %s", suffix => {
  sessionStorage.setItem(key(owner, "") + suffix, "keep");
  expect(assignmentReminders(owner).error).toBeTruthy();
  expect(() => assertNoAssignmentIntent(owner, "other")).toThrow();
  expect(sessionStorage.length).toBe(1);
});
it("bounds the visible list while preserving all overflow records and blocking new commands", () => {
  for (let i = 0; i < 101; i++) sessionStorage.setItem(key(owner, "o-" + i), "{");
  expect(assignmentReminders(owner).entries).toHaveLength(100);
  expect(assignmentReminders(owner).error).toBeTruthy();
  expect(() => assertNoAssignmentIntent(owner, "other")).toThrow();
  expect(sessionStorage.length).toBe(101);
});
it("fails closed if storage cannot enumerate or read the known key", () => {
  const raw = save();
  jest.spyOn(Storage.prototype, "key").mockImplementation(() => { throw Error("private"); });
  expect(assignmentReminders(owner)).toMatchObject({ ready: false, entries: [], error: expect.any(String) });
  expect(() => assertNoAssignmentIntent(owner, "o")).toThrow();
  jest.restoreAllMocks();
  expect(assignmentRaw(owner, "o")).toBe(raw);
  jest.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw Error("private"); });
  expect(assignmentReminders(owner).entries).toEqual([{ orderId: "o", valid: false }]);
  expect(() => assertNoAssignmentIntent(owner, "o")).toThrow();
});
it("does not treat an account-less read as permission to dispatch", () => {
  expect(assignmentReminders(null)).toEqual({ ready: false, entries: [], error: null });
  expect(() => assertNoAssignmentIntent(undefined, "o")).toThrow();
});
