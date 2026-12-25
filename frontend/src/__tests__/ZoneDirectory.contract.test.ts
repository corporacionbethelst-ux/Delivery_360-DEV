import { api } from "@/lib/api";
import { fetchZoneDirectory } from "@/services/zone-directory.service";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn() } }));
import {
  readZoneDirectory,
  zoneQuery,
  zoneSummary,
  zoneCSV,
  type ZoneQuery,
} from "@/lib/zone-directory";
const query: ZoneQuery = { active: null, priority: null, search: "" };
function fixture() {
  return {
    version: 1,
    metric_scope: "direct_zone_id",
    snapshot_scope: "single_statement_per_page",
    generated_at: "2026-12-25T00:00:00Z",
    filters: { active: null, priority: null, search_applied: false },
    counts: { total: 1, active: 1, inactive: 0, priority: 0, with_center: 0 },
    limit: 50,
    offset: 0,
    items: [
      {
        id: "00000000-0000-4000-8000-000000000001",
        name: "PRIVATE-NAME",
        code: "PRIVATE-CODE",
        is_active: true,
        is_priority: false,
        has_center: false,
        riders_count: 3,
        active_orders_count: 2,
      },
    ],
    has_more: false,
  };
}
it("validates the complete page and preserves distinct metadata and operational counts", () => {
  const value = readZoneDirectory(fixture(), query);
  expect(value.counts.total).toBe(1);
  expect(value.items[0].riders_count).toBe(3);
});
it.each([
  (v: any) => (v.version = 2),
  (v: any) => (v.snapshot_scope = "other"),
  (v: any) => (v.generated_at = "2026-02-30T00:00:00Z"),
  (v: any) => (v.generated_at = "2026-12-25T25:00:00Z"),
  (v: any) => (v.offset = 50),
  (v: any) => (v.limit = 100),
  (v: any) => (v.has_more = true),
  (v: any) => (v.has_more = "false"),
  (v: any) => (v.counts.active = 0),
  (v: any) => (v.counts.priority = 2),
  (v: any) => (v.counts.total = "1"),
  (v: any) => (v.items = []),
  (v: any) => v.items.push(v.items[0]),
  (v: any) => (v.items[0].riders_count = -1),
  (v: any) => (v.items[0].is_active = false),
  (v: any) => (v.items[0].has_center = true),
  (v: any) => (v.items[0].code = ""),
  (v: any) => (v.items[0].id = "not-a-uuid"),
  (v: any) => (v.items[0].secret = "PRIVATE"),
  (v: any) => (v.filters.search_applied = true),
  (v: any) => (v.secret = "PRIVATE"),
])("rejects malformed or contradictory server data %#", (mutate) => {
  const value = fixture();
  mutate(value);
  expect(() => readZoneDirectory(value, query)).toThrow();
});
it("rejects duplicate identities even when row counts match", () => {
  const v = fixture();
  v.counts.total = v.counts.active = 2;
  v.items.push({ ...v.items[0] });
  expect(() => readZoneDirectory(v, query)).toThrow();
});
it("accepts an explicit page beyond the end while preserving totals", () => {
  const v = fixture();
  v.offset = 100;
  v.items = [];
  expect(readZoneDirectory(v, query, 100).counts.total).toBe(1);
});
it("does not reinterpret false query flags as no filter", () => {
  expect(zoneQuery({ active: false, priority: false, search: " x " })).toEqual({
    active: false,
    priority: false,
    search: "x",
  });
});
it("rejects data from a different selection", () => {
  expect(() =>
    readZoneDirectory(fixture(), { ...query, active: false }),
  ).toThrow();
});
it.each(["true", undefined, 0])("rejects untyped flags %s", (active) => {
  expect(() => zoneQuery({ ...query, active } as any)).toThrow();
});
it("exports totals without zone identities, search values, monetary fields or extra requests", () => {
  const v = readZoneDirectory(fixture(), query),
    summary = zoneSummary(v),
    csv = zoneCSV(v);
  expect(summary.identities_included).toBe(false);
  expect(summary.financials_included).toBe(false);
  expect(summary.acceptance_verified).toBe(false);
  expect(summary.returned_rows).toBe(1);
  for (const raw of [JSON.stringify(summary), csv]) {
    expect(raw).not.toContain("PRIVATE");
    expect(raw).not.toContain(v.items[0].id);
  }
  expect(csv).toContain("incluye_finanzas");
});

it("service binds the validated query, position and cancellation signal", async () => {
  jest.mocked(api.get).mockReset().mockResolvedValue(fixture());
  const c = new AbortController();
  await fetchZoneDirectory(query, 0, c.signal);
  expect(api.get).toHaveBeenCalledWith("/zones/directory", {
    params: { ...query, offset: 0, limit: 50 },
    signal: c.signal,
  });
});
it.each([-1, 1.5, 2147483648])(
  "invalid offset%s never reaches HTTP",
  async (offset) => {
    jest.mocked(api.get).mockReset();
    await expect(fetchZoneDirectory(query, offset)).rejects.toThrow();
    expect(api.get).not.toHaveBeenCalled();
  },
);
it("invalid query flags never reach HTTP", async () => {
  jest.mocked(api.get).mockReset();
  await expect(
    fetchZoneDirectory({ ...query, active: "false" } as any),
  ).rejects.toThrow();
  expect(api.get).not.toHaveBeenCalled();
});
