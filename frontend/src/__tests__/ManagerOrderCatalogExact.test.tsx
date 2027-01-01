import "@testing-library/jest-dom";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/operations/orders/page";
import { api } from "@/lib/api";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { downloadCSV } from "@/lib/csv-export";
import { priceOrder } from "@/lib/order-pricing";
const mockRouter = { push: jest.fn(), replace: jest.fn() };
let mockUser = { id: "manager143", role: "GERENTE" };
jest.mock("next/navigation", () => ({
  useRouter: () => mockRouter,
  usePathname: () => "/manager/operations/orders",
}));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({ user: mockUser, isAuthenticated: true }),
}));
jest.mock("@/lib/csv-export", () => ({ downloadCSV: jest.fn(() => true) }));
jest.mock("@/lib/api", () => ({
  api: { get: jest.fn(), post: jest.fn(), patch: jest.fn() },
}));
const row = (i: number, extra = {}) => ({
  id: `order-${i}`,
  external_id: `CATALOG-${i}`,
  status: "PENDIENTE",
  customer_name: `Cliente ${i}`,
  delivery_address: "Destino",
  priority: "NORMAL",
  created_at: "2026-11-29T02:15:00",
  assigned_rider_id: null,
  rider_id: null,
  delivery: null,
  currency: "USD",
  subtotal: 0.3,
  delivery_fee: 0.01,
  total: 0.31,
  total_amount: 0.31,
  items: [],
  pricing: {
    ...priceOrder([{ quantity: "3", unit_price: "0.10" }], "0.01"),
    revision: 2,
  },
  ...extra,
});
function envelope(url: string, rows: ReturnType<typeof row>[]) {
  const q = new URL(url, "http://test").searchParams,
    search = q.get("search")?.toLowerCase();
  const filtered = rows.filter(
    (r) =>
      (!q.get("status") || q.get("status") === r.status) &&
      (!search ||
        [r.id, r.external_id, r.customer_name, r.delivery_address].some((v) =>
          v.toLowerCase().includes(search),
        )),
  );
  const complete = url.startsWith("/orders/export-snapshot"),
    limit = complete ? 1000 : Number(q.get("limit")),
    offset = complete ? 0 : Number(q.get("offset"));
  if (complete && filtered.length > 1000) throw { response: { status: 409 } };
  return {
    items: filtered.slice(offset, offset + limit),
    total: filtered.length,
    limit,
    offset,
    ...(complete ? { scope: "complete_filtered_query" } : {}),
  };
}
function mockRows(rows: ReturnType<typeof row>[]) {
  jest
    .mocked(api.get)
    .mockImplementation(async (url) =>
      String(url).startsWith("/orders/") ? envelope(String(url), rows) : [],
    );
}
const apply = () =>
  fireEvent.click(screen.getByRole("button", { name: "Consultar filtros" }));
