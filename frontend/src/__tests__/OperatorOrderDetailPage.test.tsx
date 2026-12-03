import { act, fireEvent, render, screen } from "@testing-library/react";
import Page from "@/app/(dashboard)/operator/orders/[id]/page";
import List from "@/app/(dashboard)/operator/orders/page";
import { orderService } from "@/services/order.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
let mockUser = { id: "op-a", role: "OPERADOR" };
let mockId = "order-a";
const mockRouter = { replace: jest.fn(), push: jest.fn() };
jest.mock("next/navigation", () => ({
  useParams: () => ({ id: mockId }),
  useRouter: () => mockRouter,
}));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({ isAuthenticated: true, user: mockUser }),
}));
jest.mock("@/services/order.service", () => ({
  orderService: { getById: jest.fn(), getAll: jest.fn() },
}));
jest.mock("@/services/order-catalog-page.service", () => ({
  readOrderCatalogPage: jest.fn(),
}));
import { readOrderCatalogPage } from "@/services/order-catalog-page.service";
const order = () => ({
  id: "order-a",
  external_id: "REF-139",
  status: "ASIGNADO",
  customer_name: "Client",
  assigned_rider_id: "rider-a",
  assigned_rider: { id: "rider-a", full_name: "Rider" },
  delivery: { id: "delivery-a", order_id: "order-a", rider_id: "rider-a" },
  created_at: "2026-11-29T02:00:00",
  delivery_address: "Destination",
  pricing: null,
});
const get = jest.mocked(orderService.getById),
  all = jest.mocked(readOrderCatalogPage);
beforeEach(() => {
  jest.resetAllMocks();
  mockUser = { id: "op-a", role: "OPERADOR" };
  mockId = "order-a";
  storeTokens({ access_token: "a", refresh_token: "ra" });
  get.mockResolvedValue(order() as never);
  all.mockResolvedValue({
    items: [order()],
    total: 1,
    limit: 20,
    offset: 0,
  } as never);
});
afterEach(() => clearStoredTokens());
const close = () =>
  fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
it("replaces broken profile navigation, verifies delivery link and Caracas date crossing midnight", async () => {
  render(<Page />);
  const region = await screen.findByRole("region", {
    name: "Orden consultada",
  });
  expect(region).toHaveTextContent("28/11/2026, 22:00");
  expect(
    screen.getByRole("link", { name: "Consultar mapa operativo" }),
  ).toHaveAttribute("href", "/operator/live-map");
  expect(
    screen.getByRole("link", { name: "Ver entrega vinculada" }),
  ).toHaveAttribute("href", "/operator/deliveries/delivery-a");
  expect(
    screen.queryByRole("link", { name: "Ver Perfil" }),
  ).not.toBeInTheDocument();
  expect(region).toHaveTextContent("proceso operativo");
});
it("retains confirmed detail on transient failure and explicitly retries", async () => {
  render(<Page />);
  await screen.findByRole("region", { name: "Orden consultada" });
  get.mockRejectedValueOnce(new Error("private failure"));
  fireEvent.click(screen.getByRole("button", { name: "Actualizar orden" }));
  await screen.findByRole("dialog");
  close();
  expect(
    screen.getByRole("region", { name: "Orden consultada" }),
  ).toHaveTextContent("Client");
  expect(screen.queryByText("private failure")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
  await screen.findByRole("region", { name: "Orden consultada" });
  expect(get).toHaveBeenCalledTimes(3);
});
it.each([401, 403])(
  "removes private detail and price after HTTP%s",
  async (status) => {
    render(<Page />);
    await screen.findByRole("region", { name: "Orden consultada" });
    get.mockRejectedValueOnce({ response: { status } });
    fireEvent.click(screen.getByRole("button", { name: "Actualizar orden" }));
    await screen.findByRole("dialog");
    close();
    expect(screen.queryByText("Client")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Orden consultada" }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await screen.findByRole("region", { name: "Orden consultada" });
  },
);
it.each([401, 403])(
  "catalog clears its confirmed rows after HTTP%s without claiming empty results",
  async (status) => {
    render(<List />);
    await screen.findByText("#REF-139");
    all.mockRejectedValueOnce({ response: { status } });
    fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
    await screen.findByRole("dialog");
    close();
    expect(screen.queryByText("#REF-139")).not.toBeInTheDocument();
    expect(screen.getByText("Consulta no disponible")).toBeInTheDocument();
  },
);
it("discards late detail after route change", async () => {
  let done!: (v: any) => void;
  get.mockReturnValueOnce(new Promise((r) => (done = r)));
  const view = render(<Page />);
  mockId = "order-b";
  get.mockResolvedValue({
    ...order(),
    id: "order-b",
    delivery: null,
    assigned_rider_id: null,
    assigned_rider: null,
    customer_name: "New",
  } as never);
  view.rerender(<Page />);
  await screen.findByText("New");
  await act(async () => done(order()));
  expect(screen.queryByText("Client")).not.toBeInTheDocument();
});
it.each(["CLIENTE", "AUDITOR", "REPARTIDOR"])(
  "never mounts order readers for %s",
  (role) => {
    mockUser = { id: "other", role };
    render(
      <>
        <Page />
        <List />
      </>,
    );
    expect(get).not.toHaveBeenCalled();
    expect(all).not.toHaveBeenCalled();
  },
);
