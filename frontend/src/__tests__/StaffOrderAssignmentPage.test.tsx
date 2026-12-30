import "@testing-library/jest-dom";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/operations/orders/[id]/assignment/page";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { orderService } from "@/services/order.service";
import { riderService } from "@/services/rider.service";
import { beginCancellationReminder, readCancellationReminder } from "@/lib/order-cancellation-reminder";
import { assignmentRaw, readAssignmentIntent, saveAssignmentIntent } from "@/lib/manager-order-assignment";
import { priceOrder } from "@/lib/order-pricing";
const mockRouter = { replace: jest.fn() };
let mockUser = { id: "staff318", role: "OPERADOR" }, mockAuthenticated = true;
jest.mock("next/navigation", () => ({ useParams: () => ({ id: "o" }), useRouter: () => mockRouter }));
jest.mock("@/stores/authStore", () => ({ useAuthStore: () => ({ user: mockUser, isAuthenticated: mockAuthenticated }) }));
jest.mock("@/services/order.service", () => ({ orderService: { getById: jest.fn(), assignRider: jest.fn(), assignRiderAuto: jest.fn() } }));
jest.mock("@/services/rider.service", () => ({ riderService: { listRiders: jest.fn() } }));
const get = jest.mocked(orderService.getById), assign = jest.mocked(orderService.assignRider), auto = jest.mocked(orderService.assignRiderAuto);
const order = (extra = {}) => ({ id: "o", external_id: "STAFF-318", status: "PENDIENTE", assigned_rider_id: null, rider_id: null, delivery: null, customer_name: "Cliente sintético", delivery_address: "Destino", pickup_lat: 0, pickup_lng: 0, currency: "USD", pricing: { ...priceOrder([], "0"), revision: 1 }, items: [], ...extra });
const assigned = () => order({ status: "ASIGNADO", assigned_rider_id: "r", rider_id: "r", assigned_rider: { id: "r", first_name: "Ana" }, delivery: { id: "d", order_id: "o", rider_id: "r", status: "INICIADA" } });
function deferred<T>() { let resolve!: (value: T) => void; const promise = new Promise<T>(r => { resolve = r; }); return { promise, resolve }; }
const ready = () => screen.findByRole("combobox", { name: "Seleccionar Repartidor" });
async function propose() {
  fireEvent.change(await ready(), { target: { value: "r" } });
  fireEvent.click(screen.getByRole("button", { name: "Revisar asignación" }));
  return screen.getByRole("dialog", { name: "Confirmar asignación" });
}
beforeEach(() => {
  jest.resetAllMocks(); sessionStorage.clear(); clearStoredTokens();
  storeTokens({ access_token: "staff318-token", refresh_token: "staff318-refresh" });
  mockUser = { id: "staff318", role: "OPERADOR" }; mockAuthenticated = true;
  get.mockResolvedValue(order() as never); assign.mockResolvedValue(assigned() as never);
  jest.mocked(riderService.listRiders).mockResolvedValue([{ id: "r", status: "ACTIVO", first_name: "Ana" }] as never);
});
afterEach(() => { jest.restoreAllMocks(); clearStoredTokens(); });

