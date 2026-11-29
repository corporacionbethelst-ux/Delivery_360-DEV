import { act, fireEvent, render, screen, within } from "@testing-library/react";
import List from "@/app/(dashboard)/operator/deliveries/page";
import Detail from "@/app/(dashboard)/operator/deliveries/[id]/page";
import { api } from "@/lib/api";
import { deliveryService } from "@/services/delivery.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import {
  deliveryHttp,
  deliveryRow,
} from "../../test-fixtures/delivery-catalog";
let mockUser = { id: "operator-a", role: "OPERADOR" },
  mockId = "delivery-1";
const mockRouter = { replace: jest.fn() };
jest.mock("next/navigation", () => ({
  useRouter: () => mockRouter,
  useParams: () => ({ id: mockId }),
}));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({ user: mockUser, isAuthenticated: true }),
}));
jest.mock("@/lib/api", () => ({ api: { get: jest.fn() } }));
jest.mock("@/services/delivery.service", () => ({
  deliveryService: { getById: jest.fn() },
}));
jest.mock("@/components/orders/OperationalOrderPrice", () => ({
  LinkedDeliveryOrderPrice: ({ orderId, deliveryId }: any) => (
    <div>
      Precio independiente: {orderId}/{deliveryId}
    </div>
  ),
}));
const get = jest.mocked(api.get),
  detail = jest.mocked(deliveryService.getById);
beforeEach(() => {
  jest.resetAllMocks();
  storeTokens({ access_token: "a", refresh_token: "ra" });
  mockUser = { id: "operator-a", role: "OPERADOR" };
  mockId = "delivery-1";
  get.mockImplementation(async (url) => deliveryHttp(url));
  detail.mockResolvedValue(deliveryRow() as never);
});
afterEach(() => clearStoredTokens());
const close = () =>
  fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
it("operator uses real metadata, next page and delivery identity links instead of the first 100 only", async () => {
  render(<List />);
  await screen.findByRole("region", {
    name: "Consulta de entregas confirmada",
  });
  expect(
    screen.getByRole("link", { name: "Ver entrega delivery-1" }),
  ).toHaveAttribute("href", "/operator/deliveries/delivery-1");
  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  await screen.findByRole("row", { name: "Entrega delivery-21" });
  expect(get).toHaveBeenLastCalledWith("/deliveries/page?limit=20&offset=20");
});
it.each([401, 403])(
  "catalog hides confirmed private data after HTTP%s and recovers by explicit read",
  async (status) => {
    render(<List />);
    await screen.findByRole("row", { name: "Entrega delivery-1" });
    get.mockRejectedValueOnce({ response: { status } });
    fireEvent.click(
      screen.getByRole("button", { name: "Actualizar consulta" }),
    );
    await screen.findByRole("dialog");
    expect(screen.queryByText("José Cliente")).not.toBeInTheDocument();
    close();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Reintentar consulta" }),
    );
    await screen.findByRole("row", { name: "Entrega delivery-1" });
  },
);
it("detail shows validated zero duration, false SLA, Venezuela dates and zero coordinates without numeric price", async () => {
  detail.mockResolvedValue({
    ...deliveryRow(),
    current_latitude: 0,
    current_longitude: 0,
    total_amount: 999,
  } as never);
  render(<Detail />);
  const r = await screen.findByRole("region", { name: "Entrega consultada" });
  expect(within(r).getByText("0 min")).toBeInTheDocument();
  expect(within(r).getByText("Fuera de SLA")).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "Abrir ubicación informada" }),
  ).toHaveAttribute("href", "https://www.google.com/maps?q=0,0");
  expect(r).toHaveTextContent("06:00");
  expect(screen.queryByText("999")).not.toBeInTheDocument();
});
it("detail retains last data on transient failure, central modal, explicit GET retry", async () => {
  render(<Detail />);
  await screen.findByRole("region", { name: "Entrega consultada" });
  detail.mockRejectedValueOnce(new Error("private detail"));
  fireEvent.click(screen.getByRole("button", { name: "Actualizar entrega" }));
  await screen.findByRole("dialog");
  expect(screen.queryByText("private detail")).not.toBeInTheDocument();
  close();
  expect(
    screen.getByRole("region", { name: "Entrega consultada" }),
  ).toHaveTextContent("José Cliente");
  expect(screen.getByText(/última lectura confirmada/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Reintentar consulta" }));
  await screen.findByRole("region", { name: "Entrega consultada" });
  expect(detail).toHaveBeenCalledTimes(3);
});
it.each([401, 403])(
  "detail removes all data and linked price on HTTP%s",
  async (status) => {
    render(<Detail />);
    await screen.findByRole("region", { name: "Entrega consultada" });
    detail.mockRejectedValueOnce({ response: { status } });
    fireEvent.click(screen.getByRole("button", { name: "Actualizar entrega" }));
    await screen.findByRole("dialog");
    close();
    expect(
      screen.queryByText(/José Cliente|Precio independiente/),
    ).not.toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Reintentar consulta" }),
    );
    await screen.findByRole("region", { name: "Entrega consultada" });
  },
);
it("cold failure remains distinct from missing or empty and supports retry", async () => {
  detail.mockRejectedValueOnce(new Error("offline"));
  render(<Detail />);
  await screen.findByRole("dialog");
  close();
  expect(
    screen.getByText(/no demuestra que la entrega no exista/),
  ).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Reintentar consulta" }));
  await screen.findByRole("region", { name: "Entrega consultada" });
});
it("late result from previous account is discarded", async () => {
  let done!: (v: any) => void;
  detail.mockReturnValueOnce(
    new Promise((r) => {
      done = r;
    }),
  );
  render(<Detail />);
  await act(async () => {
    mockUser = { id: "operator-b", role: "OPERADOR" };
    storeTokens({ access_token: "b", refresh_token: "rb" });
  });
  await screen.findByRole("region", { name: "Entrega consultada" });
  await act(async () => done(deliveryRow(1, { customer_name: "Old private" })));
  expect(screen.queryByText("Old private")).not.toBeInTheDocument();
});
it.each(["CLIENTE", "AUDITOR", "REPARTIDOR"])(
  "does not read list or detail for %s",
  (role) => {
    mockUser = { id: "x", role };
    render(
      <>
        <List />
        <Detail />
      </>,
    );
    expect(get).not.toHaveBeenCalled();
    expect(detail).not.toHaveBeenCalled();
  },
);