const search = (value: string) => {
  fireEvent.change(screen.getByLabelText("Buscar órdenes"), {
    target: { value },
  });
  apply();
};
const cards = () => screen.getAllByRole("article");
beforeEach(() => {
  sessionStorage.clear();
  jest.resetAllMocks();
  jest.mocked(downloadCSV).mockReturnValue(true);
  mockUser = { id: "manager143", role: "GERENTE" };
  clearStoredTokens();
  storeTokens({ access_token: "catalog143", refresh_token: "refresh143" });
  mockRows([row(1)]);
});
afterEach(() => clearStoredTokens());
it("requests only one server page and exports a complete fresh query independently of the visible page", async () => {
  mockRows(Array.from({ length: 201 }, (_, i) => row(i + 1)));
  render(<Page />);
  await screen.findByText("201 órdenes en la consulta · 20 en esta página");
  expect(cards()).toHaveLength(20);
  expect(api.get).toHaveBeenCalledWith("/orders/page?limit=20&offset=0", { signal: expect.any(AbortSignal) });
  expect(
    jest
      .mocked(api.get)
      .mock.calls.filter(([u]) => String(u).startsWith("/orders/")).length,
  ).toBe(1);
  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  await screen.findByRole("article", { name: "Orden CATALOG-21" });
  fireEvent.click(screen.getByRole("button", { name: "Exportar consulta" }));
  await waitFor(() => expect(downloadCSV).toHaveBeenCalledTimes(1));
  const data = jest.mocked(downloadCSV).mock.calls[0][0];
  expect(data).toHaveLength(201);
  expect(api.get).toHaveBeenCalledWith("/orders/export-snapshot", { signal: expect.any(AbortSignal) });
  expect(data[200]).toMatchObject({
    ID: "CATALOG-201",
    Total_precio: "0.31",
    Moneda_precio: "USD",
    Revision_precio: 2,
    Fecha_registrada: "2026-11-29T02:15:00Z",
    Zona_horaria: "America/Caracas",
    Alcance: "Consulta filtrada completa",
    Total_consulta: 201,
    Offset_consultado: 0,
  });
  expect(data[200].Fecha_Caracas).toContain("28/11/2026");
}, 15000);
it("can reach beyond 1000 orders and export that page without downloading a truncated full query", async () => {
  mockRows(Array.from({ length: 1027 }, (_, i) => row(i + 1)));
  render(<Page />);
  await screen.findByText(/1027 órdenes en la consulta/);
  fireEvent.click(screen.getByRole("button", { name: "Última" }));
  await screen.findByRole("article", { name: "Orden CATALOG-1027" });
  expect(cards()).toHaveLength(7);
  expect(api.get).toHaveBeenCalledWith("/orders/page?limit=20&offset=1020", { signal: expect.any(AbortSignal) });
  fireEvent.click(screen.getByRole("button", { name: "Exportar página" }));
  expect(downloadCSV).toHaveBeenCalledTimes(1);
  expect(jest.mocked(downloadCSV).mock.calls[0][0]).toHaveLength(7);
  expect(jest.mocked(downloadCSV).mock.calls[0][0][0]).toMatchObject({
    Alcance: "Página consultada",
    Offset_consultado: 1020,
    Total_consulta: 1027,
  });
  fireEvent.click(screen.getByRole("button", { name: "Exportar consulta" }));
  const modal = await screen.findByRole("dialog", {
    name: "Revisa la consulta de órdenes",
  });
  expect(modal).toHaveTextContent("supera 1.000");
  expect(downloadCSV).toHaveBeenCalledTimes(1);
  fireEvent.click(within(modal).getByRole("button", { name: "Cerrar" }));
  expect(cards()).toHaveLength(7);
  expect(screen.getByRole("button", { name: "Exportar página" })).toBeEnabled();
});
it("keeps draft filters explicit, blocks old exports and searches the server across all pages", async () => {
  mockRows(Array.from({ length: 201 }, (_, i) => row(i + 1)));
  render(<Page />);
  await screen.findByRole("article", { name: "Orden CATALOG-1" });
  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  await screen.findByRole("article", { name: "Orden CATALOG-21" });
  const n = jest.mocked(api.get).mock.calls.length;
  fireEvent.change(screen.getByLabelText("Buscar órdenes"), {
    target: { value: "CATALOG-201" },
  });
  expect(
    screen.getByText(/Filtros pendientes de consultar/),
  ).toBeInTheDocument();
  expect(api.get).toHaveBeenCalledTimes(n);
  expect(
    screen.getByRole("button", { name: "Exportar consulta" }),
  ).toBeDisabled();
  expect(
    screen.queryByRole("button", { name: "Asignar" }),
  ).not.toBeInTheDocument();
  apply();
  await screen.findByRole("article", { name: "Orden CATALOG-201" });
  expect(cards()).toHaveLength(1);
  expect(api.get).toHaveBeenCalledWith(
    "/orders/page?limit=20&offset=0&search=CATALOG-201", { signal: expect.any(AbortSignal) });
  expect(screen.getByRole("button", { name: "Anterior" })).toBeDisabled();
});
it("changes page size through a server read and applies the collection stage filter from offset zero", async () => {
  mockRows(
    Array.from({ length: 51 }, (_, i) =>
      row(i + 1, { status: i === 50 ? "EN_RECOLECCION" : "PENDIENTE" }),
    ),
  );
  render(<Page />);
  await screen.findByText(/51 órdenes en la consulta/);
  fireEvent.change(screen.getByLabelText("Por página"), {
    target: { value: "50" },
  });
  await waitFor(() => expect(cards()).toHaveLength(50));
  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  await screen.findByRole("article", { name: "Orden CATALOG-51" });
  fireEvent.change(screen.getByLabelText("Estado de la orden"), {
    target: { value: "EN_RECOLECCION" },
  });
  apply();
  await screen.findByText("1 orden en la consulta · 1 en esta página");
  expect(cards()).toHaveLength(1);
  expect(api.get).toHaveBeenCalledWith(
    "/orders/page?limit=50&offset=0&status=EN_RECOLECCION", { signal: expect.any(AbortSignal) });
}, 15000);
it("preserves historical rows without exporting compatibility money and preserves exact zero", async () => {
  mockRows([
    row(1, {
      pricing: null,
      total: 98765,
      total_amount: 98766,
      currency: null,
    }),
    row(2, {
      subtotal: 0,
      delivery_fee: 0,
      total: 0,
      total_amount: 0,
      pricing: { ...priceOrder([], "0"), revision: 3 },
    }),
  ]);
  render(<Page />);
  await screen.findByRole("article", { name: "Orden CATALOG-1" });
  expect(
    screen.getByRole("article", { name: "Orden CATALOG-1" }),
  ).toHaveTextContent("Precio no disponible");
  expect(
    screen.getByRole("article", { name: "Orden CATALOG-2" }),
  ).toHaveTextContent("Revisión 3");
  fireEvent.click(screen.getByRole("button", { name: "Exportar consulta" }));
  await waitFor(() => expect(downloadCSV).toHaveBeenCalled());
  const data = jest.mocked(downloadCSV).mock.calls[0][0];
  expect(data[0]).toMatchObject({
    Estado_precio: "No disponible",
    Total_precio: "",
    Moneda_precio: "",
  });
  expect(data[1]).toMatchObject({ Total_precio: "0.00", Revision_precio: 3 });
});
it.each([401, 403])(
  "retires private cards and review dialogs on a denied refresh %s",
  async (status) => {
    mockRows([row(1, { assigned_rider_id: "a", rider_id: "b" })]);
    render(<Page />);
    await screen.findByRole("article");
    const refresh = screen.getByRole("button", { name: "Actualizar" });
    fireEvent.click(screen.getByRole("button", { name: "Ver" }));
    jest.mocked(api.get).mockImplementation(async (u) => {
      if (String(u).startsWith("/orders/"))
        throw { response: { status, data: { detail: "SELECT secret" } } };
      return [];
    });
    fireEvent.click(refresh);
    const modal = await screen.findByRole("dialog", {
      name: "Revisa la consulta de órdenes",
    });
    expect(modal).toHaveTextContent("datos privados se retiraron");
    expect(
      screen.queryByRole("article", { hidden: true }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("dialog", { name: "Revisión de asignación" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/SELECT secret/)).not.toBeInTheDocument();
  },
);
it("retains labeled stale data after a transient page failure, blocks changes and recovers by GET", async () => {
  render(<Page />);
  await screen.findByRole("article");
  jest.mocked(api.get).mockRejectedValue({
    response: { status: 503, data: { detail: "SQL password" } },
  });
  fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
  const modal = await screen.findByRole("dialog", {
    name: "Revisa la consulta de órdenes",
  });
  expect(modal).toHaveTextContent("HTTP 503");
  expect(modal).not.toHaveTextContent("password");
  fireEvent.click(within(modal).getByRole("button", { name: "Cerrar" }));
  expect(
    screen.getByText(/Se conserva la lectura anterior/),
  ).toBeInTheDocument();
  expect(screen.getByRole("article")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Exportar consulta" }),
  ).toBeDisabled();
  mockRows([row(2)]);
  fireEvent.click(screen.getByRole("button", { name: /^Reintentar$/ }));
  await screen.findByRole("article", { name: "Orden CATALOG-2" });
  expect(api.post).not.toHaveBeenCalled();
  expect(api.patch).not.toHaveBeenCalled();
});
it("does not turn a failed later page into a partial complete export", async () => {
  mockRows(Array.from({ length: 101 }, (_, i) => row(i + 1)));
  render(<Page />);
  await screen.findByText(/101 órdenes en la consulta/);
  jest.mocked(api.get).mockRejectedValue(new Error("later private failure"));
  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  await screen.findByRole("dialog", { name: "Revisa la consulta de órdenes" });
  fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
  expect(cards()).toHaveLength(20);
  expect(
    screen.getByRole("button", { name: "Exportar consulta" }),
  ).toBeDisabled();
  expect(downloadCSV).not.toHaveBeenCalled();
});
it("provides explicit recovery for an out-of-range page after concurrent removals", async () => {
  mockRows(Array.from({ length: 45 }, (_, i) => row(i + 1)));
  render(<Page />);
  await screen.findByText(/45 órdenes en la consulta/);
  mockRows([row(1)]);
  fireEvent.click(screen.getByRole("button", { name: "Última" }));
  await screen.findByText(/La página ya no contiene órdenes/);
  expect(screen.getByText(/Página fuera de rango/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Primera" }));
  await screen.findByRole("article", { name: "Orden CATALOG-1" });
});
it("applies empty-result search explicitly and disables empty exports", async () => {
  render(<Page />);
  await screen.findByRole("article");
  search("unmatched");
  await screen.findByText("No se encontraron órdenes.");
  expect(
    screen.getByRole("button", { name: "Exportar consulta" }),
  ).toBeDisabled();
  expect(
    screen.getByRole("button", { name: "Exportar página" }),
  ).toBeDisabled();
});
it("exports a fresh count instead of pretending the page count is a frozen whole-query snapshot", async () => {
  mockRows([row(1)]);
  render(<Page />);
  await screen.findByRole("article");
  mockRows([row(1), row(2)]);
  fireEvent.click(screen.getByRole("button", { name: "Exportar consulta" }));
  await waitFor(() => expect(downloadCSV).toHaveBeenCalled());
  expect(jest.mocked(downloadCSV).mock.calls[0][0]).toHaveLength(2);
  expect(
    await screen.findByText(/Consulta completa exportada: 2 órdenes/),
  ).toBeInTheDocument();
});
it("rejects a contradictory partial whole-query response without hiding the current page", async () => {
  render(<Page />);
  await screen.findByRole("article");
  jest.mocked(api.get).mockResolvedValue({
    items: [row(1)],
    total: 2,
    limit: 1000,
    offset: 0,
    scope: "complete_filtered_query",
  });
  fireEvent.click(screen.getByRole("button", { name: "Exportar consulta" }));
  const modal = await screen.findByRole("dialog", {
    name: "Revisa la consulta de órdenes",
  });
  expect(modal).toHaveTextContent("No se descargó una consulta parcial");
  expect(downloadCSV).not.toHaveBeenCalled();
  fireEvent.click(within(modal).getByRole("button", { name: "Cerrar" }));
  expect(cards()).toHaveLength(1);
});
it("locks duplicate export clicks and drops a late result after unmount", async () => {
  const view = render(<Page />);
  await screen.findByRole("article");
  let finish!: (v: unknown) => void;
  jest.mocked(api.get).mockReturnValue(
    new Promise((r) => {
      finish = r;
    }),
  );
  const button = screen.getByRole("button", { name: "Exportar consulta" });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(
    jest
      .mocked(api.get)
      .mock.calls.filter(([u]) =>
        String(u).startsWith("/orders/export-snapshot"),
      ),
  ).toHaveLength(1);
  view.unmount();
  await act(async () =>
    finish({
      items: [row(1)],
      total: 1,
      limit: 1000,
      offset: 0,
      scope: "complete_filtered_query",
    }),
  );
  expect(downloadCSV).not.toHaveBeenCalled();
});
it("drops an export belonging to prior credentials", async () => {
  render(<Page />);
  await screen.findByRole("article");
  let finish!: (v: unknown) => void;
  const pending = new Promise((r) => {
    finish = r;
  });
  jest
    .mocked(api.get)
    .mockImplementation(async (u) =>
      String(u).startsWith("/orders/export-snapshot")
        ? pending
        : String(u).startsWith("/orders/page")
          ? envelope(String(u), [row(2)])
          : [],
    );
  fireEvent.click(screen.getByRole("button", { name: "Exportar consulta" }));
  act(() =>
    storeTokens({ access_token: "other143", refresh_token: "other-refresh" }),
  );
  await screen.findByRole("article", { name: "Orden CATALOG-2" });
  await act(async () =>
    finish({
      items: [row(1)],
      total: 1,
      limit: 1000,
      offset: 0,
      scope: "complete_filtered_query",
    }),
  );
  expect(downloadCSV).not.toHaveBeenCalled();
});
it("retires the page when a whole-query export is denied", async () => {
  render(<Page />);
  await screen.findByRole("article");
  jest.mocked(api.get).mockRejectedValue({
    response: { status: 403, data: { detail: "private" } },
  });
  fireEvent.click(screen.getByRole("button", { name: "Exportar consulta" }));
  await screen.findByRole("dialog", { name: "Revisa la consulta de órdenes" });
  expect(
    screen.queryByRole("article", { hidden: true }),
  ).not.toBeInTheDocument();
  expect(downloadCSV).not.toHaveBeenCalled();
});
