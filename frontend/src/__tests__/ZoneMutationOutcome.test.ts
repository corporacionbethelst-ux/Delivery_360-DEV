import {
  prepareZoneMetadata,
  readZoneMetadata,
  readZoneUpdateAcknowledgement,
  readZoneDeletionAcknowledgement,
} from "@/lib/zone-mutation-outcome";
import type { ZoneCreateInput } from "@/types/zone";
const id = "123e4567-e89b-42d3-a456-426614174000",
  other = "123e4567-e89b-42d3-a456-426614174001";
const draft: ZoneCreateInput = {
  name: " Centro ",
  code: " ab cd ",
  description: " nota ",
  estimated_time_min: 45,
  is_active: false,
  is_priority: true,
  color_hex: "#A855F7",
  center_lat: 0,
  center_lng: null,
};
const payload = {
  name: "Centro",
  code: "AB CD",
  description: "nota",
  estimated_time_min: 45,
  is_active: false,
  is_priority: true,
  color_hex: "#a855f7",
  center_lat: 0,
  center_lng: null,
};
const row = {
  metadata_revision: "a".repeat(64),
  id,
  ...payload,
  bonus_multiplier: "1.250000000000000001",
  riders_count: undefined,
};
it("normalizes only nine operational fields, preserves inner code spaces and does not mutate the draft", () => {
  expect(
    prepareZoneMetadata({
      ...draft,
      delivery_fee_base: 99,
      cost_per_km: 5,
      bonus_multiplier: 3,
    }),
  ).toEqual(payload);
  expect(draft.name).toBe(" Centro ");
  expect(draft.code).toBe(" ab cd ");
  expect(Object.keys(payload)).toHaveLength(9);
});
it("keeps known zero coordinates and explicitly clears missing coordinates and blank descriptions", () =>
  expect(
    prepareZoneMetadata({
      ...draft,
      description: "  ",
      center_lat: undefined,
      center_lng: 0,
    }),
  ).toEqual({
    ...payload,
    description: null,
    center_lat: null,
    center_lng: 0,
  }));
it("accepts backend limits without silently truncating metadata", () =>
  expect(
    prepareZoneMetadata({
      ...draft,
      name: "a".repeat(100),
      code: "b".repeat(20),
      estimated_time_min: 240,
    }),
  ).toEqual({
    ...payload,
    name: "a".repeat(100),
    code: "B".repeat(20),
    estimated_time_min: 240,
  }));
it.each([
  { name: " " },
  { code: " " },
  { name: "a".repeat(101) },
  { code: "a".repeat(21) },
  { estimated_time_min: 0 },
  { estimated_time_min: 241 },
  { estimated_time_min: 1.5 },
  { estimated_time_min: NaN },
  { center_lat: 90.1 },
  { center_lng: -180.1 },
  { center_lat: Infinity },
  { is_active: undefined },
  { is_priority: undefined },
  { color_hex: "red" },
  { description: {} as never },
])("rejects invalid metadata before any request %#", (bad) =>
  expect(() => prepareZoneMetadata({ ...draft, ...bad })).toThrow(),
);
it("clones a known identity and preserves unknown counts and exact legacy factors without invented money or revision", () => {
  const next = readZoneMetadata(row, id);
  expect(next).toEqual(row);
  expect(next).not.toBe(row);
  expect(next).not.toHaveProperty("edit_revision");
  expect(next).not.toHaveProperty("delivery_fee_base");
});
it.each([
  null,
  [],
  { ...row, id: other },
  { ...row, name: {} },
  { ...row, code: null },
  { ...row, color_hex: "bad" },
  { ...row, estimated_time_min: {} },
  { ...row, is_active: 1 },
  { ...row, is_priority: null },
  { ...row, description: {} },
  { ...row, center_lat: NaN },
  { ...row, center_lng: 181 },
])("rejects an unrenderable or wrong-identity record %#", (bad) =>
  expect(() => readZoneMetadata(bad, id)).toThrow(),
);
it("binds update confirmation to the requested identity and every submitted field", () =>
  expect(readZoneUpdateAcknowledgement(row, id, payload)).toEqual(row));
it.each([
  { id: other },
  { name: "other" },
  { code: "ABCD" },
  { description: null },
  { estimated_time_min: 30 },
  { is_active: true },
  { is_priority: false },
  { color_hex: "#3b82f6" },
  { center_lat: null },
  { center_lng: 0 },
])("keeps contradictory update acknowledgements uncertain %#", (bad) =>
  expect(() =>
    readZoneUpdateAcknowledgement({ ...row, ...bad }, id, payload),
  ).toThrow(),
);
it("accepts only the actual DELETE identity and fixed server acknowledgement", () =>
  expect(() =>
    readZoneDeletionAcknowledgement(
      {
        id,
        message: "Zona eliminada exitosamente",
        metadata_revision: "a".repeat(64),
      },
      id,
    ),
  ).not.toThrow());
it.each([
  undefined,
  null,
  {},
  [],
  {
    id: other,
    message: "Zona eliminada exitosamente",
    metadata_revision: "a".repeat(64),
  },
  { id, message: "ok" },
  { message: "Zona eliminada exitosamente", metadata_revision: "a".repeat(64) },
])("rejects a missing or contradictory deletion acknowledgement %#", (bad) =>
  expect(() => readZoneDeletionAcknowledgement(bad, id)).toThrow(),
);
