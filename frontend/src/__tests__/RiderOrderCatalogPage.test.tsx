import "@testing-library/jest-dom";
import {
  act,
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import Page from "@/app/(dashboard)/rider/my-orders/page";
import { api } from "@/lib/api";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter }));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({ isAuthenticated: true, user: mockUser }),
}));
jest.mock("@/lib/api", () => ({ api: { get: jest.fn() } }));
const mockRouter = { push: jest.fn(), replace: jest.fn() };
let mockUser = { id: "operator", role: "REPARTIDOR" };
const get = jest.mocked(api.get);
const order = (i: number) => ({
  id: `order-${i}`,
  external_id: `REF-${i}`,
  status: "PENDIENTE",
  customer_name: `Client ${i}`,
  delivery_address: "Destination",
  created_at: "2026-11-29T02:00:00",
  assigned_rider_id: "00000000-0000-4000-a000-000000000149",
  rider_id: "00000000-0000-4000-a000-000000000149",
  delivery: null,
  items: [],
  currency: "USD",
  subtotal: 0.3,
  delivery_fee: 0.01,
  total: 0.31,
  total_amount: 0.31,
  pricing: {
    version: 1,
    revision: 3,
    currency: "USD",
    subtotal: "0.30",
    delivery_fee: "0.01",
    total: "0.31",
    items: [{ quantity: "3", unit_price: "0.10", subtotal: "0.30" }],
  },
});
const result = (
  items: unknown[] = [order(1)],
  total = items.length,
  offset = 0,
  limit = 20,
) => ({
  items,
  total,
  limit,
  offset,
  owner_rider_id: "00000000-0000-4000-a000-000000000149",
});
const close = () =>
  fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
const submit = () =>
  fireEvent.click(screen.getByRole("button", { name: "Consultar filtros" }));
