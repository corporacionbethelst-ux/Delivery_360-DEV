import {
  readVehicleChangeReceipt as read,
  readAdministrativePatch,
  changeKeyStorage,
  pendingVehicleChange,
  reserveVehicleChange,
  retireVehicleChange,
  retireReviewedVehicleChange,
} from "@/lib/vehicle-change-receipt";
const actor = "11111111-1111-4111-8111-111111111111",
  key = "22222222-2222-4222-8222-222222222222",
  vehicle = "33333333-3333-4333-8333-333333333333";
const before = {
  model: "Model",
  color: "Blue",
  year: 2026,
  insurance_expiry: null,
  notes: "Before",
};
const receipt = () => ({
  version: 1 as const,
  actor_id: actor,
  request_key: key,
  vehicle_id: vehicle,
  created_at: "2026-12-24T00:00:00.123456Z",
  current_state_verified: false as const,
  original: {
    expected_revision: "a".repeat(64),
    result_revision: "b".repeat(64),
    changes: { color: "Red" },
    before: { ...before },
    after: { ...before, color: "Red" },
  },
});
beforeEach(() => {
  sessionStorage.clear();
  Object.defineProperty(crypto, "randomUUID", {
    configurable: true,
    value: () => key,
  });
});
afterEach(() => sessionStorage.clear());
it("binds original sparse intent and before/after to actor,key,vehicle without claiming current state", () =>
  expect(
    read(receipt(), actor, key, vehicle, {
      expected_revision: "a".repeat(64),
      changes: { color: "Red" },
    }),
  ).toEqual(receipt()));
it.each([
  "actor",
  "key",
  "vehicle",
  "extra",
  "current",
  "date",
  "revision",
  "shape",
  "after",
  "changes",
])("rejects contradictory or malformed %s", (field) => {
  const r: any = receipt();
  if (field === "actor") r.actor_id = vehicle;
  if (field === "key") r.request_key = vehicle;
  if (field === "vehicle") r.vehicle_id = key;
  if (field === "extra") r.token = "private";
  if (field === "current") r.current_state_verified = true;
  if (field === "date") r.created_at = "2026-02-30T00:00:00Z";
  if (field === "revision") r.original.result_revision = "X";
  if (field === "shape") r.original.before.secret = "private";
  if (field === "after") r.original.after.year = 2025;
  if (field === "changes") r.original.changes.status = "BAJA";
  expect(() => read(r, actor, key, vehicle)).toThrow();
});
it.each([
  {},
  { model: null },
  { year: 2026.5 },
  { year: true },
  { year: 1800 },
  { insurance_expiry: "2026-02-30" },
  { notes: "x".repeat(5001) },
  { color: " Blue " },
  { plate: "OTHER" },
])("rejects invalid administrative selections", (value) =>
  expect(() => readAdministrativePatch(value)).toThrow(),
);
it("keeps explicit null distinct from an absent field", () => {
  expect(readAdministrativePatch({ notes: null })).toEqual({ notes: null });
  expect(() =>
    read(receipt(), actor, key, vehicle, {
      expected_revision: "a".repeat(64),
      changes: { color: "Red", notes: null },
    }),
  ).toThrow();
});
it("reserves and verifies a minimal key before a caller can send", () => {
  const k = reserveVehicleChange(actor, vehicle, "a".repeat(64));
  expect(pendingVehicleChange(actor, vehicle)).toEqual(k);
  expect(Object.keys(k).sort()).toEqual([
    "actor_id",
    "expected_revision",
    "request_key",
    "schema",
    "vehicle_id",
    "version",
  ]);
  expect(JSON.stringify(k)).not.toContain("Before");
  expect(() => reserveVehicleChange(actor, vehicle, "a".repeat(64))).toThrow();
});
it("separates accounts and vehicles", () => {
  reserveVehicleChange(actor, vehicle, "a".repeat(64));
  expect(pendingVehicleChange(key, vehicle)).toBeNull();
  expect(pendingVehicleChange(actor, key)).toBeNull();
});
it("does not silently overwrite damaged or foreign pending keys", () => {
  const slot = changeKeyStorage(actor, vehicle);
  sessionStorage.setItem(slot, "private-broken");
  expect(() => pendingVehicleChange(actor, vehicle)).toThrow();
  expect(() => reserveVehicleChange(actor, vehicle, "a".repeat(64))).toThrow();
  expect(sessionStorage.getItem(slot)).toBe("private-broken");
});
it("only retires the matching original after verification", () => {
  reserveVehicleChange(actor, vehicle, "a".repeat(64));
  const wrong = receipt();
  wrong.request_key = vehicle;
  expect(() => retireVehicleChange(wrong)).toThrow();
  expect(pendingVehicleChange(actor, vehicle)).not.toBeNull();
  retireVehicleChange(receipt());
  expect(pendingVehicleChange(actor, vehicle)).toBeNull();
});
it("manual archival requires review and an unchanged complete key", () => {
  const k = reserveVehicleChange(actor, vehicle, "a".repeat(64));
  expect(() => retireReviewedVehicleChange(k, false)).toThrow();
  expect(() =>
    retireReviewedVehicleChange(
      { ...k, expected_revision: "b".repeat(64) },
      true,
    ),
  ).toThrow();
  expect(pendingVehicleChange(actor, vehicle)).toEqual(k);
  retireReviewedVehicleChange(k, true);
  expect(pendingVehicleChange(actor, vehicle)).toBeNull();
});
it("does not report a reservation when storage loses the write", () => {
  const spy = jest
    .spyOn(Storage.prototype, "setItem")
    .mockImplementationOnce(() => {});
  expect(() => reserveVehicleChange(actor, vehicle, "a".repeat(64))).toThrow();
  spy.mockRestore();
});
