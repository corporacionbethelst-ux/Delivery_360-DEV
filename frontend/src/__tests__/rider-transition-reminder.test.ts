import { checkedRiderDelivery, clearRiderTransition, reserveRiderTransition, riderTransitionSnapshot, riderTransitionStorageKey, verifiedRiderTransition } from "@/lib/rider-transition-reminder";
beforeEach(() => sessionStorage.clear());
afterEach(() => jest.restoreAllMocks());
it("stores only bounded identities, target and a local comparison nonce without overwriting", () => {
  const raw = reserveRiderTransition("account", "order", "delivery", "COMPLETADA");
  const parsed = JSON.parse(raw);
  expect(Object.keys(parsed).sort()).toEqual(["delivery", "key", "order", "owner", "target", "version"]);
  expect(parsed.key).toMatch(/^[a-f0-9]{32}$/);
  expect(() => reserveRiderTransition("account", "order", "other", "FALLIDA")).toThrow();
  expect(riderTransitionSnapshot("account", "order").raw).toBe(raw);
  expect(riderTransitionSnapshot("another", "order").raw).toBeNull();
  expect(riderTransitionSnapshot("account", "another").raw).toBeNull();
});
it("compares exact bytes before retiring and refuses a changed marker or a newly introduced one", () => {
  const raw = reserveRiderTransition("a", "o", "d", "EN_ROUTE"), key = riderTransitionStorageKey("a", "o");
  sessionStorage.setItem(key, raw + " ");
  expect(() => clearRiderTransition("a", "o", raw)).toThrow();
  expect(() => clearRiderTransition("a", "o", null)).toThrow();
  expect(sessionStorage.getItem(key)).toBe(raw + " ");
  clearRiderTransition("a", "o", raw + " ");
  expect(sessionStorage.getItem(key)).toBeNull();
});
it.each(["", "bad\u0000id", "x".repeat(201)])("rejects invalid scope identities without creating a marker %j", bad => {
  expect(() => riderTransitionStorageKey(bad, "o")).toThrow();
  expect(() => reserveRiderTransition("a", "o", bad, "COMPLETADA")).toThrow();
  expect(sessionStorage.length).toBe(0);
});
it.each(["INICIADA", "COMPLETADA_BAD", "", "CANCELADA"])("does not reserve unsupported write targets %j", status => {
  expect(() => reserveRiderTransition("a", "o", "d", status)).toThrow();
  expect(sessionStorage.length).toBe(0);
});
it.each(["not-json", "null", "[]", "x".repeat(4097), '{"version":1,"otp_code":"do-not-render"}'])("preserves malformed bytes and fences new writes", raw => {
  sessionStorage.setItem(riderTransitionStorageKey("a", "o"), raw);
  expect(riderTransitionSnapshot("a", "o")).toMatchObject({ ready: true, raw, intent: null, invalid: true });
  expect(() => reserveRiderTransition("a", "o", "d", "COMPLETADA")).toThrow();
});
it("keeps canonical scope encoding distinct", () => {
  expect(riderTransitionStorageKey("a:b", "c")).not.toBe(riderTransitionStorageKey("a", "b:c"));
  expect(riderTransitionStorageKey("a", "o/%")).toContain("o%2F%25");
});
it("fails closed on storage uncertainty and never overwrites the existing value", () => {
  const get = jest.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw Error("private"); });
  expect(riderTransitionSnapshot("a", "o").ready).toBe(false);
  expect(() => reserveRiderTransition("a", "o", "d", "COMPLETADA")).toThrow();
  get.mockRestore();
});
it.each(["EN_PICKUP", "EN_ROUTE", "EN_DESTINO", "COMPLETADA", "FALLIDA"])("accepts only the exact acknowledgement identities and requested %s state", status => {
  expect(verifiedRiderTransition({ id: "d", order_id: "o", status }, "d", "o", status)).toBe(true);
  expect(verifiedRiderTransition({ id: "foreign", order_id: "o", status }, "d", "o", status)).toBe(false);
  expect(verifiedRiderTransition({ id: "d", order_id: "foreign", status }, "d", "o", status)).toBe(false);
  expect(verifiedRiderTransition({ id: "d", order_id: "o", status: "PENDIENTE" }, "d", "o", status)).toBe(false);
  expect(verifiedRiderTransition(null, "d", "o", status)).toBe(false);
});
it.each(["PENDIENTE", "INICIADA", "EN_PICKUP", "EN_ROUTE", "EN_DESTINO", "COMPLETADA", "FALLIDA", "CANCELADA"])("admits canonical read status %s without changing legacy transition rules", status => {
  expect(checkedRiderDelivery({ id: "d", order_id: "o", status }, "o")).toBe(true);
  expect(checkedRiderDelivery({ id: "d", order_id: "foreign", status }, "o")).toBe(false);
});
it.each([null, [], {}, { id: "", order_id: "o", status: "EN_ROUTE" }, { id: "d", order_id: "o", status: "UNKNOWN" }])("rejects incomplete read identities %j", value => {
  expect(checkedRiderDelivery(value, "o")).toBe(false);
});

it.each(["ENTREGADO", "FALLIDO", "CANCELADO"])("preserves a historical terminal %s read without accepting it as a canonical write acknowledgement", status => {
  expect(checkedRiderDelivery({ id: "d", order_id: "o", status }, "o")).toBe(true);
  expect(verifiedRiderTransition({ id: "d", order_id: "o", status }, "d", "o", "COMPLETADA")).toBe(false);
});
