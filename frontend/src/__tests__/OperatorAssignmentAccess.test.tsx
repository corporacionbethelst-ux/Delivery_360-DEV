import "@testing-library/jest-dom";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import Catalog from "@/app/(dashboard)/operator/orders/page";
import Detail from "@/app/(dashboard)/operator/orders/[id]/page";
import { canOfferStaffAssignment } from "@/hooks/useOperatorOrderAccess";
import { orderService } from "@/services/order.service";
import { readOrderCatalogPage } from "@/services/order-catalog-page.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { clearFeedback } from "@/lib/feedback";
import { assignmentRaw, saveAssignmentIntent } from "@/lib/manager-order-assignment";
import { beginCancellationReminder, readCancellationReminder } from "@/lib/order-cancellation-reminder";

let mockUser = { id: "operator319", role: "OPERADOR" }, mockAuthenticated = true;
const mockRouter = { push: jest.fn(), replace: jest.fn() };
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter, useParams: () => ({ id: "o" }) }));
jest.mock("@/stores/authStore", () => ({ useAuthStore: () => ({ user: mockUser, isAuthenticated: mockAuthenticated }) }));
jest.mock("@/services/order.service", () => ({ orderService: { getById: jest.fn(), assignRider: jest.fn(), assignRiderAuto: jest.fn() } }));
jest.mock("@/services/order-catalog-page.service", () => ({ readOrderCatalogPage: jest.fn() }));
const row = (extra: Record<string, unknown> = {}) => ({ id: "o", external_id: "OP-319", status: "PENDIENTE", customer_name: "Cliente privado 319", delivery_address: "Destino", priority: "NORMAL", created_at: "2026-12-01T12:00:00Z", items: [], currency: "USD", pricing: null, assigned_rider_id: null, rider_id: null, delivery: null, assignment_review: null, ...extra });
let current = row();
const remember = (owner = mockUser.id, rawOrder = "o") => saveAssignmentIntent({ version: 1, owner, order: rawOrder, key: "pending319", mode: "manual", rider: "r" });
const card = () => screen.findByRole("article", { name: "Orden OP-319" });
beforeEach(() => {
  jest.resetAllMocks(); sessionStorage.clear(); clearFeedback(); clearStoredTokens();
  storeTokens({ access_token: "op319", refresh_token: "refresh319" });
  mockUser = { id: "operator319", role: "OPERADOR" }; mockAuthenticated = true; current = row();
  jest.mocked(orderService.getById).mockImplementation(async () => current as never);
  jest.mocked(readOrderCatalogPage).mockImplementation(async (q = {}) => ({
    items: q.search ? [] : [current], total: q.search ? 0 : 1, limit: q.limit, offset: q.offset
  } as never));
});
afterEach(() => { jest.restoreAllMocks(); clearFeedback(); clearStoredTokens(); });

