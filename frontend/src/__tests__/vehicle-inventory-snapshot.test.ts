import {
  readInventory,
  inventoryQuery,
  inventorySummary,
  inventoryCSV,
  inventoryCursor,
} from "@/lib/vehicle-inventory";
import { fetchInventory } from "@/services/vehicle-inventory-snapshot.service";
import { api } from "@/lib/api";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
const q = { type: null, status: null, search: "", available_only: false };
const fixture = () => ({
  version: 1,
  snapshot_scope: "single_statement_per_page",
  generated_at: "2026-12-24T00:00:00Z",
  filters: {
    type: null,
    status: null,
    available_only: false,
    search_applied: false,
  },
  counts: {
    total: 507,
    active: 169,
    maintenance: 169,
    inactive: 169,
    available: 169,
    insurance_expired: 253,
    insurance_missing: 254,
  },
  limit: 50,
  items: [
    {
      id: "33333333-3333-4333-8333-333333333333",
      plate: "PRIVATE-PLATE",
      type: "MOTO",
      model: "PRIVATE-MODEL",
      color: "Blue",
      year: 2026,
      status: "ACTIVO",
      insurance_expiry: null,
      available: true,
    },
  ],
  next_cursor: null,
});
beforeEach(() => jest.resetAllMocks());
it("keeps full507 totals distinct from the current page", () => {
  const r = readInventory(fixture(), q);
  expect(r.counts.total).toBe(507);
  expect(r.items).toHaveLength(1);
});
it.each([
  "version",
  "generated_at",
  "filters",
  "counts",
  "limit",
  "items",
  "next_cursor",
])("rejects missing %s", (key) => {
  const f: any = fixture();
  delete f[key];
  expect(() => readInventory(f, q)).toThrow();
});
it.each([true, -1, 0.1, Number.MAX_SAFE_INTEGER + 1, NaN])(
  "rejects unsafe counts %s",
  (value) => {
    const f: any = fixture();
    f.counts.total = value;
    expect(() => readInventory(f, q)).toThrow();
  },
);
it.each(["total", "active", "available", "insurance_expired"])(
  "rejects contradictory %s",
  (key) => {
    const f: any = fixture();
    f.counts[key] = 1000;
    expect(() => readInventory(f, q)).toThrow();
  },
);
it("rejects duplicate identities and extra fields", () => {
  const f: any = fixture();
  f.items.push(f.items[0]);
  expect(() => readInventory(f, q)).toThrow();
  f.items.pop();
  f.items[0].rider_name = "private";
  expect(() => readInventory(f, q)).toThrow();
});
it("rejects non-calendar dates and invalid times", () => {
  for (const value of ["2026-02-30T00:00:00Z", "2026-12-24T24:00:00Z"]) {
    expect(() =>
      readInventory({ ...fixture(), generated_at: value }, q),
    ).toThrow();
  }
});
it("binds returned filters to the confirmed query", () => {
  expect(() => readInventory(fixture(), { ...q, search: "other" })).toThrow();
});
it("exports only aggregate scope and never the row or cursor", () => {
  const page = readInventory(fixture(), q),
    j = JSON.stringify(inventorySummary(page)),
    csv = inventoryCSV(page);
  for (const raw of [j, csv]) {
    expect(raw).not.toContain("PRIVATE-");
    expect(raw).not.toContain("33333333");
  }
  expect(JSON.parse(j)).toMatchObject({
    returned_rows: 1,
    counts: { total: 507 },
    identities_included: false,
    acceptance_verified: false,
  });
  expect(csv).toContain("busqueda_aplicada");
});
it("normalizes whitespace without accepting unknown filters", () => {
  expect(inventoryQuery({ ...q, search: " x " })).toEqual({
    ...q,
    search: "x",
  });
  expect(() => inventoryQuery({ ...q, type: "ALL" })).toThrow();
});
it.each(["", "bad=", "../", "x".repeat(2049)])(
  "rejects invalid cursor %s",
  (value) => expect(() => inventoryCursor(value)).toThrow(),
);
it("service uses only GET with validated filters and an AbortSignal", async () => {
  jest.mocked(api.get).mockResolvedValueOnce(fixture() as never);
  const signal = new AbortController().signal;
  expect((await fetchInventory(q, null, signal)).counts.total).toBe(507);
  expect(api.get).toHaveBeenCalledWith("/vehicles/inventory", {
    params: { ...q, limit: 50 },
    signal,
  });
  expect(api.post).not.toHaveBeenCalled();
});
it("invalid filters fail before HTTP", async () => {
  await expect(fetchInventory({ ...q, type: "ALL" })).rejects.toThrow();
  expect(api.get).not.toHaveBeenCalled();
});
