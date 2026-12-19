import { readVehicleOutcome } from "@/lib/vehicle-outcome";
const id = "123e4567-e89b-42d3-a456-426614174000";
const row = { id, status: "BAJA", edit_revision: "b".repeat(64) };
it.each(["ACTIVO", "MANTENIMIENTO", "BAJA"])(
  "accepts identified point state %s without attributing a command",
  (status) => {
    expect(readVehicleOutcome({ ...row, status }, id)).toBe(status);
  },
);
it.each([
  null,
  [],
  { ...row, id: "other" },
  { ...row, id: undefined },
  { ...row, status: true },
  { ...row, status: ["BAJA"] },
  { ...row, status: "UNKNOWN" },
  { ...row, edit_revision: null },
  { ...row, edit_revision: "B".repeat(64) },
  { ...row, edit_revision: "short" },
])("rejects malformed or unrelated evidence %#", (value) => {
  expect(() => readVehicleOutcome(value, id)).toThrow();
});
