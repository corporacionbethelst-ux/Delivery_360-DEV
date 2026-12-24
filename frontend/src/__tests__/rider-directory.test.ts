import {
  readDirectory,
  directoryQuery,
  directorySummary,
  directoryCSV,
  directoryCursor,
} from "@/lib/rider-directory";
import { fetchRiderDirectory } from "@/services/rider-directory.service";
import { api } from "@/lib/api";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
const q = { status: null, online: null, account_active: null, search: "" };
const fixture = () => ({
  version: 1,
  snapshot_scope: "single_statement_per_page",
  generated_at: "2026-12-24T00:00:00Z",
  filters: {
    status: null,
    online: null,
    account_active: null,
    search_applied: false,
  },
  counts: {
    total: 51,
    active: 50,
    pending: 0,
    inactive: 0,
    busy: 0,
    suspended: 0,
    status_unknown: 1,
    online: 50,
    online_unknown: 1,
    accounts_active: 50,
    accounts_unknown: 1,
    order_linked: 1,
    company_linked: 0,
    undated: 1,
  },
  limit: 50,
  items: [
    {
      id: "11111111-1111-4111-8111-111111111111",
      full_name: "PRIVATE PERSON",
      status: "ACTIVO",
      is_online: true,
      account_active: true,
      order_linked: true,
      company_linked: false,
      undated: false,
    },
    {
      id: "22222222-2222-4222-8222-222222222222",
      full_name: "",
      status: null,
      is_online: null,
      account_active: null,
      order_linked: false,
      company_linked: false,
      undated: true,
    },
  ],
  next_cursor: null,
});
beforeEach(() => jest.resetAllMocks());
it("keeps full totals distinct from rows and retains explicit unknown fields", () => {
  const r = readDirectory(fixture(), q);
  expect(r.counts.total).toBe(51);
  expect(r.items).toHaveLength(2);
  expect(r.items[1]).toMatchObject({
    status: null,
    is_online: null,
    account_active: null,
    undated: true,
  });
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
  expect(() => readDirectory(f, q)).toThrow();
});
it.each([true, -1, 0.1, Number.MAX_SAFE_INTEGER + 1, NaN])(
  "rejects unsafe counts %s",
  (value) => {
    const f: any = fixture();
    f.counts.total = value;
    expect(() => readDirectory(f, q)).toThrow();
  },
);
it.each([
  "active",
  "status_unknown",
  "online_unknown",
  "accounts_unknown",
  "company_linked",
  "undated",
])("rejects contradictory %s", (key) => {
  const f: any = fixture();
  f.counts[key] = 1000;
  expect(() => readDirectory(f, q)).toThrow();
});
it.each(["email", "phone", "wallet_balance", "last_lat", "user_id"])(
  "rejects unexpected private row field %s",
  (key) => {
    const f: any = fixture();
    f.items[0][key] = "private";
    expect(() => readDirectory(f, q)).toThrow();
  },
);
it("rejects duplicate profile identities and invalid nullable flags", () => {
  const f: any = fixture();
  f.items.push(f.items[0]);
  expect(() => readDirectory(f, q)).toThrow();
  f.items.pop();
  f.items[1].is_online = "false";
  expect(() => readDirectory(f, q)).toThrow();
});
it("rejects non-calendar timestamps", () => {
  expect(() =>
    readDirectory({ ...fixture(), generated_at: "2026-02-30T00:00:00Z" }, q),
  ).toThrow();
});
it("binds returned flags and search scope to the query", () => {
  for (const part of [
    { search: "other" },
    { online: false },
    { account_active: true },
    { status: "ACTIVO" },
  ])
    expect(() => readDirectory(fixture(), { ...q, ...part })).toThrow();
});
it("exports no identities, names or cursor and does not certify eligibility", () => {
  const page = readDirectory(fixture(), q),
    j = JSON.stringify(directorySummary(page)),
    csv = directoryCSV(page);
  for (const raw of [j, csv]) {
    expect(raw).not.toContain("PRIVATE");
    expect(raw).not.toContain("11111111");
    expect(raw).not.toContain("cursor");
  }
  expect(JSON.parse(j)).toMatchObject({
    counts: { total: 51, status_unknown: 1 },
    returned_rows: 2,
    identities_included: false,
    eligibility_verified: false,
    acceptance_verified: false,
  });
  expect(csv).toContain("certifica_elegibilidad");
});
it("normalizes only the intended query and rejects unknown statuses", () => {
  expect(directoryQuery({ ...q, search: " Name " })).toEqual({
    ...q,
    search: "Name",
  });
  expect(() => directoryQuery({ ...q, status: "ALL" })).toThrow();
  expect(() => directoryQuery({ ...q, online: "false" } as never)).toThrow();
});
it.each(["", "bad=", "../", "x".repeat(2049)])(
  "rejects invalid cursor %s",
  (v) => expect(() => directoryCursor(v)).toThrow(),
);
it("service GET validates filters and forwards cancellation without writes", async () => {
  jest.mocked(api.get).mockResolvedValueOnce(fixture() as never);
  const signal = new AbortController().signal;
  expect((await fetchRiderDirectory(q, null, signal)).counts.total).toBe(51);
  expect(api.get).toHaveBeenCalledWith("/riders/directory", {
    params: { ...q, limit: 50 },
    signal,
  });
  expect(api.post).not.toHaveBeenCalled();
});
it("invalid filters fail before any HTTP request", async () => {
  await expect(fetchRiderDirectory({ ...q, status: "BAD" })).rejects.toThrow();
  expect(api.get).not.toHaveBeenCalled();
});
