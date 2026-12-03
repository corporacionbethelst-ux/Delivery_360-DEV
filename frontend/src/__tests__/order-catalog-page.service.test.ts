import { readOrderCatalogPage } from "@/services/order-catalog-page.service";
import { api } from "@/lib/api";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { priceOrder } from "@/lib/order-pricing";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn() } }));
const RID = "00000000-0000-4000-a000-000000000142";
const row = (extra = {}) => ({
  id: "o",
  status: "PENDIENTE",
  assigned_rider_id: null,
  rider_id: null,
  delivery: null,
  currency: "USD",
  pricing: {
    ...priceOrder([{ quantity: "3", unit_price: "0.10" }], "0.01"),
    revision: 2,
  },
  subtotal: 0.3,
  delivery_fee: 0.01,
  total: 0.31,
  ...extra,
});
beforeEach(() => {
  jest.resetAllMocks();
  clearStoredTokens();
  storeTokens({ access_token: "page142-a", refresh_token: "refresh142" });
});
afterEach(() => clearStoredTokens());
it("requests one bounded page and preserves count beyond its rows and exact prices", async () => {
  jest.mocked(api.get).mockResolvedValue({
    items: [row(), row({ id: "o2" })],
    total: 2300,
    limit: 2,
    offset: 0,
  });
  const page = await readOrderCatalogPage({ limit: 2 });
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(api.get).toHaveBeenCalledWith("/orders/page?limit=2&offset=0");
  expect(page.total).toBe(2300);
  expect(page.items[0].pricing?.total).toBe("0.31");
});
it("normalizes UUID filters and preserves conflicting assignment evidence for review", async () => {
  jest.mocked(api.get).mockResolvedValue({
    items: [
      row({
        assigned_rider_id: RID,
        rider_id: RID,
        delivery: {
          id: "d",
          order_id: "o",
          rider_id: null,
          status: "INICIADA",
        },
      }),
    ],
    total: 1,
    limit: 20,
    offset: 0,
  });
  const p = await readOrderCatalogPage({
    status: "PENDIENTE",
    rider: RID.toUpperCase(),
    assignment: "assigned",
  });
  expect(api.get).toHaveBeenCalledWith(
    `/orders/page?limit=20&offset=0&status=PENDIENTE&rider_id=${RID}&unassigned=false`,
  );
  expect(p.items[0].assignment_review).toContain("no coinciden");
  expect(p.items[0].delivery?.rider_id).toBeNull();
});
it("returns an empty out-of-range page with its real filtered total", async () => {
  jest
    .mocked(api.get)
    .mockResolvedValue({ items: [], total: 25, limit: 20, offset: 100 });
  expect(await readOrderCatalogPage({ offset: 100 })).toEqual({
    items: [],
    total: 25,
    limit: 20,
    offset: 100,
  });
});
it("keeps absent historical pricing distinct from a confirmed exact zero", async () => {
  jest.mocked(api.get).mockResolvedValue({
    items: [
      row({ pricing: null }),
      row({
        id: "zero",
        pricing: { ...priceOrder([], "0"), revision: 1 },
        subtotal: 0,
        delivery_fee: 0,
        total: 0,
      }),
    ],
    total: 2,
    limit: 20,
    offset: 0,
  });
  const p = await readOrderCatalogPage();
  expect(p.items[0].pricing).toBeNull();
  expect(p.items[1].pricing?.total).toBe("0.00");
});
it.each([
  { limit: 0 },
  { limit: 201 },
  { limit: 1.5 },
  { offset: -1 },
  { offset: 2147483648 },
  { offset: NaN },
  { status: "UNKNOWN" },
  { rider: "bad" },
  { rider: RID, assignment: "unassigned" },
])("rejects invalid scope before HTTP (%j)", async (input) => {
  await expect(readOrderCatalogPage(input as never)).rejects.toThrow();
  expect(api.get).not.toHaveBeenCalled();
});
it.each([
  { items: [], total: 1, limit: 20, offset: 0 },
  { items: [row()], total: 0, limit: 20, offset: 0 },
  { items: [], total: -1, limit: 20, offset: 0 },
  { items: [], total: 0, limit: 200, offset: 0 },
  { items: [], total: 0, limit: 20, offset: 20 },
  { items: [row(), row()], total: 2, limit: 20, offset: 0 },
  {
    items: [
      row({ delivery: { id: "d", order_id: "other", status: "INICIADA" } }),
    ],
    total: 1,
    limit: 20,
    offset: 0,
  },
  {
    items: [row({ pricing: { ...priceOrder([], "1"), revision: 1 } })],
    total: 1,
    limit: 20,
    offset: 0,
  },
])(
  "rejects contradictory metadata, identities, partial rows or prices (%j)",
  async (body) => {
    jest.mocked(api.get).mockResolvedValue(body);
    await expect(readOrderCatalogPage()).rejects.toThrow();
  },
);
it.each([{ status: "ENTREGADO" }, { assignment: "assigned" }, { rider: RID }])(
  "rejects rows outside the requested filters (%j)",
  async (input) => {
    jest
      .mocked(api.get)
      .mockResolvedValue({ items: [row()], total: 1, limit: 20, offset: 0 });
    await expect(readOrderCatalogPage(input as never)).rejects.toThrow();
  },
);
it("rejects a late successful response after credentials change", async () => {
  let finish!: (value: unknown) => void;
  jest.mocked(api.get).mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const request = readOrderCatalogPage();
  storeTokens({ access_token: "page142-b", refresh_token: "refresh142-b" });
  finish({ items: [row()], total: 1, limit: 20, offset: 0 });
  await expect(request).rejects.toThrow();
});
it("requires credentials before a read and propagates HTTP failures without inventing an empty page", async () => {
  clearStoredTokens();
  await expect(readOrderCatalogPage()).rejects.toThrow();
  expect(api.get).not.toHaveBeenCalled();
  storeTokens({ access_token: "page142", refresh_token: "refresh142" });
  const error = { response: { status: 403 } };
  jest.mocked(api.get).mockRejectedValue(error);
  await expect(readOrderCatalogPage()).rejects.toBe(error);
});

