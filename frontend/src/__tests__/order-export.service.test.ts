import { api } from "@/lib/api";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import {
  readOrderExport,
  readOrderCatalogPage,
  OrderExportTooLarge,
} from "@/services/order-catalog-page.service";
import { prepareOrderQuery } from "@/lib/order-page-query";
import { catalogExportRows } from "@/lib/manager-order-catalog";
import { serializeCSV } from "@/lib/csv-export";
import { priceOrder } from "@/lib/order-pricing";
jest.mock("@/lib/api", () => ({ api: { get: jest.fn() } }));
const row = (id = "o") => ({
  id,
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
});
const body = (items = [row()]) => ({
  items,
  total: items.length,
  offset: 0,
  limit: 1000,
  scope: "complete_filtered_query",
});
beforeEach(() => {
  jest.resetAllMocks();
  clearStoredTokens();
  storeTokens({
    access_token: "export143",
    refresh_token: "export143-refresh",
  });
});
afterEach(() => clearStoredTokens());
it("uses one full-query request with literal search and no accidental pagination parameters", async () => {
  jest.mocked(api.get).mockResolvedValue(body());
  const result = await readOrderExport({
    status: "PENDIENTE",
    search: " %_!\\ ",
  });
  expect(api.get).toHaveBeenCalledTimes(1);
  const url = new URL(
    String(jest.mocked(api.get).mock.calls[0][0]),
    "http://test",
  );
  expect(url.pathname).toBe("/orders/export-snapshot");
  expect(url.searchParams.get("search")).toBe("%_!\\");
  expect(url.searchParams.has("offset")).toBe(false);
  expect(url.searchParams.has("limit")).toBe(false);
  expect(result.scope).toBe("complete_filtered_query");
  expect(result.items[0].pricing?.total).toBe("0.31");
});
it("accepts an empty complete query and the exact upper cap", async () => {
  jest.mocked(api.get).mockResolvedValueOnce(body([]));
  expect((await readOrderExport()).total).toBe(0);
  jest
    .mocked(api.get)
    .mockResolvedValue(
      body(Array.from({ length: 1000 }, (_, i) => row(String(i)))),
    );
  expect((await readOrderExport()).items).toHaveLength(1000);
});
it.each([
  {
    items: [row()],
    total: 2,
    offset: 0,
    limit: 1000,
    scope: "complete_filtered_query",
  },
  { ...body(), scope: "page" },
  { ...body(), offset: 20 },
  { ...body(), limit: 20 },
  { ...body(), total: 1001 },
  { ...body(), items: [row(), row()], total: 2 },
])("rejects incomplete or falsely scoped exports (%j)", async (raw) => {
  jest.mocked(api.get).mockResolvedValue(raw);
  await expect(readOrderExport()).rejects.toThrow();
});
it("maps only this endpoint's cap conflict to an actionable safe error", async () => {
  jest.mocked(api.get).mockRejectedValue({
    response: { status: 409, data: { detail: "SELECT password" } },
  });
  await expect(readOrderExport()).rejects.toBeInstanceOf(OrderExportTooLarge);
  await expect(readOrderExport()).rejects.toThrow("1.000");
  const denied = { response: { status: 403 } };
  jest.mocked(api.get).mockRejectedValue(denied);
  await expect(readOrderExport()).rejects.toBe(denied);
});
it.each([
  { limit: 20 },
  { offset: 0 },
  { customer_id: "x" },
  { rider_id: "00000000-0000-4000-8000-000000000143" },
])("never silently ignores unknown full-query scope (%j)", async (input) => {
  await expect(readOrderExport(input as never)).rejects.toThrow();
  expect(api.get).not.toHaveBeenCalled();
});
it.each([
  { date_from: "2026-01-01" },
  { customer_id: "x" },
  { search: "x".repeat(201) },
])(
  "rejects unsupported page constraints instead of broadening the query (%j)",
  async (input) => {
    await expect(readOrderCatalogPage(input as never)).rejects.toThrow();
    expect(api.get).not.toHaveBeenCalled();
  },
);
it("discards a late export after a credential change", async () => {
  let finish!: (v: unknown) => void;
  jest.mocked(api.get).mockReturnValue(
    new Promise((r) => {
      finish = r;
    }),
  );
  const request = readOrderExport();
  storeTokens({
    access_token: "changed143",
    refresh_token: "changed143-refresh",
  });
  finish(body());
  await expect(request).rejects.toThrow();
});
it("builds canonical CSV descriptors and scopes without auxiliary live data or legacy money", () => {
  const exact = {
    ...row(),
    external_id: "=formula",
    created_at: "2026-11-29T02:15:00",
    assignment_review: null,
    assigned_rider_id: "r",
    rider_id: "r",
    assigned_rider: {
      id: "r",
      full_name: "Stored Rider",
      vehicle_plate: "AB143",
      vehicle_type: "MOTO",
    },
  };
  const historical = {
    ...row("h"),
    pricing: null,
    currency: null,
    total: 98765,
    assignment_review: null,
  };
  const query = prepareOrderQuery({ offset: 20, search: "Client" });
  const rows = catalogExportRows(
    [exact, historical] as never,
    "complete",
    query,
    2,
  );
  expect(rows[0]).toMatchObject({
    Rider: "Stored Rider",
    Vehiculo: "MOTO AB143",
    Total_precio: "0.31",
    Offset_consultado: 0,
    Alcance: "Consulta filtrada completa",
    Total_consulta: 2,
    Busqueda: "Client",
  });
  expect(rows[1]).toMatchObject({
    Estado_precio: "No disponible",
    Moneda_precio: "",
    Total_precio: "",
  });
  expect(serializeCSV(rows)).toContain("'=formula");
  expect(serializeCSV(rows)).not.toContain("98765");
  expect(
    catalogExportRows([exact] as never, "page", query, 42)[0],
  ).toMatchObject({
    Offset_consultado: 20,
    Total_consulta: 42,
    Filas_exportadas: 1,
    Alcance: "Página consultada",
  });
});