it.each(["OPERADOR", "GERENTE", "SUPERADMIN"])("offers verified assignment navigation to %s without writing from the catalog", async role => {
  mockUser.role = role; render(<Catalog/>); await card();
  fireEvent.click(await screen.findByRole("button", { name: "Asignar orden OP-319" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/operations/orders/o/assignment");
  expect(orderService.assignRider).not.toHaveBeenCalled(); expect(orderService.assignRiderAuto).not.toHaveBeenCalled();
});
it("opens assignment from the natural operator detail and retains the original order fields", async () => {
  render(<Detail/>);
  const panel = await screen.findByRole("region", { name: "Acceso a asignación de la orden" });
  fireEvent.click(await within(panel).findByRole("button", { name: "Gestionar asignación" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/operations/orders/o/assignment");
  expect(screen.getByRole("region", { name: "Orden consultada" })).toHaveTextContent("Cliente privado 319");
  expect(screen.queryByRole("link", { name: "Editar Orden" })).not.toBeInTheDocument();
  expect(orderService.assignRider).not.toHaveBeenCalled();
});
it("keeps assignment reminders visible after filters remove their order and reviews without replay", async () => {
  const raw = remember(); render(<Catalog/>); await card();
  expect(screen.queryByRole("button", { name: "Asignar orden OP-319" })).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Búsqueda en el servidor"), { target: { value: "absent" } });
  fireEvent.click(screen.getByRole("button", { name: "Consultar filtros" }));
  await screen.findByText("No se encontraron órdenes");
  const notice = screen.getByRole("region", { name: "Asignaciones por revisar" });
  fireEvent.click(within(notice).getByRole("button", { name: "Revisar asignación" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/operations/orders/o/assignment");
  expect(assignmentRaw(mockUser.id, "o")).toBe(raw);
  expect(orderService.assignRider).not.toHaveBeenCalled();
});
it("allows explicit pending review from a terminal detail without enabling a new assignment", async () => {
  current = row({ status: "ENTREGADO" }); const raw = remember(); render(<Detail/>);
  fireEvent.click(await screen.findByRole("button", { name: "Revisar asignación pendiente" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/operations/orders/o/assignment");
  expect(screen.queryByRole("button", { name: "Gestionar asignación" })).not.toBeInTheDocument();
  expect(assignmentRaw(mockUser.id, "o")).toBe(raw);
});
it.each(["catalog", "detail"])("blocks assignment in %s while cancellation is pending without deleting its evidence", async location => {
  const raw = beginCancellationReminder(mockUser.id, "o");
  render(location === "catalog" ? <Catalog/> : <Detail/>);
  if (location === "catalog") { await card(); expect(screen.queryByRole("button", { name: "Asignar orden OP-319" })).not.toBeInTheDocument(); }
  else { await screen.findByText(/Hay una cancelación pendiente de revisión/); expect(screen.queryByRole("button", { name: "Gestionar asignación" })).not.toBeInTheDocument(); }
  expect(readCancellationReminder(mockUser.id, "o")?.raw).toBe(raw);
  expect(mockRouter.push).not.toHaveBeenCalled(); expect(orderService.assignRider).not.toHaveBeenCalled();
});
it.each(["assignment", "cancel"])("rechecks a newly introduced %s marker before leaving a new-assignment proposal", async kind => {
  render(<Catalog/>); const button = await screen.findByRole("button", { name: "Asignar orden OP-319" });
  if (kind === "assignment") remember(); else beginCancellationReminder(mockUser.id, "o");
  fireEvent.click(button); expect(mockRouter.push).not.toHaveBeenCalled();
  await waitFor(() => expect(screen.queryByRole("button", { name: "Asignar orden OP-319" })).not.toBeInTheDocument());
  expect(orderService.assignRider).not.toHaveBeenCalled();
});
it.each(["detail-read", "catalog-assign", "detail-assign"])("fences navigation %s after raw credential replacement", async action => {
  render(action === "detail-assign" ? <Detail/> : <Catalog/>);
  const button = action === "detail-read"
    ? await screen.findByRole("button", { name: "Ver detalle OP-319" })
    : action === "catalog-assign"
      ? await screen.findByRole("button", { name: "Asignar orden OP-319" })
      : await screen.findByRole("button", { name: "Gestionar asignación" });
  localStorage.setItem("access_token", "replacement319");
  fireEvent.click(button); expect(mockRouter.push).not.toHaveBeenCalled();
});
it("retires private reminders and navigation handlers after account replacement", async () => {
  remember(); const view = render(<Catalog/>); await card();
  const old = within(screen.getByRole("region", { name: "Asignaciones por revisar" })).getByRole("button", { name: "Revisar asignación" });
  mockUser = { id: "other-operator319", role: "OPERADOR" };
  act(() => storeTokens({ access_token: "other319", refresh_token: "other-refresh319" }));
  view.rerender(<Catalog/>);
  await screen.findByRole("button", { name: "Asignar orden OP-319" });
  expect(screen.queryByRole("region", { name: "Asignaciones por revisar" })).not.toBeInTheDocument();
  fireEvent.click(old); expect(mockRouter.push).not.toHaveBeenCalled();
});
it("preserves an invalid existing reminder and offers review rather than a new assignment", async () => {
  sessionStorage.setItem("delivery360-manager-assignment-v1:operator319:o", "{");
  render(<Catalog/>); await card();
  expect(screen.getByRole("region", { name: "Asignaciones por revisar" })).toHaveTextContent("Recordatorio no verificable");
  fireEvent.click(screen.getByRole("button", { name: "Revisar asignación OP-319" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/operations/orders/o/assignment");
  expect(assignmentRaw(mockUser.id, "o")).toBe("{");
});
it("keeps read navigation available when storage cannot be inspected, while new assignment stays blocked", async () => {
  sessionStorage.setItem("unrelated", "value");
  jest.spyOn(Storage.prototype, "key").mockImplementation(() => { throw Error("private storage error"); });
  render(<Catalog/>); await card();
  expect(screen.queryByRole("button", { name: "Asignar orden OP-319" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ver detalle OP-319" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/operator/orders/o");
});
it("does not offer management from stale detail after a failed refresh and clears it on denied refresh", async () => {
  render(<Detail/>); await screen.findByRole("button", { name: "Gestionar asignación" });
  jest.mocked(orderService.getById).mockRejectedValueOnce({ response: { status: 503, data: { detail: "private SQL" } } });
  fireEvent.click(screen.getByRole("button", { name: "Actualizar orden" })); const modal = await screen.findByRole("dialog");
  fireEvent.click(within(modal).getByRole("button", { name: "Cerrar" }));
  expect(screen.queryByRole("button", { name: "Gestionar asignación" })).not.toBeInTheDocument();
  jest.mocked(orderService.getById).mockRejectedValueOnce({ response: { status: 403 } });
  fireEvent.click(screen.getByRole("button", { name: "Reintentar" })); await screen.findByRole("dialog");
  expect(screen.queryByRole("region", { name: "Acceso a asignación de la orden" })).not.toBeInTheDocument();
  expect(screen.queryByText("Cliente privado 319")).not.toBeInTheDocument();
});
it.each(["CLIENTE", "AUDITOR", "REPARTIDOR"])("does not mount private readers for %s", role => {
  mockUser.role = role; render(<><Catalog/><Detail/></>);
  expect(orderService.getById).not.toHaveBeenCalled(); expect(readOrderCatalogPage).not.toHaveBeenCalled();
});
it.each(["ENTREGADO", "CANCELADO", "FALLIDO", "EN_RUTA", "RECOLECTADO", "EN_RECOLECCION"])("does not offer a new assignment in %s", status => {
  expect(canOfferStaffAssignment(row({ status }) as never)).toBe(false);
});
it("requires coherent initiated delivery for reassignment and quarantines contradictory links", () => {
  const assigned = row({ status: "ASIGNADO", assigned_rider_id: "r", rider_id: "r", delivery: { id: "d", order_id: "o", rider_id: "r", status: "INICIADA" } });
  expect(canOfferStaffAssignment(assigned as never)).toBe(true);
  expect(canOfferStaffAssignment({ ...assigned, delivery: { id: "d", order_id: "o", rider_id: "r", status: "EN_ROUTE" } } as never)).toBe(false);
  expect(canOfferStaffAssignment(row({ assigned_rider_id: "r", rider_id: "other" }) as never)).toBe(false);
  expect(canOfferStaffAssignment(row({ assignment_review: "review" }) as never)).toBe(false);
});