it("reads only session-owned pages and verifies each canonical assignment", async () => {
  const { readMyOrderCatalogPage } =
    await import("@/services/order-catalog-page.service");
  jest
    .mocked(api.get)
    .mockResolvedValue({
      items: [row({ assigned_rider_id: RID, rider_id: RID })],
      total: 1,
      limit: 20,
      offset: 0,
      owner_rider_id: RID,
    });
  const own = await readMyOrderCatalogPage();
  expect(own.items[0].assigned_rider_id).toBe(RID);
  expect(api.get).toHaveBeenCalledWith("/orders/my/page?limit=20&offset=0");
});
it.each([{}, { owner_rider_id: "bad" }, { owner_rider_id: RID }])(
  "rejects a missing or foreign owner boundary %o",
  async (extra) => {
    const { readMyOrderCatalogPage } =
      await import("@/services/order-catalog-page.service");
    jest
      .mocked(api.get)
      .mockResolvedValue({
        items: [row()],
        total: 1,
        limit: 20,
        offset: 0,
        ...extra,
      });
    await expect(readMyOrderCatalogPage()).rejects.toThrow();
  },
);
it.each([
  { rider: RID },
  { assignment: "assigned" as const },
  { assignment: "unassigned" as const },
])("rejects client-selected owner scope before HTTP %o", async (query) => {
  const { readMyOrderCatalogPage } =
    await import("@/services/order-catalog-page.service");
  await expect(readMyOrderCatalogPage(query)).rejects.toThrow();
  expect(api.get).not.toHaveBeenCalled();
});
it("treats a lost rider profile as a private access failure", async () => {
  const { readMyOrderCatalogPage } =
    await import("@/services/order-catalog-page.service");
  jest.mocked(api.get).mockRejectedValue({ response: { status: 404 } });
  await expect(readMyOrderCatalogPage()).rejects.toMatchObject({
    response: { status: 403 },
  });
});
