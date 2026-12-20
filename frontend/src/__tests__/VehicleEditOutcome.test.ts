import {
  readVehicleEditRecord,
  readVehicleEditAcknowledgement,
  vehicleInsuranceDateLabel,
} from "@/lib/vehicle-edit-outcome";
const id = "123e4567-e89b-42d3-a456-426614174000";
const row = {
  id,
  plate: "TEST-195",
  type: "MOTO",
  model: "Modelo",
  color: "Azul",
  year: 2026,
  status: "ACTIVO",
  edit_revision: "a".repeat(64),
  notes: null,
  insurance_expiry: null,
};
it("accepts a complete editable record and returns a separate snapshot", () => {
  expect(readVehicleEditRecord(row, id)).toEqual(row);
  expect(readVehicleEditRecord(row, id)).not.toBe(row);
});
it.each([
  null,
  [],
  {},
  { ...row, id: "other" },
  { ...row, edit_revision: undefined },
  { ...row, edit_revision: "A".repeat(64) },
  { ...row, status: "UNKNOWN" },
  { ...row, plate: "x y" },
  { ...row, type: "CAMION" },
  { ...row, model: "" },
  { ...row, color: 4 },
  { ...row, year: 2026.5 },
  { ...row, year: true },
  { ...row, insurance_expiry: "2026-02-30" },
  { ...row, insurance_expiry: "2026-01-01T00:00:00Z" },
  { ...row, notes: {} },
])("rejects malformed or unrelated editable evidence %#", (value) =>
  expect(() => readVehicleEditRecord(value, id)).toThrow(),
);
it("allows missing nullable fields and canonical identity case", () =>
  expect(
    readVehicleEditRecord(
      { ...row, notes: undefined, insurance_expiry: undefined },
      id.toUpperCase(),
    ).id,
  ).toBe(id));
it("validates the acknowledged draft including server normalization and explicit clears", () =>
  expect(
    readVehicleEditAcknowledgement(row, id, {
      plate: " test-195 ",
      model: " Modelo ",
      color: " Azul ",
      notes: null,
      insurance_expiry: null,
    }).id,
  ).toBe(id));
it.each([
  { notes: "Changed" },
  { color: "Negro" },
  { status: "BAJA" },
  { year: 2025 },
  { insurance_expiry: "2026-12-31" },
  { plate: "OTHER" },
] as const)(
  "rejects an acknowledgement with different submitted fields %#",
  (payload) =>
    expect(() => readVehicleEditAcknowledgement(row, id, payload)).toThrow(),
);
it("rejects unreviewed fields and ambiguous undefined in an acknowledgement", () => {
  expect(() =>
    readVehicleEditAcknowledgement(row, id, { notes: undefined }),
  ).toThrow();
  expect(() =>
    readVehicleEditAcknowledgement(row, id, { ownership_type: "EMPRESA" }),
  ).toThrow();
});
it.each([
  ["", "2026-11-09T01:00:00Z", "Fecha no informada"],
  ["2026-11-08", "2026-11-09T01:00:00Z", "Vence hoy"],
  ["2026-11-09", "2026-11-09T01:00:00Z", "Vencimiento futuro"],
  ["2026-11-07", "2026-11-09T01:00:00Z", "Fecha de vencimiento pasada"],
  ["2026-11-09", "2026-11-09T04:00:00Z", "Vence hoy"],
])("classifies insurance %s by the Caracas calendar", (date, now, expected) =>
  expect(vehicleInsuranceDateLabel(date, new Date(now))).toBe(expected),
);
