import {
  caracasSchedule,
  shiftPlan,
  checkedShift,
  verifyScheduled,
  verifyTransition,
  shiftActions,
  shiftDate,
  saveShiftIntent,
  readShiftIntent,
  clearShiftIntent,
  type ShiftIntent,
} from "@/lib/shift-workflow";
const row = {
  id: "s",
  rider_id: "r",
  status: "PLANIFICADO",
  start_time: "2026-11-28T12:00:00",
  end_time: "2026-11-28T20:00:00",
};
afterEach(() => sessionStorage.clear());
it("interprets both schedule inputs as Caracas regardless of browser timezone and crosses midnight correctly", () => {
  const p = shiftPlan("r", "2026-11-28T23:00", "2026-11-29T01:30", " nota ");
  expect(p).toEqual({
    rider_id: "r",
    start_time: "2026-11-29T03:00:00.000Z",
    end_time: "2026-11-29T05:30:00.000Z",
    notes: "nota",
  });
  expect(shiftDate(p.start_time)).toContain("28/11/2026");
  expect(shiftDate(p.start_time)).toContain("23:00");
});
it.each([
  "2026-02-30T10:00",
  "2026-13-01T10:00",
  "2026-01-01T25:00",
  "2026-01-01T10:60",
  "0000-01-01T10:00",
  "2026-1-01T10:00",
  "not a date",
])("rejects invalid or rolled-over calendar input %s", (v) =>
  expect(() => caracasSchedule(v)).toThrow(),
);
it.each([
  ["2026-11-28T10:00", "2026-11-28T10:00"],
  ["2026-11-28T10:00", "2026-11-28T09:00"],
  ["2026-11-28T10:00", "2026-11-29T10:01"],
])("rejects an unsupported duration %s %s", (a, b) =>
  expect(() => shiftPlan("r", a, b, "")).toThrow(),
);
it("accepts exactly 24 hours without inventing notes or an end time", () => {
  expect(
    shiftPlan("r", "2026-11-28T10:00", "2026-11-29T10:00", ""),
  ).not.toHaveProperty("notes");
  expect(() => shiftPlan("r", "2026-11-28T10:00", "", "")).toThrow();
});
it.each([
  { id: "" },
  { rider_id: null },
  { status: "EN_CURSO" },
  { start_time: null },
  { start_time: "bad" },
  { end_time: false },
  { rider_name: 42 },
  { check_in_at: "bad" },
])("rejects malformed identity/status/date DTO: %j", (change) =>
  expect(() => checkedShift({ ...row, ...change })).toThrow(),
);
it("normalizes naive wire timestamps as UTC and preserves absence instead of showing ongoing attendance", () => {
  const value = checkedShift({ ...row, end_time: null });
  expect(value.start_time).toBe("2026-11-28T12:00:00.000Z");
  expect(value.end_time).toBeNull();
  expect(value.check_in_at).toBeNull();
  expect(shiftDate(value.end_time)).toBe("No informado");
  expect(() => checkedShift(row, "other")).toThrow();
});
it("checks the entire submitted plan before treating creation as confirmed", () => {
  const p = shiftPlan("r", "2026-11-28T08:00", "2026-11-28T16:00", "");
  expect(() => verifyScheduled(checkedShift(row), p)).not.toThrow();
  for (const change of [
    { rider_id: "other" },
    { status: "ACTIVO" },
    { end_time: "2026-11-28T21:00:00Z" },
    { notes: "unexpected" },
    { check_in_at: "2026-11-28T12:00:00Z" },
  ])
    expect(() =>
      verifyScheduled(checkedShift({ ...row, ...change }), p),
    ).toThrow();
});
it("does not offer cancellation for an active shift and verifies actual attendance in acknowledgements", () => {
  const planned = checkedShift(row),
    active = checkedShift({
      ...row,
      status: "ACTIVO",
      check_in_at: "2026-11-28T12:00:00Z",
    });
  expect(shiftActions(active)).toEqual(["end"]);
  expect(shiftActions(checkedShift({ ...row, status: "FINALIZADO" }))).toEqual(
    [],
  );
  expect(() => verifyTransition(active, planned, "start")).not.toThrow();
  expect(() =>
    verifyTransition({ ...active, check_in_at: null }, planned, "start"),
  ).toThrow();
  expect(() =>
    verifyTransition(
      { ...active, status: "FINALIZADO", check_out_at: "2026-11-28T11:00:00Z" },
      active,
      "end",
    ),
  ).toThrow();
  expect(() =>
    verifyTransition({ ...active, rider_id: "other" }, planned, "start"),
  ).toThrow();
});
it("keeps pending creation metadata owned, bounded and without notes, and does not overwrite a pending reminder", () => {
  const p: ShiftIntent = {
    version: 1,
    owner: "a",
    key: "key",
    rider_id: "r",
    start_time: "2026-11-28T12:00:00Z",
    end_time: "2026-11-28T13:00:00Z",
  };
  const raw = saveShiftIntent(p);
  expect(readShiftIntent("a").intent).toEqual(p);
  expect(readShiftIntent("b").intent).toBeNull();
  expect(() => saveShiftIntent({ ...p, key: "second" })).toThrow();
  expect(() => clearShiftIntent("a", "not-matching")).toThrow();
  expect(readShiftIntent("a").raw).toBe(raw);
  clearShiftIntent("a", raw);
  expect(readShiftIntent("a").intent).toBeNull();
});
it("does not interpret malformed recovery storage as a fresh creation form", () => {
  sessionStorage.setItem("delivery360-shift-create-v1:a", "not-json");
  expect(() => readShiftIntent("a")).toThrow();
});
