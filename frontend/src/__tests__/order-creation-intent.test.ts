import {
  clearCreationIntent,
  creationRaw,
  readCreationIntent,
  saveCreationIntent,
  creationRejected,
  creationRejectionMessage,
} from "@/lib/order-creation-intent";
const owner = "manager144";
const nonce = "00000000-0000-4000-8000-000000000144";
beforeEach(() => {
  sessionStorage.clear();
  Object.defineProperty(global.crypto, "randomUUID", {
    configurable: true,
    value: () => nonce,
  });
});
afterEach(() => {
  jest.restoreAllMocks();
  sessionStorage.clear();
});
it("stores only an account-bound reminder before a write, never order data or credentials", () => {
  const raw = saveCreationIntent(owner);
  expect(JSON.parse(raw)).toEqual({ version: 1, owner, nonce });
  expect(readCreationIntent(owner).raw).toBe(raw);
  expect(readCreationIntent("another-manager").raw).toBeNull();
  expect(() => saveCreationIntent(owner)).toThrow();
  clearCreationIntent(owner, raw);
  expect(creationRaw(owner)).toBeNull();
});
it("cannot clear a reminder changed by another component", () => {
  const raw = saveCreationIntent(owner);
  const key = sessionStorage.key(0)!;
  sessionStorage.setItem(
    key,
    raw.replace(nonce, "00000000-0000-4000-8000-000000000145"),
  );
  expect(() => clearCreationIntent(owner, raw)).toThrow();
  expect(creationRaw(owner)).not.toBeNull();
});
it.each([
  "bad",
  "null",
  "[]",
  "{}",
  JSON.stringify({ version: 1, owner: "other", nonce }),
  JSON.stringify({ version: 2, owner, nonce }),
  JSON.stringify({ version: 1, owner, nonce: "bad" }),
  JSON.stringify({ version: 1, owner, nonce, customer_name: "private" }),
  "a".repeat(1025),
])("fails closed on tampered or unsupported reminders (%s)", (raw) => {
  saveCreationIntent(owner);
  sessionStorage.setItem(sessionStorage.key(0)!, raw);
  expect(() => readCreationIntent(owner)).toThrow();
  expect(() => saveCreationIntent(owner)).toThrow();
});
it("requires storage readback and never falls back to an untracked request", () => {
  const set = jest
    .spyOn(Storage.prototype, "setItem")
    .mockImplementation(() => {});
  expect(() => saveCreationIntent(owner)).toThrow();
  set.mockRestore();
  jest.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw Error("private storage failure");
  });
  expect(() => saveCreationIntent(owner)).toThrow();
});
it.each([400, 401, 403, 409, 422, 429])(
  "recognizes explicit precommit rejection %s without its raw body",
  (status) => {
    const error = { response: { status, data: { detail: "SELECT password" } } };
    expect(creationRejected(error)).toBe(true);
    expect(creationRejectionMessage(error)).not.toMatch(/password|SELECT/);
  },
);
it.each([408, 499, 500, 502, 503, 504, undefined, "422"])(
  "keeps ambiguous responses pending (%s)",
  (status) => expect(creationRejected({ response: { status } })).toBe(false),
);
