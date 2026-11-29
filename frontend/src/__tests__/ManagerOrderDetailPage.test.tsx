import {
  act,
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/operations/orders/[id]/page";
import { orderService } from "@/services/order.service";
import { riderService } from "@/services/rider.service";
import { priceOrder } from "@/lib/order-pricing";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import {
  readAssignmentIntent,
  saveAssignmentIntent,
} from "@/lib/manager-order-assignment";
let mockUser = { id: "manager", role: "GERENTE" };
const mockRouter = { replace: jest.fn() };
jest.mock("next/navigation", () => ({
  useParams: () => ({ id: "o" }),
  useRouter: () => mockRouter,
}));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({ user: mockUser, isAuthenticated: true }),
}));
jest.mock("@/services/order.service", () => ({
  orderService: {
    getById: jest.fn(),
    assignRider: jest.fn(),
    assignRiderAuto: jest.fn(),
  },
}));
jest.mock("@/services/rider.service", () => ({
  riderService: { listRiders: jest.fn() },
}));
jest.mock("@/components/orders/CustomerCollectionsPanel", () => ({
  CustomerCollectionsPanel: () => <div>Collections preserved</div>,
}));
jest.mock("@/components/orders/CustomerRefundsPanel", () => ({
  CustomerRefundsPanel: () => <div>Refunds preserved</div>,
}));
jest.mock("@/components/orders/OrderCurrencyQuotePanel", () => ({
  OrderCurrencyQuotePanel: () => <div>Quote preserved</div>,
}));
const get = jest.mocked(orderService.getById),
  assign = jest.mocked(orderService.assignRider),
  auto = jest.mocked(orderService.assignRiderAuto),
  riders = jest.mocked(riderService.listRiders);
const order = (change: Record<string, unknown> = {}) => ({
  id: "o",
  external_id: "EXACT-140",
  status: "PENDIENTE",
  assigned_rider_id: null,
  customer_name: "Client",
  delivery_address: "Destination",
  pickup_lat: 0,
  pickup_lng: 0,
  currency: "USD",
  pricing: {
    ...priceOrder(
      [{ product_name: "Exact product", quantity: "3", unit_price: "0.10" }],
      "0.01",
    ),
    revision: 4,
  },
  total: 999,
  items: [{ product_name: "Wrong product", unit_price: 888, quantity: 2 }],
  ...change,
});
const assigned = () =>
  order({
    status: "ASIGNADO",
    assigned_rider_id: "r",
    assigned_rider: { id: "r", full_name: "Server Rider" },
    delivery: { id: "d", order_id: "o", rider_id: "r", status: "INICIADA" },
  });
beforeEach(() => {
  jest.resetAllMocks();
  sessionStorage.clear();
  clearStoredTokens();
  storeTokens({ access_token: "a", refresh_token: "ra" });
  mockUser = { id: "manager", role: "GERENTE" };
  get.mockResolvedValue(order() as never);
  riders.mockResolvedValue([
    { id: "r", status: "ACTIVO", first_name: "Rider" },
  ] as never);
  assign.mockResolvedValue(assigned() as never);
});
afterEach(() => {
  clearStoredTokens();
  jest.restoreAllMocks();
});
const ready = async () => {
  await screen.findByText("USD 0,31");
  await screen.findByRole("combobox", { name: "Seleccionar Repartidor" });
};
const closeError = async (title = "Revisa la asignación") => {
  const dialog = await screen.findByRole("dialog", { name: title });
  fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar" }));
};
async function propose() {
  await ready();
  fireEvent.change(
    screen.getByRole("combobox", { name: "Seleccionar Repartidor" }),
    { target: { value: "r" } },
  );
  fireEvent.click(screen.getByRole("button", { name: "Revisar asignación" }));
}
const confirm = () =>
  fireEvent.click(
    within(
      screen.getByRole("dialog", { name: "Confirmar asignación" }),
    ).getByRole("button", { name: "Confirmar asignación" }),
  );
