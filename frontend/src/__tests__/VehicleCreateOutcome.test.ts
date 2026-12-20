import {
  prepareVehicleCreate,
  readVehicleCreateAcknowledgement,
  type VehicleCreateDraft,
} from "@/lib/vehicle-create-outcome";

const draft: VehicleCreateDraft = {
  plate: " test 196 ",
  type: "MOTO",
  model: " Modelo ",
  color: " Azul ",
  year: "2026",
  notes: "",
  insurance_expiry: "",
};
const payload = prepareVehicleCreate(draft);
const row = {
  ...payload,
  id: "123e4567-e89b-42d3-a456-426614174000",
  status: "ACTIVO",
  edit_revision: "a".repeat(64),
  notes: null,
  insurance_expiry: null,
};
it("normalizes plate and required text while omitting empty optional create values", () => {
  expect(payload).toEqual({
    plate: "TEST196",
    type: "MOTO",
    model: "Modelo",
    color: "Azul",
    year: 2026,
  });
  expect(draft.model).toBe(" Modelo ");
  expect(readVehicleCreateAcknowledgement(row, payload)).toEqual(row);
});
it("retains literal notes and an explicit valid insurance calendar date", () => {
  const data = prepareVehicleCreate({
    ...draft,
    notes: "  nota  ",
    insurance_expiry: "2028-02-29",
  });
  expect(data).toMatchObject({
    notes: "  nota  ",
    insurance_expiry: "2028-02-29",
  });
  expect(
    readVehicleCreateAcknowledgement({ ...row, ...data }, data),
  ).toMatchObject(data);
});
it.each([
  { plate: "" },
  { plate: "A@1" },
  { plate: "A".repeat(21) },
  { type: "PLANE" },
  { type: "" },
  { model: " " },
  { model: "a".repeat(101) },
  { color: " " },
  { color: "a".repeat(51) },
  { year: "2025.5" },
  { year: "" },
  { year: "NaN" },
  { year: "1899" },
  { year: "9999" },
  { insurance_expiry: "2027-02-29" },
  { insurance_expiry: "2028-13-01" },
  { insurance_expiry: "not-a-date" },
])("rejects invalid draft %# without accepting unknown fields", (patch) => {
  expect(() =>
    prepareVehicleCreate({ ...draft, ...patch } as VehicleCreateDraft),
  ).toThrow();
});
it.each([
  null,
  [],
  {},
  { ...row, id: "unrelated" },
  { ...row, edit_revision: "bad" },
  { ...row, plate: "OTHER" },
  { ...row, model: "Other" },
  { ...row, color: "Other" },
  { ...row, type: "AUTO" },
  { ...row, year: 2025 },
  { ...row, status: "BAJA" },
  { ...row, notes: "Other" },
  { ...row, insurance_expiry: "2027-01-01" },
])("rejects an incomplete or contradictory acknowledgement %#", (value) => {
  expect(() => readVehicleCreateAcknowledgement(value, payload)).toThrow();
});
