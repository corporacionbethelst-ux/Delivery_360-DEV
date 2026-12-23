import { saveCreationLookupCopy as save, loadCreationLookupCopy as load, removeVerifiedCreationLookupCopy as remove, removeReviewedCreationLookupCopy as retire } from "@/lib/order-creation-local-copy";
const owner = "11111111-1111-4111-8111-111111111111", key = "abcdefab-cdef-4abc-8abc-abcdefabcdef", other = "22222222-2222-4222-8222-222222222222";
const raw = JSON.stringify({ format: "delivery360.order-creation-lookup", version: 1, actor_id: owner, request_key: key });
const receipt = { version: 1, actor_id: owner, request_key: key, order_id: other, created_at: "2026-12-22T00:00:00Z", pricing: { version: 1, revision: 1, currency: "USD", subtotal: "0.30", delivery_fee: "0.20", total: "0.50" } };
const original = Object.getOwnPropertyDescriptor(window, "indexedDB");
const guard = jest.fn(), open = jest.fn();
let request: any, tx: any, read: any, store: any, db: any;
beforeEach(() => {
  jest.resetAllMocks(); request = {}; read = {};
  store = { get: jest.fn(() => read), add: jest.fn(), delete: jest.fn() };
  tx = { objectStore: jest.fn(() => store), abort: jest.fn(() => tx.onabort?.()) };
  db = { transaction: jest.fn(() => tx), close: jest.fn() };
  open.mockReturnValue(request); Object.defineProperty(window, "indexedDB", { configurable: true, value: { open } });
});
afterEach(() => { jest.useRealTimers(); if (original) Object.defineProperty(window, "indexedDB", original); else Reflect.deleteProperty(window, "indexedDB"); });
const opened = (value?: unknown) => { request.result = db; request.onsuccess(); read.result = value; read.onsuccess(); };
it("commits only a minimal actor-owned key and never touches tab reminders", async () => {
  const before = sessionStorage.length; const result = save(owner, key, guard); expect(store.add).not.toHaveBeenCalled();
  opened(); expect(db.transaction).toHaveBeenCalledWith("keys", "readwrite"); expect(store.add).toHaveBeenCalledTimes(1);
  const [stored, actor] = store.add.mock.calls[0]; expect(actor).toBe(owner); expect(JSON.parse(stored)).toEqual(JSON.parse(raw));
  expect(guard).toHaveBeenCalledTimes(3); tx.oncomplete(); await expect(result).resolves.toBeUndefined(); expect(db.close).toHaveBeenCalledTimes(1); expect(sessionStorage.length).toBe(before);
});
it.each([raw, "invalid private value", "", null, 42])("never overwrites any occupied slot: %s", async occupied => {
  const result = expect(save(owner, key, guard)).rejects.toThrow("Copia de clave no disponible"); opened(occupied); await result;
  expect(store.add).not.toHaveBeenCalled(); expect(store.delete).not.toHaveBeenCalled(); expect(tx.abort).toHaveBeenCalledTimes(1);
});
it("reads only on explicit request and returns the normalized key", async () => {
  const result = load(owner, guard); opened(raw.replace(key, key.toUpperCase())); expect(db.transaction).toHaveBeenCalledWith("keys", "readonly");
  tx.oncomplete(); await expect(result).resolves.toBe(key); expect(store.add).not.toHaveBeenCalled(); expect(store.delete).not.toHaveBeenCalled();
});
it("reports absence without manufacturing a key", async () => { const result = load(owner, guard); opened(); tx.oncomplete(); await expect(result).resolves.toBeNull(); });
it.each([null, {}, 42, "null", "[]", "{broken", raw.replace(owner, other), raw.replace("lookup", "receipt"), JSON.stringify({ ...JSON.parse(raw), token: "private" }), "x".repeat(4097)])("rejects an unreadable or foreign copy without changing it: %s", async value => {
  const result = expect(load(owner, guard)).rejects.toThrow("Copia de clave no disponible"); opened(value); await result; expect(store.add).not.toHaveBeenCalled(); expect(store.delete).not.toHaveBeenCalled();
});
it("removes only the copy matching an exact complete receipt", async () => {
  const result = remove(owner, key, receipt, guard); opened(raw); expect(store.delete).toHaveBeenCalledWith(owner); tx.oncomplete(); await expect(result).resolves.toBe(true);
});
it("does not delete another creation even with a valid receipt", async () => {
  const result = expect(remove(owner, key, receipt, guard)).rejects.toThrow("Copia de clave no disponible"); opened(raw.replace(key, other)); await result; expect(store.delete).not.toHaveBeenCalled();
});
it("keeps damaged copies on a removal request", async () => {
  const result = expect(remove(owner, key, receipt, guard)).rejects.toThrow("Copia de clave no disponible"); opened("private-invalid"); await result; expect(store.delete).not.toHaveBeenCalled();
});
it("reports an already absent copy without deleting anything", async () => { const result = remove(owner, key, receipt, guard); opened(); tx.oncomplete(); await expect(result).resolves.toBe(false); expect(store.delete).not.toHaveBeenCalled(); });
it.each([null, {}, { ...receipt, actor_id: other }, { ...receipt, request_key: other }, { ...receipt, pricing: { ...receipt.pricing, total: "0.60" } }, { ...receipt, pricing: { ...receipt.pricing, revision: 2 } }, { ...receipt, token: "private" }])("rejects removal before opening IndexedDB without exact evidence", value => {
  expect(() => remove(owner, key, value, guard)).toThrow(); expect(open).not.toHaveBeenCalled();
});
it.each(["", "invalid", "x".repeat(4097)])("rejects invalid identities before opening storage", value => {
  expect(() => save(value, key, guard)).toThrow(); expect(() => save(owner, value, guard)).toThrow(); expect(() => load(value, guard)).toThrow(); expect(open).not.toHaveBeenCalled();
});
it.each([1, 2, 3])("checks the session at boundary %s before a write", async boundary => {
  let calls = 0; guard.mockImplementation(() => { if (++calls === boundary) throw Error("private-session"); });
  const result = expect(save(owner, key, guard)).rejects.toThrow("Copia de clave no disponible");
  if (boundary > 1) { request.result = db; request.onsuccess(); }
  if (boundary > 2) { read.result = undefined; read.onsuccess(); }
  await result; expect(store.add).not.toHaveBeenCalled();
});
it("does not acknowledge a write until its transaction commits", async () => {
  let acknowledged = false; const result = save(owner, key, guard).then(() => { acknowledged = true; }); opened(); await Promise.resolve(); expect(acknowledged).toBe(false); tx.oncomplete(); await result; expect(acknowledged).toBe(true);
});
it.each(["abort", "error"])("rejects transaction %s without reporting success", async event => {
  const result = expect(load(owner, guard)).rejects.toThrow("Copia de clave no disponible"); opened(raw); tx[event === "abort" ? "onabort" : "onerror"](); await result; expect(db.close).toHaveBeenCalledTimes(1);
});
it("handles a missing IndexedDB privately", async () => {
  open.mockImplementation(() => { throw Error("private-quota-token"); }); await expect(load(owner, guard)).rejects.toThrow("Copia de clave no disponible");
});
it.each(["onblocked", "onerror"])("handles open %s and closes a late connection", async event => {
  const result = expect(load(owner, guard)).rejects.toThrow("Copia de clave no disponible"); request[event](); await result; request.result = db; request.onsuccess(); expect(db.close).toHaveBeenCalledTimes(1); expect(db.transaction).not.toHaveBeenCalled();
});
it("bounds stalled storage and closes its late result", async () => {
  jest.useFakeTimers(); const result = expect(load(owner, guard)).rejects.toThrow("Copia de clave no disponible"); jest.advanceTimersByTime(4000); await result;
  request.result = db; request.onsuccess(); expect(db.close).toHaveBeenCalledTimes(1); expect(db.transaction).not.toHaveBeenCalled();
});
it("aborts a timed out transaction", async () => {
  jest.useFakeTimers(); const result = expect(load(owner, guard)).rejects.toThrow("Copia de clave no disponible"); request.result = db; request.onsuccess(); jest.advanceTimersByTime(4000); await result; expect(tx.abort).toHaveBeenCalledTimes(1);
});

it.each([false, undefined, null, 1, "true"])("does not manually retire without explicit review: %s", reviewed => {
  expect(() => retire(owner, key, reviewed as boolean, guard)).toThrow(); expect(open).not.toHaveBeenCalled();
});
it("manually retires only the exact reviewed local reference", async () => {
  const result = retire(owner, key, true, guard); opened(raw); expect(store.delete).toHaveBeenCalledWith(owner); tx.oncomplete(); await expect(result).resolves.toBe(true);
});
it.each([raw.replace(key, other), "damaged-private"])("preserves a changed or damaged reference during reviewed retirement", async value => {
  const result = expect(retire(owner, key, true, guard)).rejects.toThrow("Copia de clave no disponible"); opened(value); await result; expect(store.delete).not.toHaveBeenCalled();
});