beforeEach(() => {
  jest.resetAllMocks();
  mockUser = { id: "operator", role: "REPARTIDOR" };
  clearStoredTokens();
  storeTokens({ access_token: "a", refresh_token: "ra" });
  get.mockResolvedValue(result());
});
afterEach(() => clearStoredTokens());
it("uses the server page, original exact USD and Caracas dates rather than legacy totals", async () => {
  render(<Page />);
  const card = await screen.findByRole("article", { name: "Orden REF-1" });
  expect(get).toHaveBeenCalledWith("/orders/my/page?limit=20&offset=0");
  expect(card).toHaveTextContent("0,31");
  expect(card).toHaveTextContent("Revisión 3");
  expect(card).toHaveTextContent("Destino");
  expect(card).toHaveTextContent("Destination");
  expect(card).toHaveTextContent("28/11/2026, 22:00");
  expect(card).not.toHaveTextContent("99999");
  fireEvent.click(
    within(card).getByRole("button", { name: "Ver detalle REF-1" }),
  );
  expect(mockRouter.push).toHaveBeenCalledWith("/rider/my-orders/order-1");
});
it("keeps the verified page and uses a centered sanitized error after a failed refresh", async () => {
  render(<Page />);
  await screen.findByText("#REF-1");
  get.mockRejectedValueOnce(new Error("private database password"));
  fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Se conserva");
  close();
  expect(screen.getByText("#REF-1")).toBeInTheDocument();
  expect(screen.queryByText(/private database/)).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Ver detalle REF-1" }),
  ).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Ver detalle REF-1" }),
    ).toBeEnabled(),
  );
});
it("navigates over 2000 results without downloading or filtering the complete catalog", async () => {
  get
    .mockResolvedValueOnce(
      result(
        Array.from({ length: 20 }, (_, i) => order(i + 1)),
        2047,
      ),
    )
    .mockResolvedValueOnce(
      result(
        Array.from({ length: 7 }, (_, i) => order(2041 + i)),
        2047,
        2040,
      ),
    );
  render(<Page />);
  await screen.findByText("#REF-1");
  fireEvent.click(screen.getByRole("button", { name: "Última" }));
  await screen.findByText("#REF-2047");
  expect(screen.getByLabelText("Consulta confirmada")).toHaveTextContent(
    "Mostrando 2041–2047 de 2047",
  );
  expect(get).toHaveBeenLastCalledWith("/orders/my/page?limit=20&offset=2040");
  expect(get).toHaveBeenCalledTimes(2);
  expect(screen.queryByText("#REF-1")).not.toBeInTheDocument();
});
it("draft search, status and size never relabel verified results and submit one new server query", async () => {
  render(<Page />);
  await screen.findByText("#REF-1");
  fireEvent.change(screen.getByLabelText("Búsqueda en el servidor"), {
    target: { value: "Remote address" },
  });
  fireEvent.change(screen.getByLabelText("Estado en el servidor"), {
    target: { value: "EN_RECOLECCION" },
  });
  fireEvent.change(screen.getByLabelText("Filas por página"), {
    target: { value: "40" },
  });
  expect(get).toHaveBeenCalledTimes(1);
  expect(screen.getByText("#REF-1")).toBeInTheDocument();
  expect(screen.getByLabelText("Consulta confirmada")).toHaveTextContent(
    "Búsqueda consultada: Sin búsqueda",
  );
  expect(screen.getByRole("button", { name: "Siguiente" })).toBeDisabled();
  get.mockResolvedValueOnce(
    result([{ ...order(201), status: "EN_RECOLECCION" }], 1, 0, 40),
  );
  submit();
  await screen.findByText("#REF-201");
  expect(get).toHaveBeenLastCalledWith(
    "/orders/my/page?limit=40&offset=0&status=EN_RECOLECCION&search=Remote+address",
  );
  expect(screen.getByLabelText("Consulta confirmada")).toHaveTextContent(
    "Búsqueda consultada: Remote address",
  );
});
it("a failed new filter leaves the previous query visible and explicit retry repeats the attempted query", async () => {
  render(<Page />);
  await screen.findByText("#REF-1");
  fireEvent.change(screen.getByLabelText("Búsqueda en el servidor"), {
    target: { value: "Other" },
  });
  get.mockRejectedValueOnce({ response: { status: 503 } });
  submit();
  await screen.findByRole("dialog");
  close();
  expect(screen.getByLabelText("Consulta confirmada")).toHaveTextContent(
    "Búsqueda consultada: Sin búsqueda",
  );
  get.mockResolvedValueOnce(result([order(2)]));
  fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
  await screen.findByText("#REF-2");
  expect(get).toHaveBeenLastCalledWith(
    "/orders/my/page?limit=20&offset=0&search=Other",
  );
});
it("adjusts an offset that is out of range using one corrective GET", async () => {
  get
    .mockResolvedValueOnce(
      result(
        Array.from({ length: 20 }, (_, i) => order(i + 1)),
        41,
      ),
    )
    .mockResolvedValueOnce(result([], 1, 40))
    .mockResolvedValueOnce(result([order(80)]));
  render(<Page />);
  await screen.findByText("#REF-1");
  fireEvent.click(screen.getByRole("button", { name: "Última" }));
  await screen.findByText("#REF-80");
  expect(get.mock.calls.map((c) => c[0])).toEqual([
    "/orders/my/page?limit=20&offset=0",
    "/orders/my/page?limit=20&offset=40",
    "/orders/my/page?limit=20&offset=0",
  ]);
});
it("assignment contradictions are shown for review instead of hiding the complete page", async () => {
  get.mockResolvedValueOnce(
    result([
      {
        ...order(1),
        assigned_rider_id: "00000000-0000-4000-a000-000000000149",
        rider_id: "rider-b",
      },
    ]),
  );
  render(<Page />);
  const card = await screen.findByRole("article", { name: "Orden REF-1" });
  expect(card).toHaveTextContent("Los vínculos de repartidor no coinciden");
  expect(card).toHaveTextContent("0,31");
});
it.each([401, 403, 404])(
  "removes confirmed private data after HTTP%s without claiming zero results",
  async (status) => {
    render(<Page />);
    await screen.findByText("#REF-1");
    get.mockRejectedValueOnce({ response: { status } });
    fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
    await screen.findByRole("dialog");
    close();
    expect(screen.queryByText("#REF-1")).not.toBeInTheDocument();
    expect(screen.getByText("Sin consulta confirmada")).toBeInTheDocument();
    expect(
      screen.queryByText("No se encontraron órdenes"),
    ).not.toBeInTheDocument();
  },
);
it.each([
  { total: true },
  { offset: 20 },
  { limit: 100 },
  { items: [order(1), order(1)], total: 2 },
  { items: [order(1)], total: 20 },
])(
  "rejects malformed HTTP200 metadata/identity without rendering partial rows: %j",
  async (change) => {
    get.mockResolvedValueOnce({ ...result(), ...change });
    render(<Page />);
    await screen.findByRole("dialog");
    expect(screen.queryByText("#REF-1")).not.toBeInTheDocument();
  },
);
it("discards a late continuation after credentials change", async () => {
  let done!: (v: any) => void;
  get
    .mockReturnValueOnce(
      new Promise((resolve) => {
        done = resolve;
      }),
    )
    .mockResolvedValueOnce(result([]));
  render(<Page />);
  await act(async () => {
    storeTokens({ access_token: "b", refresh_token: "rb" });
  });
  await act(async () => {
    done(result());
  });
  expect(screen.queryByText("#REF-1")).not.toBeInTheDocument();
  expect(get).toHaveBeenCalledTimes(2);
});
it("does not begin a page request after credentials are cleared", async () => {
  clearStoredTokens();
  render(<Page />);
  await act(async () => {});
  expect(get).not.toHaveBeenCalled();
});
it.each(["CLIENTE", "AUDITOR", "OPERADOR", "GERENTE", "SUPERADMIN"])(
  "never mounts the page reader for %s",
  (role) => {
    mockUser = { id: "other", role };
    render(<Page />);
    expect(get).not.toHaveBeenCalled();
  },
);
it("legacy money is never reconstructed from Float fields", async () => {
  get.mockResolvedValueOnce(
    result([
      {
        ...order(1),
        pricing: null,
        currency: null,
        total: 99999,
        total_amount: 99999,
      } as any,
    ]),
  );
  render(<Page />);
  const card = await screen.findByRole("article", { name: "Orden REF-1" });
  expect(card).toHaveTextContent("Precio no disponible");
  expect(card).not.toHaveTextContent("99999");
});
it("contradictory monetary data fails the page instead of claiming verified prices", async () => {
  get.mockResolvedValueOnce(result([{ ...order(1), total_amount: 99999 }]));
  render(<Page />);
  await screen.findByRole("dialog");
  expect(screen.queryByText("#REF-1")).not.toBeInTheDocument();
});
