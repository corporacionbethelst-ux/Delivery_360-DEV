import { api } from "@/lib/api";
import {
  applyVehicleChange,
  lookupVehicleChange,
} from "@/services/vehicle-change.service";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
const actor = "11111111-1111-4111-8111-111111111111",
  vehicle = "33333333-3333-4333-8333-333333333333",
  key = "22222222-2222-4222-8222-222222222222";
const before = {
  model: "Model",
  color: "Blue",
  year: 2026,
  insurance_expiry: null,
  notes: null,
};
const body = { expected_revision: "a".repeat(64), changes: { color: "Red" } };
const receipt = () => ({
  version: 1,
  actor_id: actor,
  vehicle_id: vehicle,
  request_key: key,
  created_at: "2026-12-24T00:00:00Z",
  current_state_verified: false,
  original: {
    ...body,
    result_revision: "b".repeat(64),
    before,
    after: { ...before, color: "Red" },
  },
});
beforeEach(() => jest.resetAllMocks());
it("binds sparse submission to a required key and verifies the exact acknowledgement", async () => {
  jest.mocked(api.post).mockResolvedValueOnce(receipt() as never);
  expect(await applyVehicleChange(actor, vehicle, key, body)).toEqual(
    receipt(),
  );
  expect(api.post).toHaveBeenCalledWith(
    "/vehicles/" + vehicle + "/changes",
    body,
    { headers: { "Idempotency-Key": key } },
  );
  expect(api.get).not.toHaveBeenCalled();
});
it("lookup is GET only and cannot replay an edit", async () => {
  jest.mocked(api.get).mockResolvedValueOnce(receipt() as never);
  const signal = new AbortController().signal;
  expect(await lookupVehicleChange(actor, vehicle, key, signal)).toEqual(
    receipt(),
  );
  expect(api.get).toHaveBeenCalledWith("/vehicles/changes/" + key, { signal });
  expect(api.post).not.toHaveBeenCalled();
});
it("rejects mismatched returned intent despite a successful HTTP response", async () => {
  jest
    .mocked(api.post)
    .mockResolvedValueOnce({ ...receipt(), request_key: vehicle } as never);
  await expect(applyVehicleChange(actor, vehicle, key, body)).rejects.toThrow();
});
it("rejects malformed identity or intent before HTTP", async () => {
  await expect(
    applyVehicleChange(actor, vehicle, "bad", body),
  ).rejects.toThrow();
  await expect(
    applyVehicleChange(actor, vehicle, key, {
      ...body,
      changes: { color: " Red " },
    }),
  ).rejects.toThrow();
  expect(api.post).not.toHaveBeenCalled();
});
