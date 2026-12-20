import {
  emptyZoneCreateDraft,
  prepareZoneCreate,
  readZoneCreateAcknowledgement,
  readZoneCatalog,
} from "@/lib/zone-create-outcome";
const draft = {
  ...emptyZoneCreateDraft(),
  name: " Nueva zona ",
  code: " ab cd ",
  estimatedMinutes: "45",
  color: "#A855F7",
};
const payload = prepareZoneCreate(draft);
const row = {
  ...payload,
  id: "123e4567-e89b-42d3-a456-426614174000",
  delivery_fee_base: 0,
  cost_per_km: 0,
  bonus_multiplier: 1,
  riders_count: 0,
  active_orders_count: 0,
};
it("keeps the backend's internal code spaces, canonicalizes the submitted metadata and never submits financial defaults", () => {
  expect(payload).toEqual({
    name: "Nueva zona",
    code: "AB CD",
    estimated_time_min: 45,
    is_priority: false,
    is_active: true,
    color_hex: "#a855f7",
  });
  expect(draft.name).toBe(" Nueva zona ");
  const record = readZoneCreateAcknowledgement(row, payload);
  expect(record).toEqual({ id: row.id, ...payload });
  for (const key of [
    "delivery_fee_base",
    "cost_per_km",
    "bonus_multiplier",
    "currency",
    "center_lat",
    "center_lng",
  ]) {
    expect(payload).not.toHaveProperty(key);
    expect(record).not.toHaveProperty(key);
  }
});
it("supports the actual twenty-character backend code limit and the upper time boundary", () => {
  expect(
    prepareZoneCreate({
      ...draft,
      code: "a".repeat(20),
      estimatedMinutes: "240",
      priority: true,
    }),
  ).toMatchObject({
    code: "A".repeat(20),
    estimated_time_min: 240,
    is_priority: true,
  });
});
it.each([
  { name: " " },
  { code: " " },
  { name: "a".repeat(101) },
  { code: "a".repeat(21) },
  { estimatedMinutes: "" },
  { estimatedMinutes: "0" },
  { estimatedMinutes: "241" },
  { estimatedMinutes: "30.5" },
  { estimatedMinutes: "NaN" },
  { color: "red" },
  { color: "#123" },
  { priority: "false" as never },
])("rejects an invalid operational draft before dispatch %#", (patch) => {
  expect(() => prepareZoneCreate({ ...draft, ...patch })).toThrow();
});
it.each([
  null,
  [],
  {},
  { ...row, id: "other" },
  { ...row, name: "Other" },
  { ...row, code: "OTHER" },
  { ...row, estimated_time_min: 30 },
  { ...row, is_priority: true },
  { ...row, is_active: false },
  { ...row, color_hex: "#ff0000" },
])(
  "refuses an incomplete or contradictory HTTP acknowledgement %#",
  (value) => {
    expect(() => readZoneCreateAcknowledgement(value, payload)).toThrow(
      "Registro de zona no confirmado",
    );
  },
);
it("keeps missing counts and legacy money unknown and protects the loaded list from mutation", () => {
  const source = {
    ...row,
    riders_count: null,
    active_orders_count: undefined,
    delivery_fee_base: undefined,
  };
  const result = readZoneCatalog([source]);
  expect(result[0]).toMatchObject({
    riders_count: null,
    active_orders_count: undefined,
    delivery_fee_base: undefined,
  });
  expect(result[0]).not.toBe(source);
  expect(readZoneCatalog([])).toEqual([]);
});
it.each([
  null,
  {},
  [null],
  [{ ...row, name: null }],
  [{ ...row, code: 0 }],
  [{ ...row, is_active: "false" }],
  [{ ...row, is_priority: null }],
  [{ ...row, color_hex: null }],
  [{ ...row, estimated_time_min: { minutes: 30 } }],
  [row, row],
  Array.from({ length: 101 }, (_, i) => ({ ...row, id: String(i) })),
])(
  "refuses a malformed or ambiguous catalog without fabricating empty results %#",
  (value) => {
    expect(() => readZoneCatalog(value)).toThrow();
  },
);
