import {
  makeVehicleCreationKey,
  readVehicleCreationKey,
  readVehicleCreationReceipt,
  vehicleCreationInput,
  pendingVehicleCreation,
  reserveVehicleCreation,
  retireVehicleCreation,
} from "@/lib/vehicle-creation-receipt";
const actor = "11111111-1111-4111-8111-111111111111",
  key = "22222222-2222-4222-8222-222222222222";
const original = {
  plate: "ABC123",
  type: "MOTO" as const,
  model: "Model",
  color: "Blue",
  year: 2026,
  insurance_expiry: null,
  notes: null,
};
const receipt = () => ({
  version: 1,
  actor_id: actor,
  request_key: key,
  vehicle_id: "33333333-3333-4333-8333-333333333333",
  created_at: "2026-12-24T00:00:00.123456Z",
  original: { ...original },
  current_state_verified: false,
});
afterEach(() => sessionStorage.clear());
test("original receipt matches actor/key/input and remains separate from mutable state", () => {
  expect(readVehicleCreationReceipt(receipt(), actor, key, original)).toEqual(
    receipt(),
  );
  expect(
    vehicleCreationInput({
      plate: "ABC123",
      type: "MOTO",
      model: "Model",
      color: "Blue",
      year: 2026,
    }),
  ).toEqual(original);
});
test.each(["actor", "key", "content", "extra", "state", "date"])(
  "rejects wrong %s",
  (mode) => {
    const r = receipt();
    if (mode === "actor") r.actor_id = key;
    if (mode === "key") r.request_key = actor;
    if (mode === "content") r.original.color = "Red";
    if (mode === "extra") Object.assign(r, { private: "x" });
    if (mode === "state") r.current_state_verified = true;
    if (mode === "date") r.created_at = "2026-02-31T00:00:00Z";
    expect(() => readVehicleCreationReceipt(r, actor, key, original)).toThrow();
  },
);
test("key file excludes payload and rejects a foreign actor", () => {
  const record = makeVehicleCreationKey(actor, key);
  expect(Object.keys(record)).toHaveLength(4);
  expect(() => readVehicleCreationKey(record, key)).toThrow();
  expect(JSON.stringify(record)).not.toContain("ABC123");
});
test("reserve precedes sending and cannot overwrite an existing key", () => {
  Object.defineProperty(crypto, "randomUUID", {
    configurable: true,
    value: () => key,
  });
  const record = reserveVehicleCreation(actor);
  expect(pendingVehicleCreation(actor)).toEqual(record);
  expect(() => reserveVehicleCreation(actor)).toThrow();
  retireVehicleCreation(readVehicleCreationReceipt(receipt(), actor, key));
  expect(pendingVehicleCreation(actor)).toBeNull();
});
test("corrupt local state blocks rather than replaces a key", () => {
  sessionStorage.setItem("delivery360.vehicle-creation.v1:" + actor, "broken");
  expect(() => reserveVehicleCreation(actor)).toThrow();
  expect(
    sessionStorage.getItem("delivery360.vehicle-creation.v1:" + actor),
  ).toBe("broken");
});
test("different pending key cannot be retired by an older receipt", () => {
  sessionStorage.setItem(
    "delivery360.vehicle-creation.v1:" + actor,
    JSON.stringify(makeVehicleCreationKey(actor, actor)),
  );
  expect(() =>
    retireVehicleCreation(readVehicleCreationReceipt(receipt(), actor, key)),
  ).toThrow();
  expect(pendingVehicleCreation(actor)?.request_key).toBe(actor);
});