it.each(["OPERADOR", "GERENTE", "SUPERADMIN"])("provides the verified assignment flow for %s without financial panels", async role => {
  mockUser.role = role; render(<Page/>); await ready();
  expect(screen.getByRole("region", { name: "Orden consultada" })).toHaveTextContent("STAFF-318");
  expect(screen.queryByText(/Collections preserved|Refunds preserved|Editar Orden|Saldo canónico/)).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Volver al listado" })).toHaveAttribute("href", role === "OPERADOR" ? "/operator/orders" : "/manager/operations/orders");
  expect(assign).not.toHaveBeenCalled(); expect(auto).not.toHaveBeenCalled();
});
it.each(["REPARTIDOR", "CLIENTE", "AUDITOR"])("rejects role %s before private reads", async role => {
  mockUser.role = role; render(<Page/>);
  await waitFor(() => expect(mockRouter.replace).toHaveBeenCalledWith("/login"));
  expect(get).not.toHaveBeenCalled(); expect(riderService.listRiders).not.toHaveBeenCalled();
});
it("rejects an unauthenticated staff account before private reads", async () => {
  mockAuthenticated = false; render(<Page/>);
  await waitFor(() => expect(mockRouter.replace).toHaveBeenCalledWith("/login"));
  expect(get).not.toHaveBeenCalled();
});
it("keeps the central confirmation mounted and submits once while a manual response is pending", async () => {
  const result = deferred<any>(); assign.mockReturnValue(result.promise);
  render(<Page/>); const dialog = await propose();
  const button = within(dialog).getByRole("button", { name: "Confirmar asignación" });
  fireEvent.click(button); fireEvent.click(button);
  expect(assign).toHaveBeenCalledTimes(1); expect(assign).toHaveBeenCalledWith("o", "r");
  expect(dialog).toBeInTheDocument(); expect(readAssignmentIntent(mockUser.id, "o").intent?.rider).toBe("r");
  await act(async () => result.resolve(assigned()));
  await waitFor(() => expect(assignmentRaw(mockUser.id, "o")).toBeNull());
});
it("requires the existing read and separate local closure after a lost assignment response, with no replay", async () => {
  assign.mockRejectedValue(Error("private server detail"));
  const view = render(<Page/>); const modal = await propose();
  fireEvent.click(within(modal).getByRole("button", { name: "Confirmar asignación" }));
  const error = await screen.findByRole("dialog", { name: "Revisa la asignación" });
  expect(error).not.toHaveTextContent("private server detail"); view.unmount();
  get.mockResolvedValue(assigned() as never); render(<Page/>);
  const pending = await screen.findByRole("region", { name: "Asignación pendiente de revisión" });
  expect(within(pending).getByRole("button", { name: "Cerrar recordatorio tras revisar" })).toBeDisabled();
  fireEvent.click(within(pending).getByRole("button", { name: "Consultar asignación actual" }));
  await waitFor(() => expect(within(pending).getByRole("button", { name: "Cerrar recordatorio tras revisar" })).toBeEnabled());
  fireEvent.click(within(pending).getByRole("button", { name: "Cerrar recordatorio tras revisar" }));
  const confirmation = screen.getByRole("dialog", { name: "Cerrar recordatorio de asignación" });
  expect(confirmation).toHaveTextContent("no cancela una petición ya iniciada");
  fireEvent.click(within(confirmation).getByRole("button", { name: "Ya revisé; cerrar recordatorio" }));
  await waitFor(() => expect(assignmentRaw(mockUser.id, "o")).toBeNull());
  expect(assign).toHaveBeenCalledTimes(1);
});
it("does not enter a new assignment while a cancellation reminder exists", async () => {
  const raw = beginCancellationReminder(mockUser.id, "o");
  render(<Page/>); await screen.findByRole("region", { name: "Cancelación pendiente antes de asignar" });
  expect(screen.queryByRole("button", { name: "Revisar asignación" })).not.toBeInTheDocument();
  expect(assign).not.toHaveBeenCalled(); expect(auto).not.toHaveBeenCalled();
  expect(readCancellationReminder(mockUser.id, "o")?.raw).toBe(raw);
});
it.each(["cancel", "assignment"])("checks a newly introduced %s reminder immediately before dispatch", async kind => {
  render(<Page/>); const modal = await propose();
  if (kind === "cancel") beginCancellationReminder(mockUser.id, "o");
  else saveAssignmentIntent({ version: 1, owner: mockUser.id, order: "o", key: "other", mode: "auto", rider: null });
  fireEvent.click(within(modal).getByRole("button", { name: "Confirmar asignación" }));
  await screen.findByRole("dialog", { name: "Revisa la asignación" });
  expect(assign).not.toHaveBeenCalled(); expect(auto).not.toHaveBeenCalled();
});
it("requires GET after automatic selection before retiring its marker", async () => {
  auto.mockResolvedValue({ order_id: "o", message: "Asignación confirmada", assigned_rider: { id: "r", name: "Ana", distance_km: 0 }, other_candidates: 0 });
  const lookup = deferred<any>(); render(<Page/>); await ready();
  fireEvent.click(screen.getByRole("button", { name: "Revisar asignación automática" }));
  get.mockReturnValue(lookup.promise);
  fireEvent.click(within(screen.getByRole("dialog", { name: "Confirmar asignación" })).getByRole("button", { name: "Confirmar asignación" }));
  await waitFor(() => expect(auto).toHaveBeenCalledTimes(1));
  expect(assignmentRaw(mockUser.id, "o")).not.toBeNull();
  await act(async () => lookup.resolve(assigned()));
  await waitFor(() => expect(assignmentRaw(mockUser.id, "o")).toBeNull());
  expect(assign).not.toHaveBeenCalled();
});
it("refuses a confirmation after raw credentials were replaced", async () => {
  render(<Page/>); const modal = await propose();
  localStorage.setItem("access_token", "other-account-318");
  fireEvent.click(within(modal).getByRole("button", { name: "Confirmar asignación" }));
  expect(assign).not.toHaveBeenCalled(); expect(auto).not.toHaveBeenCalled(); expect(assignmentRaw(mockUser.id, "o")).toBeNull();
});
it("does not retire a reviewed reminder under substituted credentials", async () => {
  saveAssignmentIntent({ version: 1, owner: mockUser.id, order: "o", key: "pending", mode: "auto", rider: null });
  render(<Page/>); const pending = await screen.findByRole("region", { name: "Asignación pendiente de revisión" });
  fireEvent.click(within(pending).getByRole("button", { name: "Consultar asignación actual" }));
  await waitFor(() => expect(within(pending).getByRole("button", { name: "Cerrar recordatorio tras revisar" })).toBeEnabled());
  fireEvent.click(within(pending).getByRole("button", { name: "Cerrar recordatorio tras revisar" }));
  localStorage.setItem("access_token", "replacement318");
  fireEvent.click(screen.getByRole("button", { name: "Ya revisé; cerrar recordatorio" }));
  expect(assignmentRaw(mockUser.id, "o")).not.toBeNull(); expect(assign).not.toHaveBeenCalled();
});
