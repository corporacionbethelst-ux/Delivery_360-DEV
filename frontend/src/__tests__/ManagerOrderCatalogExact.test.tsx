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
const mockRouter = { push: jest.fn() };
let mockUser = { id: "manager-141", role: "GERENTE" };
jest.mock("next/navigation", () => ({
  useRouter: () => mockRouter,
  usePathname: () => "/manager/operations/orders",
}));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({ user: mockUser }),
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
function mockRows(rows: unknown[]) {
  jest.mocked(api.get).mockImplementation(async (url) => {
    if (!String(url).startsWith("/orders?")) return [];
    const q = new URL(String(url), "http://test").searchParams;
    const offset = Number(q.get("offset")),
      limit = Number(q.get("limit"));
    return rows.slice(offset, offset + limit);
  });
}
beforeEach(() => {
  jest.resetAllMocks();
  mockUser = { id: "manager-141", role: "GERENTE" };
  clearStoredTokens();
  storeTokens({ access_token: "catalog-141", refresh_token: "refresh-141" });
  mockRows([row(1)]);
});
afterEach(() => {
  clearStoredTokens();
});
it("reads beyond the first 100 and offers bounded display pages while exporting the entire filtered result", async () => {
  mockRows(Array.from({ length: 201 }, (_, i) => row(i + 1)));
  render(<Page />);
  await screen.findByText("201 resultados filtrados · 201 órdenes cargadas");
  expect(screen.getAllByRole("article")).toHaveLength(20);
  expect(api.get).toHaveBeenCalledWith("/orders?limit=100&offset=200");
  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  expect(
    screen.getByRole("article", { name: "Orden CATALOG-21" }),
  ).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Exportar" }));
  expect(jest.mocked(downloadCSV).mock.calls[0][0]).toHaveLength(201);
  expect(jest.mocked(downloadCSV).mock.calls[0][0][200]).toMatchObject({
    ID: "CATALOG-201",
    Total_precio: "0.31",
    Moneda_precio: "USD",
    Revision_precio: 2,
    Fecha_registrada: "2026-11-29T02:15:00Z",
    Zona_horaria: "America/Caracas",
  });
  expect(
    jest.mocked(downloadCSV).mock.calls[0][0][200].Fecha_Caracas,
  ).toContain("28/11/2026");
});
it("searches all loaded pages and resets navigation without issuing another API query", async () => {
  mockRows(Array.from({ length: 101 }, (_, i) => row(i + 1)));
  render(<Page />);
  await screen.findByText(/101 resultados filtrados/);
  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  const calls = jest.mocked(api.get).mock.calls.length;
  fireEvent.change(screen.getByLabelText("Buscar órdenes"), {
    target: { value: "CATALOG-101" },
  });
  expect(
    await screen.findByRole("article", { name: "Orden CATALOG-101" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Siguiente" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Anterior" })).toBeDisabled();
  expect(api.get).toHaveBeenCalledTimes(calls);
});
it("supports the collection stage filter and resets page size safely", async () => {
  mockRows(
    Array.from({ length: 51 }, (_, i) =>
      row(i + 1, { status: i === 50 ? "EN_RECOLECCION" : "PENDIENTE" }),
    ),
  );
  render(<Page />);
  await screen.findByText(/51 resultados filtrados/);
  fireEvent.change(screen.getByLabelText("Por página"), {
    target: { value: "50" },
  });
  expect(screen.getAllByRole("article")).toHaveLength(50);
  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  fireEvent.change(screen.getByLabelText("Estado de la orden"), {
    target: { value: "EN_RECOLECCION" },
  });
  expect(screen.getAllByRole("article")).toHaveLength(1);
  expect(screen.getByRole("button", { name: "Anterior" })).toBeDisabled();
});
it("never displays or exports legacy compatibility money as an exact price", async () => {
  mockRows([
    row(1, {
      pricing: null,
      total: 98765,
      total_amount: 98766,
      currency: null,
    }),
  ]);
  render(<Page />);
  const card = await screen.findByRole("article");
  expect(card).toHaveTextContent("Precio no disponible");
  expect(card).not.toHaveTextContent("9876");
  fireEvent.click(screen.getByRole("button", { name: "Exportar" }));
  expect(jest.mocked(downloadCSV).mock.calls[0][0][0]).toMatchObject({
    Estado_precio: "No disponible",
    Total_precio: "",
    Moneda_precio: "",
  });
});
it("shows exact zero and revision separately from missing historical prices", async () => {
  mockRows([
    row(1, {
      subtotal: 0,
      delivery_fee: 0,
      total: 0,
      total_amount: 0,
      pricing: { ...priceOrder([], "0"), revision: 3 },
    }),
  ]);
  render(<Page />);
  const card = await screen.findByRole("article");
  expect(card).toHaveTextContent("Revisión 3");
  expect(card).toHaveTextContent(/0[,.]00/);
  expect(card).not.toHaveTextContent("Precio no disponible");
});
it.each([401, 403])(
  "retires private orders and open assignment review on denied refresh %s",
  async (status) => {
    mockRows([row(1, { assigned_rider_id: "rider-a", rider_id: "rider-b" })]);
    render(<Page />);
    await screen.findByRole("article");
    const refresh = screen.getByRole("button", { name: "Actualizar" });
    fireEvent.click(screen.getByRole("button", { name: "Ver" }));
    expect(
      screen.getByRole("dialog", { name: "Revisión de asignación" }),
    ).toBeInTheDocument();
    // Refresh programmatically exercises a response arriving while another local dialog is open.
    jest.mocked(api.get).mockImplementation(async (url) => {
      if (String(url).startsWith("/orders?"))
        throw { response: { status, data: { detail: "SELECT secret" } } };
      return [];
    });
    fireEvent.click(refresh);
    expect(
      await screen.findByRole("dialog", {
        name: "Revisa la consulta de órdenes",
      }),
    ).toHaveTextContent("datos privados se retiraron");
    expect(
      screen.queryByRole("article", { hidden: true }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("dialog", { name: "Revisión de asignación" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/SELECT secret/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
    expect(screen.getByRole("button", { name: "Exportar" })).toBeDisabled();
  },
);
it("retains an explicitly stale read after a transient error, blocks export and recovers by GET", async () => {
  render(<Page />);
  await screen.findByRole("article");
  jest
    .mocked(api.get)
    .mockRejectedValue({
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
  expect(screen.getByRole("button", { name: "Exportar" })).toBeDisabled();
  expect(
    screen.queryByRole("button", { name: "Asignar" }),
  ).not.toBeInTheDocument();
  mockRows([row(2)]);
  fireEvent.click(screen.getByRole("button", { name: /^Reintentar$/ }));
  expect(
    await screen.findByRole("article", { name: "Orden CATALOG-2" }),
  ).toBeInTheDocument();
  expect(api.post).not.toHaveBeenCalled();
  expect(api.patch).not.toHaveBeenCalled();
});
it("does not export or present partial results when a later server page fails", async () => {
  jest.mocked(api.get).mockImplementation(async (url) => {
    if (!String(url).startsWith("/orders?")) return [];
    if (String(url).includes("offset=0"))
      return Array.from({ length: 100 }, (_, i) => row(i));
    throw new Error("later page secret");
  });
  render(<Page />);
  await screen.findByRole("dialog", { name: "Revisa la consulta de órdenes" });
  expect(
    screen.queryByRole("article", { hidden: true }),
  ).not.toBeInTheDocument();
  expect(downloadCSV).not.toHaveBeenCalled();
});
it("disables export when local filters have no results", async () => {
  render(<Page />);
  await screen.findByRole("article");
  fireEvent.change(screen.getByLabelText("Buscar órdenes"), {
    target: { value: "unmatched" },
  });
  expect(screen.getByRole("button", { name: "Exportar" })).toBeDisabled();
  expect(screen.getByText("No se encontraron órdenes.")).toBeInTheDocument();
});
