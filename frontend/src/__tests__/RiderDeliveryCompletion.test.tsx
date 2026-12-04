import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import Page from "@/app/(dashboard)/rider/my-orders/[id]/page";
import { orderService } from "@/services/order.service";
import { deliveryService } from "@/services/delivery.service";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
import { showAlert, toast } from "@/lib/feedback";
let mockId = "order-a",
  mockUser = { id: "user-rider", role: "REPARTIDOR" };
const mockRouter = { replace: jest.fn(), push: jest.fn() };
const mockConfirmations: Array<{
  open: boolean;
  confirm: (code: string) => void;
}> = [];
jest.mock("next/navigation", () => ({
  useParams: () => ({ id: mockId }),
  useRouter: () => mockRouter,
}));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({ isAuthenticated: true, user: mockUser }),
}));
jest.mock("@/services/order.service", () => ({
  orderService: { getById: jest.fn() },
}));
jest.mock("@/services/delivery.service", () => ({
  deliveryService: { updateStatus: jest.fn(), failDelivery: jest.fn() },
}));
jest.mock("@/services/delivery-bonus-exact.service", () => ({
  deliveryBonusService: {
    read: jest.fn().mockRejectedValue(new Error("unavailable")),
  },
}));
jest.mock("@/lib/feedback", () => ({
  showAlert: jest.fn(),
  toast: { success: jest.fn(), info: jest.fn() },
}));
jest.mock("@/components/deliveries/RiderDeliveryConfirmation", () => {
  const actual = jest.requireActual(
    "@/components/deliveries/RiderDeliveryConfirmation",
  );
  return {
    RiderDeliveryConfirmation: (props: any) => {
      mockConfirmations.push(props);
      return <actual.RiderDeliveryConfirmation {...props} />;
    },
  };
});
const order = (status = "EN_ROUTE", id = mockId) => ({
  id,
  external_id: "OWN-150",
  customer_name: "Destinatario",
  customer_phone: "123",
  pickup_name: "Origen confirmado",
  pickup_address: "Dirección de recogida",
  delivery_address: "Dirección destino",
  status: status === "COMPLETADA" ? "ENTREGADO" : "EN_RUTA",
  delivery: {
    id: "delivery-a",
    order_id: id,
    status,
    started_at: "2026-12-03T02:15:00",
  },
});
let serverStatus = "EN_ROUTE";
beforeEach(() => {
  jest.clearAllMocks();
  mockConfirmations.length = 0;
  mockId = "order-a";
  mockUser = { id: "user-rider", role: "REPARTIDOR" };
  serverStatus = "EN_ROUTE";
  clearStoredTokens();
  storeTokens({ access_token: "rider150-a", refresh_token: "refresh-a" });
  jest
    .mocked(orderService.getById)
    .mockImplementation(async (id) => order(serverStatus, id) as never);
  jest
    .mocked(deliveryService.updateStatus)
    .mockImplementation(async (id, payload) => {
      serverStatus = payload.status;
      return { id, order_id: mockId, status: payload.status } as never;
    });
});
afterEach(() => clearStoredTokens());
async function open() {
  fireEvent.click(
    await screen.findByRole("button", { name: "Entregado" }),
  );
  return screen.findByRole("dialog", {
    name: "Confirmar entrega",
  });
}
function lastConfirm() {
  return [...mockConfirmations].reverse().find((x) => x.open)!.confirm;
}
it("shows recipient, canonical pickup/destination and an explicit cancellable confirmation without a write", async () => {
  render(<Page />);
  const dialog = await open();
  expect(dialog).toHaveTextContent("Destinatario");
  expect(dialog).toHaveTextContent("Dirección destino");
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
  fireEvent.click(
    within(dialog).getByRole("button", { name: "Volver sin confirmar" }),
  );
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(screen.getByText("Origen confirmado")).toBeInTheDocument();
  expect(screen.getByText("Dirección de recogida")).toBeInTheDocument();
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
it("preserves OTP leading zeros and uses Delivery.id, then confirms closure through a fresh read", async () => {
  render(<Page />);
  const dialog = await open();
  fireEvent.change(within(dialog).getByLabelText(/Código OTP/), {
    target: { value: "000123" },
  });
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: "Confirmar entrega",
    }),
  );
  await screen.findByText("Orden: ENTREGADO");
  expect(deliveryService.updateStatus).toHaveBeenCalledWith("delivery-a", {
    status: "COMPLETADA",
    otp_code: "000123",
  });
  expect(deliveryService.updateStatus).toHaveBeenCalledTimes(1);
  expect(orderService.getById).toHaveBeenCalledTimes(2);
  expect(toast.success).toHaveBeenCalledTimes(1);
});
it("supports an explicitly confirmed delivery without configured OTP and omits the empty field", async () => {
  render(<Page />);
  const dialog = await open();
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: "Confirmar entrega",
    }),
  );
  await screen.findByText("Orden: ENTREGADO");
  expect(deliveryService.updateStatus).toHaveBeenCalledWith("delivery-a", {
    status: "COMPLETADA",
  });
});
it("blocks double dispatch synchronously and prevents closing the pending operation", async () => {
  let resolve!: (value: any) => void;
  jest.mocked(deliveryService.updateStatus).mockImplementation(
    () =>
      new Promise((r) => {
        resolve = r;
      }),
  );
  render(<Page />);
  const dialog = await open(),
    confirm = lastConfirm();
  act(() => {
    confirm("000123");
    confirm("000123");
  });
  expect(deliveryService.updateStatus).toHaveBeenCalledTimes(1);
  expect(
    within(dialog).getByRole("button", { name: "Volver sin confirmar" }),
  ).toBeDisabled();
  fireEvent.keyDown(dialog, { key: "Escape" });
  expect(dialog).toBeInTheDocument();
  serverStatus = "COMPLETADA";
  await act(async () =>
    resolve({ id: "delivery-a", order_id: "order-a", status: "COMPLETADA" }),
  );
  await screen.findByText("Orden: ENTREGADO");
});
it("never replays a lost response and queries the committed closure without another PATCH", async () => {
  jest.mocked(deliveryService.updateStatus).mockImplementation(async () => {
    serverStatus = "COMPLETADA";
    throw new Error("private token 000123");
  });
  render(<Page />);
  const dialog = await open();
  fireEvent.change(within(dialog).getByLabelText(/Código OTP/), {
    target: { value: "000123" },
  });
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: "Confirmar entrega",
    }),
  );
  await within(dialog).findByRole("alert");
  expect(dialog).not.toHaveTextContent("private token");
  expect(within(dialog).getByLabelText(/Código OTP/)).toHaveValue("");
  expect(
    screen.queryByRole("button", { name: "Confirmar entrega" }),
  ).not.toBeInTheDocument();
  fireEvent.click(
    within(dialog).getByRole("button", { name: "Consultar estado actual" }),
  );
  await screen.findByText("Orden: ENTREGADO");
  expect(deliveryService.updateStatus).toHaveBeenCalledTimes(1);
  expect(toast.success).not.toHaveBeenCalled();
  expect(toast.info).toHaveBeenCalled();
});
it("requires a fresh read after a rejected OTP before allowing a new explicit confirmation", async () => {
  jest
    .mocked(deliveryService.updateStatus)
    .mockRejectedValueOnce(new Error("Código OTP requerido o incorrecto"));
  render(<Page />);
  let dialog = await open();
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: "Confirmar entrega",
    }),
  );
  await within(dialog).findByRole("alert");
  fireEvent.click(
    within(dialog).getByRole("button", { name: "Consultar estado actual" }),
  );
  dialog = await open();
  fireEvent.change(within(dialog).getByLabelText(/Código OTP/), {
    target: { value: "001234" },
  });
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: "Confirmar entrega",
    }),
  );
  await screen.findByText("Orden: ENTREGADO");
  expect(deliveryService.updateStatus).toHaveBeenCalledTimes(2);
});
it.each([
  { id: "foreign", order_id: "order-a", status: "COMPLETADA" },
  { id: "delivery-a", order_id: "foreign", status: "COMPLETADA" },
  { id: "delivery-a", order_id: "order-a", status: "EN_ROUTE" },
  null,
])("refuses a contradictory mutation acknowledgement %j", async (response) => {
  jest
    .mocked(deliveryService.updateStatus)
    .mockResolvedValue(response as never);
  render(<Page />);
  const dialog = await open();
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: "Confirmar entrega",
    }),
  );
  await within(dialog).findByRole("alert");
  expect(toast.success).not.toHaveBeenCalled();
  expect(orderService.getById).toHaveBeenCalledTimes(1);
});
it("does not claim success when the fresh order contradicts the completed response", async () => {
  jest.mocked(deliveryService.updateStatus).mockResolvedValue({
    id: "delivery-a",
    order_id: "order-a",
    status: "COMPLETADA",
  } as never);
  render(<Page />);
  const dialog = await open();
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: "Confirmar entrega",
    }),
  );
  await waitFor(() => expect(showAlert).toHaveBeenCalled());
  expect(toast.success).not.toHaveBeenCalled();
  expect(
    screen.getByRole("button", { name: "Entregado" }),
  ).toBeDisabled();
});
it("retires a cancelled confirmation even when its callback is retained and another dialog opens", async () => {
  render(<Page />);
  let dialog = await open();
  const old = lastConfirm();
  fireEvent.click(
    within(dialog).getByRole("button", { name: "Volver sin confirmar" }),
  );
  dialog = await open();
  await act(async () => old("000123"));
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
  expect(within(dialog).getByLabelText(/Código OTP/)).toHaveValue("");
});
it("ignores retained confirmation callbacks after unmount", async () => {
  const view = render(<Page />);
  await open();
  const old = lastConfirm();
  view.unmount();
  await act(async () => old("000123"));
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
it("discards late write feedback after credentials change and never reloads the retired order", async () => {
  let resolve!: (value: any) => void;
  jest.mocked(deliveryService.updateStatus).mockImplementation(
    () =>
      new Promise((r) => {
        resolve = r;
      }),
  );
  render(<Page />);
  const dialog = await open();
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: "Confirmar entrega",
    }),
  );
  await act(async () =>
    storeTokens({ access_token: "rider150-b", refresh_token: "refresh-b" }),
  );
  await act(async () =>
    resolve({ id: "delivery-a", order_id: "order-a", status: "COMPLETADA" }),
  );
  expect(orderService.getById).toHaveBeenCalledTimes(2);
  expect(toast.success).not.toHaveBeenCalled();
  expect(showAlert).not.toHaveBeenCalled();
});
it("retires an order's confirmation when the route identity changes", async () => {
  const view = render(<Page />);
  await open();
  const old = lastConfirm();
  mockId = "order-b";
  view.rerender(<Page />);
  await screen.findByText("Orden #order-b");
  await act(async () => old("000123"));
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
it.each(["SUPERADMIN", "GERENTE", "OPERADOR", "CLIENTE", "AUDITOR"])(
  "does not mount rider actions for %s",
  async (role) => {
    mockUser = { id: "other", role };
    render(<Page />);
    await act(async () => {});
    expect(orderService.getById).not.toHaveBeenCalled();
    expect(deliveryService.updateStatus).not.toHaveBeenCalled();
  },
);
it("does not read after credentials are cleared even with a stale authenticated user object", async () => {
  clearStoredTokens();
  render(<Page />);
  await act(async () => {});
  expect(orderService.getById).not.toHaveBeenCalled();
});
it("rejects a delivery projection attached to a different order before exposing actions", async () => {
  jest.mocked(orderService.getById).mockResolvedValue({
    ...order(),
    delivery: { id: "delivery-a", order_id: "foreign", status: "EN_ROUTE" },
  } as never);
  render(<Page />);
  await screen.findByText("Error al cargar");
  expect(
    screen.queryByRole("button", { name: "Entregado" }),
  ).not.toBeInTheDocument();
});
it("shows recorded UTC timestamps in Caracas even when the browser zone differs", async () => {
  render(<Page />);
  await screen.findByRole("button", { name: "Entregado" });
  expect(screen.getByText("22:15")).toBeInTheDocument();
});

it("retires a rejected confirmation before allowing any retained callback to dispatch again", async () => {
  jest
    .mocked(deliveryService.updateStatus)
    .mockRejectedValueOnce(new Error("unknown result"));
  render(<Page />);
  const dialog = await open();
  const old = lastConfirm();
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: "Confirmar entrega",
    }),
  );
  await within(dialog).findByRole("alert");
  await act(async () => old("000123"));
  expect(deliveryService.updateStatus).toHaveBeenCalledTimes(1);
});