it("uses versioned prices/items, preserves financial modules and valid zero coordinates", async () => {
  render(<Page />);
  await ready();
  expect(screen.getByText("Exact product")).toBeInTheDocument();
  expect(screen.queryByText(/Wrong product|999|1776/)).not.toBeInTheDocument();
  expect(screen.getByText("Coordenadas de recogida: 0, 0")).toBeInTheDocument();
  expect(screen.getByText("Collections preserved")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Editar Orden" })).toHaveAttribute(
    "href",
    "/manager/operations/orders/o/edit",
  );
});
it("a failed rider catalog cannot hide the confirmed order or its exact price", async () => {
  riders.mockRejectedValueOnce(new Error("private error"));
  render(<Page />);
  await screen.findByText("USD 0,31");
  await closeError();
  expect(
    screen.getByRole("region", { name: "Orden consultada" }),
  ).toHaveTextContent("Client");
  fireEvent.click(
    screen.getByRole("button", { name: "Reintentar repartidores" }),
  );
  await screen.findByRole("combobox");
  expect(riders).toHaveBeenCalledTimes(2);
});
it("records one durable intent before PATCH and accepts only the verified canonical acknowledgement", async () => {
  assign.mockImplementation(async () => {
    expect(readAssignmentIntent("manager", "o").intent?.rider).toBe("r");
    return assigned() as never;
  });
  render(<Page />);
  await propose();
  expect(assign).not.toHaveBeenCalled();
  confirm();
  await screen.findByText("Server Rider");
  expect(assign).toHaveBeenCalledTimes(1);
  expect(readAssignmentIntent("manager", "o").intent).toBeNull();
  expect(
    screen.queryByRole("region", { name: "Asignación pendiente de revisión" }),
  ).not.toBeInTheDocument();
});
it("lost acknowledgement survives remount, never replays PATCH and requires GET plus explicit local closure", async () => {
  assign.mockRejectedValueOnce(new Error("lost reply"));
  const view = render(<Page />);
  await propose();
  confirm();
  await closeError();
  expect(readAssignmentIntent("manager", "o").intent).not.toBeNull();
  view.unmount();
  get.mockResolvedValue(assigned() as never);
  render(<Page />);
  const pending = await screen.findByRole("region", {
    name: "Asignación pendiente de revisión",
  });
  expect(assign).toHaveBeenCalledTimes(1);
  expect(
    within(pending).getByRole("button", {
      name: "Cerrar recordatorio tras revisar",
    }),
  ).toBeDisabled();
  fireEvent.click(
    within(pending).getByRole("button", {
      name: "Consultar asignación actual",
    }),
  );
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Cerrar recordatorio tras revisar" }),
    ).toBeEnabled(),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Cerrar recordatorio tras revisar" }),
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Ya revisé; cerrar recordatorio" }),
  );
  await waitFor(() =>
    expect(readAssignmentIntent("manager", "o").intent).toBeNull(),
  );
  expect(assign).toHaveBeenCalledTimes(1);
});
it("keeps pending review when the manual acknowledgement is contradictory", async () => {
  assign.mockResolvedValueOnce(order({ status: "ENTREGADO" }) as never);
  render(<Page />);
  await propose();
  confirm();
  await closeError();
  expect(
    screen.getByRole("region", { name: "Asignación pendiente de revisión" }),
  ).toBeInTheDocument();
  expect(screen.queryByText("Server Rider")).not.toBeInTheDocument();
});
it("automatic acknowledgement is followed by GET before marking the result confirmed", async () => {
  auto.mockResolvedValue({
    order_id: "o",
    assigned_rider: { id: "r", name: "ACK name", distance_km: 0 },
    message: "ok",
    other_candidates: 0,
  });
  render(<Page />);
  await ready();
  get.mockResolvedValue(assigned() as never);
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar asignación automática" }),
  );
  confirm();
  await screen.findByText("Server Rider");
  expect(auto).toHaveBeenCalledTimes(1);
  expect(get).toHaveBeenCalledTimes(2);
  expect(readAssignmentIntent("manager", "o").intent).toBeNull();
  expect(screen.queryByText("ACK name")).not.toBeInTheDocument();
});
it("storage failure blocks a mutation before it can reach the server", async () => {
  render(<Page />);
  await propose();
  jest.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw Error("quota");
  });
  confirm();
  await closeError();
  expect(assign).not.toHaveBeenCalled();
  expect(auto).not.toHaveBeenCalled();
});
it("rapid double confirmation causes one request", async () => {
  let done!: (v: any) => void;
  assign.mockReturnValue(new Promise((r) => (done = r)));
  render(<Page />);
  await propose();
  confirm();
  const button = screen.getByRole("button", { name: "Comprobando envío…" });
  fireEvent.click(button);
  expect(assign).toHaveBeenCalledTimes(1);
  await act(async () => done(assigned()));
  await screen.findByText("Server Rider");
});
it("a pending marker replaced during recovery is not cleared or treated as the original request", async () => {
  saveAssignmentIntent({
    version: 1,
    owner: "manager",
    order: "o",
    key: "old",
    mode: "manual",
    rider: "r",
  });
  render(<Page />);
  await screen.findByRole("region", {
    name: "Asignación pendiente de revisión",
  });
  let done!: (v: any) => void;
  get.mockReturnValueOnce(new Promise((r) => (done = r)));
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar asignación actual" }),
  );
  sessionStorage.setItem(
    "delivery360-manager-assignment-v1:manager:o",
    JSON.stringify({
      version: 1,
      owner: "manager",
      order: "o",
      key: "new",
      mode: "auto",
      rider: null,
    }),
  );
  await act(async () => done(assigned()));
  expect(
    screen.getByRole("button", { name: "Cerrar recordatorio tras revisar" }),
  ).toBeDisabled();
  expect(readAssignmentIntent("manager", "o").intent?.key).toBe("new");
});
it.each([401, 403])(
  "removes private order and financial children after HTTP%s",
  async (status) => {
    render(<Page />);
    await ready();
    get.mockRejectedValueOnce({ response: { status } });
    fireEvent.click(screen.getByRole("button", { name: "Actualizar orden" }));
    await closeError("Revisa la consulta de órdenes");
    expect(screen.queryByText("USD 0,31")).not.toBeInTheDocument();
    expect(screen.queryByText("Collections preserved")).not.toBeInTheDocument();
  },
);
it.each(["OPERADOR", "REPARTIDOR", "CLIENTE", "AUDITOR"])(
  "never mounts manager readers or actions for %s",
  (role) => {
    mockUser = { id: "other", role };
    render(<Page />);
    expect(get).not.toHaveBeenCalled();
    expect(riders).not.toHaveBeenCalled();
    expect(assign).not.toHaveBeenCalled();
  },
);
it("a denied assignment hides the order and financial modules while preserving the uncertain marker", async () => {
  assign.mockRejectedValueOnce({ response: { status: 403 } });
  render(<Page />);
  await propose();
  confirm();
  await closeError("Revisa la consulta de órdenes");
  expect(screen.queryByText("USD 0,31")).not.toBeInTheDocument();
  expect(screen.queryByText("Collections preserved")).not.toBeInTheDocument();
  expect(readAssignmentIntent("manager", "o").intent).not.toBeNull();
});
it("a late acknowledgement from another account cannot populate the new account or clear its reminder", async () => {
  let done!: (v: any) => void;
  assign.mockReturnValueOnce(new Promise((r) => (done = r)));
  render(<Page />);
  await propose();
  confirm();
  await act(async () => {
    mockUser = { id: "manager-b", role: "GERENTE" };
    storeTokens({ access_token: "b", refresh_token: "rb" });
  });
  await screen.findByText("USD 0,31");
  await act(async () => done(assigned()));
  expect(screen.queryByText("Server Rider")).not.toBeInTheDocument();
  expect(readAssignmentIntent("manager", "o").intent).not.toBeNull();
  expect(readAssignmentIntent("manager-b", "o").intent).toBeNull();
});
it("a reminder removed during GET cannot silently unlock another assignment", async () => {
  saveAssignmentIntent({
    version: 1,
    owner: "manager",
    order: "o",
    key: "original",
    mode: "manual",
    rider: "r",
  });
  render(<Page />);
  await screen.findByRole("region", {
    name: "Asignación pendiente de revisión",
  });
  let done!: (v: any) => void;
  get.mockReturnValueOnce(new Promise((r) => (done = r)));
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar asignación actual" }),
  );
  sessionStorage.removeItem("delivery360-manager-assignment-v1:manager:o");
  await act(async () => done(order()));
  expect(
    screen.getByRole("region", { name: "Asignación pendiente de revisión" }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Cerrar recordatorio tras revisar" }),
  ).toBeDisabled();
  expect(assign).not.toHaveBeenCalled();
});
