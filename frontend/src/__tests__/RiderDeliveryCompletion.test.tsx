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
import { riderTransitionStorageKey, reserveRiderTransition } from "@/lib/rider-transition-reminder";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
import { showAlert, toast } from "@/lib/feedback";
let mockId = "order-a",
  mockUser = { id: "user-rider", role: "REPARTIDOR" };
const mockRouter = { replace: jest.fn(), push: jest.fn() };
const mockFailures: Array<{ open: boolean; confirm: (cause: string, notes: string) => void }> = [];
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
jest.mock("@/components/deliveries/RiderFailureConfirmation", () => {
  const actual = jest.requireActual("@/components/deliveries/RiderFailureConfirmation");
  return { RiderFailureConfirmation: (props: any) => { mockFailures.push(props); return <actual.RiderFailureConfirmation {...props}/>; } };
});
const order = (status = "EN_ROUTE", id = mockId) => ({
  id,
  external_id: "OWN-150",
  customer_name: "Destinatario",
  customer_phone: "123",
  pickup_name: "Origen confirmado",
  pickup_address: "Dirección de recogida",
  delivery_address: "Dirección destino",
  status: status === "COMPLETADA" ? "ENTREGADO" : status === "FALLIDA" ? "FALLIDO" : "EN_RUTA",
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
  sessionStorage.clear();
  mockConfirmations.length = 0;
  mockFailures.length = 0;
  mockId = "order-a";
  mockUser = { id: "user-rider", role: "REPARTIDOR" };
  serverStatus = "EN_ROUTE";
  clearStoredTokens();
  storeTokens({ access_token: "rider150-a", refresh_token: "refresh-a" });
  jest.mocked(deliveryService.failDelivery).mockImplementation(async id => {
    serverStatus = "FALLIDA";
    return { id, order_id: mockId, status: "FALLIDA" } as never;
  });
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
afterEach(() => { jest.restoreAllMocks(); clearStoredTokens(); });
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
  await retire();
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

const reminderName = () => riderTransitionStorageKey(mockUser.id, mockId);
const saved = () => sessionStorage.getItem(reminderName());
async function retire() {
  fireEvent.click(await screen.findByRole("button", { name: "Revisar retiro del recordatorio" }));
  const dialog = await screen.findByRole("dialog", { name: "Retirar recordatorio local" });
  fireEvent.click(within(dialog).getByRole("button", { name: "Retirar solo este recordatorio" }));
  await waitFor(() => expect(screen.queryByRole("region", { name: "Revisión del envío de entrega" })).not.toBeInTheDocument());
}
async function failDialog() {
  fireEvent.click(await screen.findByRole("button", { name: "Reportar Fallo" }));
  return screen.findByRole("dialog", { name: "Reportar Entrega Fallida" });
}
it("preserves an uncertain closure after remount, separates GET from local retirement and never persists the code", async () => {
  jest.mocked(deliveryService.updateStatus).mockImplementation(async () => { serverStatus = "COMPLETADA"; throw Error("lost"); });
  const view = render(<Page/>);
  const dialog = await open();
  fireEvent.change(within(dialog).getByLabelText(/Código OTP/), { target: { value: "secret-otp-320" } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Confirmar entrega" }));
  await within(dialog).findByRole("alert");
  const original = saved()!;
  expect(original).not.toContain("secret-otp-320");
  expect(Object.keys(JSON.parse(original)).sort()).toEqual(["delivery", "key", "order", "owner", "target", "version"]);
  view.unmount(); render(<Page/>);
  await screen.findByText("Orden: ENTREGADO");
  expect(saved()).toBe(original);
  expect(screen.queryByRole("button", { name: "Revisar retiro del recordatorio" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Consultar estado actual" }));
  await screen.findByText("Consulta explícita confirmada");
  expect(saved()).toBe(original);
  fireEvent.click(screen.getByRole("button", { name: "Revisar retiro del recordatorio" }));
  const review = await screen.findByRole("dialog", { name: "Retirar recordatorio local" });
  fireEvent.click(within(review).getByRole("button", { name: "Conservar recordatorio" }));
  expect(saved()).toBe(original);
  await retire();
  expect(saved()).toBeNull();
  expect(deliveryService.updateStatus).toHaveBeenCalledTimes(1);
});
it.each(["EN_PICKUP", "EN_ROUTE"])("verifies acknowledgement and fresh state before removing a successful %s reminder", async target => {
  serverStatus = target === "EN_PICKUP" ? "INICIADA" : "EN_PICKUP";
  render(<Page/>);
  fireEvent.click(await screen.findByRole("button", { name: target === "EN_PICKUP" ? "Recolectar Pedido" : "En Ruta" }));
  await waitFor(() => expect(toast.success).toHaveBeenCalledTimes(1));
  expect(saved()).toBeNull();
  expect(deliveryService.updateStatus).toHaveBeenCalledTimes(1);
  expect(orderService.getById).toHaveBeenCalledTimes(2);
});
it.each(["EN_PICKUP", "EN_ROUTE"])("keeps %s fenced when a successful acknowledgement is contradicted by its GET", async target => {
  serverStatus = target === "EN_PICKUP" ? "INICIADA" : "EN_PICKUP";
  jest.mocked(deliveryService.updateStatus).mockResolvedValue({ id: "delivery-a", order_id: "order-a", status: target } as never);
  render(<Page/>);
  fireEvent.click(await screen.findByRole("button", { name: target === "EN_PICKUP" ? "Recolectar Pedido" : "En Ruta" }));
  await waitFor(() => expect(showAlert).toHaveBeenCalled());
  expect(saved()).not.toBeNull();
  expect(toast.success).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "En Ruta" })).toBeDisabled();
});
it.each([
  ["INICIADA", "Recolectar Pedido", "EN_PICKUP", { id: "foreign", order_id: "order-a", status: "EN_PICKUP" }],
  ["EN_PICKUP", "En Ruta", "EN_ROUTE", { id: "delivery-a", order_id: "foreign", status: "EN_ROUTE" }],
  ["INICIADA", "Recolectar Pedido", "EN_PICKUP", null],
  ["EN_PICKUP", "En Ruta", "EN_ROUTE", { id: "delivery-a", order_id: "order-a", status: "INICIADA" }],
])("does not trust a contradictory non-completion response for %s", async (initial, button, target, response) => {
  serverStatus = initial as string;
  jest.mocked(deliveryService.updateStatus).mockResolvedValue(response as never);
  render(<Page/>);
  fireEvent.click(await screen.findByRole("button", { name: button as string }));
  await waitFor(() => expect(showAlert).toHaveBeenCalled());
  expect(JSON.parse(saved()!).target).toBe(target);
  expect(orderService.getById).toHaveBeenCalledTimes(1);
  expect(toast.success).not.toHaveBeenCalled();
});
it("binds failure confirmation to its original dialog, clears cancelled notes and verifies the failed delivery", async () => {
  render(<Page/>);
  let dialog = await failDialog();
  fireEvent.change(within(dialog).getByLabelText(/Causa del fallo/), { target: { value: "CLIENTE_NO_ESTA" } });
  fireEvent.change(within(dialog).getByLabelText(/Notas adicionales/), { target: { value: "private-notes-320" } });
  const old = [...mockFailures].reverse().find(x => x.open)!.confirm;
  fireEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));
  dialog = await failDialog();
  expect(within(dialog).getByLabelText(/Causa del fallo/)).toHaveValue("");
  expect(within(dialog).getByLabelText(/Notas adicionales/)).toHaveValue("");
  await act(async () => old("CLIENTE_NO_ESTA", "private-notes-320"));
  expect(deliveryService.failDelivery).not.toHaveBeenCalled();
  jest.mocked(deliveryService.failDelivery).mockImplementation(async id => {
    expect(saved()).not.toContain("private-notes-320");
    serverStatus = "FALLIDA";
    return { id, order_id: mockId, status: "FALLIDA" } as never;
  });
  fireEvent.change(within(dialog).getByLabelText(/Causa del fallo/), { target: { value: "CLIENTE_NO_ESTA" } });
  fireEvent.change(within(dialog).getByLabelText(/Notas adicionales/), { target: { value: "private-notes-320" } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Confirmar Reporte" }));
  await screen.findByText("Orden: FALLIDO");
  expect(deliveryService.failDelivery).toHaveBeenCalledWith("delivery-a", "CLIENTE_NO_ESTA", "private-notes-320");
  expect(saved()).toBeNull();
});
it("locks both failure buttons during one dispatch and preserves uncertainty for a foreign failure acknowledgement", async () => {
  let resolve!: (value: any) => void;
  jest.mocked(deliveryService.failDelivery).mockImplementation(() => new Promise(r => { resolve = r; }));
  render(<Page/>);
  const dialog = await failDialog();
  fireEvent.change(within(dialog).getByLabelText(/Causa del fallo/), { target: { value: "CLIENTE_NO_ESTA" } });
  const confirm = [...mockFailures].reverse().find(x => x.open)!.confirm;
  act(() => { confirm("CLIENTE_NO_ESTA", ""); confirm("CLIENTE_NO_ESTA", ""); });
  expect(deliveryService.failDelivery).toHaveBeenCalledTimes(1);
  expect(within(dialog).getByRole("button", { name: "Cancelar" })).toBeDisabled();
  fireEvent.keyDown(dialog, { key: "Escape" });
  expect(dialog).toBeInTheDocument();
  await act(async () => resolve({ id: "foreign", order_id: "order-a", status: "FALLIDA" }));
  expect(saved()).not.toBeNull();
  expect(orderService.getById).toHaveBeenCalledTimes(1);
  expect(toast.success).not.toHaveBeenCalled();
});
it("refuses a reminder introduced after rendering before dispatching the completion", async () => {
  render(<Page/>);
  const dialog = await open();
  const raw = reserveRiderTransition(mockUser.id, mockId, "delivery-a", "EN_ROUTE");
  fireEvent.click(within(dialog).getByRole("button", { name: "Confirmar entrega" }));
  await waitFor(() => expect(showAlert).toHaveBeenCalled());
  expect(saved()).toBe(raw);
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
it("keeps corrupt reminder bodies private and permits only reviewed exact local retirement", async () => {
  sessionStorage.setItem(reminderName(), '{"otp_code":"private-corrupt-320"}');
  render(<Page/>);
  expect(await screen.findByRole("button", { name: "Entregado" })).toBeDisabled();
  expect(document.body).not.toHaveTextContent("private-corrupt-320");
  fireEvent.click(screen.getByRole("button", { name: "Consultar estado actual" }));
  await screen.findByText("Consulta explícita confirmada");
  await retire();
  expect(screen.getByRole("button", { name: "Entregado" })).toBeEnabled();
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
it("does not clear changed bytes after review or reuse the stale proof", async () => {
  reserveRiderTransition(mockUser.id, mockId, "delivery-a", "COMPLETADA");
  render(<Page/>);
  fireEvent.click(await screen.findByRole("button", { name: "Consultar estado actual" }));
  await screen.findByText("Consulta explícita confirmada");
  fireEvent.click(screen.getByRole("button", { name: "Revisar retiro del recordatorio" }));
  const dialog = await screen.findByRole("dialog", { name: "Retirar recordatorio local" });
  const changed = saved()!.replace(/"key":"[^"]+"/, '"key":"changed"');
  sessionStorage.setItem(reminderName(), changed);
  fireEvent.click(within(dialog).getByRole("button", { name: "Retirar solo este recordatorio" }));
  await waitFor(() => expect(showAlert).toHaveBeenCalled());
  expect(saved()).toBe(changed);
  expect(screen.queryByRole("button", { name: "Revisar retiro del recordatorio" })).not.toBeInTheDocument();
});
it("does not treat a failed recovery GET as proof and offers an explicit retry without replay", async () => {
  const raw = reserveRiderTransition(mockUser.id, mockId, "delivery-a", "COMPLETADA");
  render(<Page/>);
  await screen.findByRole("button", { name: "Entregado" });
  jest.mocked(orderService.getById).mockRejectedValueOnce({ response: { status: 503, data: { detail: "private" } } });
  fireEvent.click(screen.getByRole("button", { name: "Consultar estado actual" }));
  await screen.findByText("Error al cargar");
  expect(saved()).toBe(raw);
  expect(screen.queryByText("Consulta explícita confirmada")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Reintentar consulta" }));
  await screen.findByText("Consulta explícita confirmada");
  await retire();
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
it("invalidates the local retirement proof on another ordinary read", async () => {
  reserveRiderTransition(mockUser.id, mockId, "delivery-a", "COMPLETADA");
  render(<Page/>);
  fireEvent.click(await screen.findByRole("button", { name: "Consultar estado actual" }));
  await screen.findByText("Consulta explícita confirmada");
  fireEvent.click(screen.getByRole("button", { name: "Reintentar bono" }));
  await screen.findByRole("button", { name: "Entregado" });
  expect(screen.queryByRole("button", { name: "Revisar retiro del recordatorio" })).not.toBeInTheDocument();
  expect(saved()).not.toBeNull();
});
it("keeps account and route reminders isolated and preserves the original account's bytes", async () => {
  const original = reserveRiderTransition(mockUser.id, mockId, "delivery-a", "COMPLETADA"), key = reminderName();
  const view = render(<Page/>);
  expect(await screen.findByRole("button", { name: "Entregado" })).toBeDisabled();
  mockUser = { id: "another-rider-account", role: "REPARTIDOR" }; view.rerender(<Page/>);
  expect(await screen.findByRole("button", { name: "Entregado" })).toBeEnabled();
  expect(sessionStorage.getItem(key)).toBe(original);
  mockUser = { id: "user-rider", role: "REPARTIDOR" }; mockId = "order-b"; view.rerender(<Page/>);
  expect(await screen.findByRole("button", { name: "Entregado" })).toBeEnabled();
  expect(sessionStorage.getItem(key)).toBe(original);
});
it("fails closed when reminder storage cannot be read and recovers only through its explicit refresh", async () => {
  const originalGet = Storage.prototype.getItem;
  const get = jest.spyOn(Storage.prototype, "getItem");
  get.mockImplementation(function (this: Storage, key: string) {
    if (key.startsWith("delivery360-rider-transition-v1:")) throw Error("private denied");
    return originalGet.call(this, key);
  });
  render(<Page/>);
  expect(await screen.findByRole("button", { name: "Entregado" })).toBeDisabled();
  get.mockRestore();
  fireEvent.click(screen.getByRole("button", { name: "Verificar recordatorio" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Entregado" })).toBeEnabled());
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
it("does not dispatch if reserving storage fails", async () => {
  render(<Page/>);
  const dialog = await open(), original = Storage.prototype.setItem;
  const set = jest.spyOn(Storage.prototype, "setItem").mockImplementation(function (this: Storage, key, value) {
    if (key.startsWith("delivery360-rider-transition-v1:")) throw Error("full");
    original.call(this, key, value);
  });
  fireEvent.click(within(dialog).getByRole("button", { name: "Confirmar entrega" }));
  await waitFor(() => expect(showAlert).toHaveBeenCalled());
  set.mockRestore();
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
  expect(saved()).toBeNull();
});
it.each(["", "foreign-order", "COMPLETADA_BAD"])("rejects incomplete or unknown delivery status projections %s", async status => {
  jest.mocked(orderService.getById).mockResolvedValue({ ...order(), delivery: { id: "delivery-a", order_id: mockId, status } } as never);
  render(<Page/>);
  await screen.findByText("Error al cargar");
  expect(screen.queryByRole("button", { name: "Entregado" })).not.toBeInTheDocument();
});

it("discards a recovery GET after raw credentials change and requires a new explicit review", async () => {
  const original = reserveRiderTransition(mockUser.id, mockId, "delivery-a", "COMPLETADA");
  render(<Page/>);
  await screen.findByRole("button", { name: "Entregado" });
  let resolve!: (value: any) => void;
  jest.mocked(orderService.getById).mockImplementationOnce(() => new Promise(r => { resolve = r; }));
  fireEvent.click(screen.getByRole("button", { name: "Consultar estado actual" }));
  await act(async () => storeTokens({ access_token: "rider320-new", refresh_token: "new-refresh" }));
  await screen.findByRole("button", { name: "Entregado" });
  await act(async () => resolve(order()));
  expect(saved()).toBe(original);
  expect(screen.queryByText("Consulta explícita confirmada")).not.toBeInTheDocument();
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
it("does not create retirement proof if the reminder changes during its GET", async () => {
  reserveRiderTransition(mockUser.id, mockId, "delivery-a", "COMPLETADA");
  render(<Page/>);
  await screen.findByRole("button", { name: "Entregado" });
  let resolve!: (value: any) => void;
  jest.mocked(orderService.getById).mockImplementationOnce(() => new Promise(r => { resolve = r; }));
  fireEvent.click(screen.getByRole("button", { name: "Consultar estado actual" }));
  sessionStorage.setItem(reminderName(), saved()!.replace(/"key":"[^"]+"/, '"key":"late-change"'));
  await act(async () => resolve(order()));
  expect(screen.queryByText("Consulta explícita confirmada")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Entregado" })).toBeDisabled();
});
it("does not clear an uncertain account marker when its role is revoked", async () => {
  const original = reserveRiderTransition(mockUser.id, mockId, "delivery-a", "COMPLETADA"), key = reminderName();
  const view = render(<Page/>);
  await screen.findByRole("button", { name: "Entregado" });
  mockUser = { id: "user-rider", role: "CLIENTE" }; view.rerender(<Page/>);
  await waitFor(() => expect(screen.queryByRole("region", { name: "Revisión del envío de entrega" })).not.toBeInTheDocument());
  expect(sessionStorage.getItem(key)).toBe(original);
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});

it("preserves terminal aliases from older responses as read-only views", async () => {
  serverStatus = "CANCELADO";
  render(<Page/>);
  await screen.findByText("Orden cancelada. Las acciones de entrega están cerradas.");
  expect(screen.queryByRole("button", { name: "Entregado" })).not.toBeInTheDocument();
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
it("allows explicit local review when the fresh order no longer carries a delivery, without inventing a failure", async () => {
  reserveRiderTransition(mockUser.id, mockId, "delivery-a", "COMPLETADA");
  jest.mocked(orderService.getById).mockResolvedValue({ ...order(), delivery: null } as never);
  render(<Page/>);
  await screen.findByText("Esperando confirmación");
  fireEvent.click(screen.getByRole("button", { name: "Consultar estado actual" }));
  await screen.findByText("Consulta explícita confirmada");
  await retire();
  expect(screen.getByText("Esperando confirmación")).toBeInTheDocument();
  expect(deliveryService.updateStatus).not.toHaveBeenCalled();
});
