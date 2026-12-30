import "@testing-library/jest-dom";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/operations/orders/page";
import { api } from "@/lib/api";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { clearFeedback } from "@/lib/feedback";
import { saveAssignmentIntent, assignmentRaw } from "@/lib/manager-order-assignment";
const mockRouter = { push: jest.fn(), replace: jest.fn() };
let mockUser = { id: "staff318", role: "GERENTE" };
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter, usePathname: () => "/manager/operations/orders" }));
jest.mock("@/stores/authStore", () => ({ useAuthStore: () => ({ user: mockUser, isAuthenticated: true }) }));
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), patch: jest.fn(), post: jest.fn() } }));
const order = { id: "order-318", external_id: "CAT-318", status: "PENDIENTE", priority: "NORMAL", customer_name: "Synthetic", delivery_address: "Destination", created_at: "2026-12-01T12:00:00Z", currency: "USD", total: 0, items: [], assigned_rider_id: null, rider_id: null, delivery: null };
const remember = (id = order.id) => saveAssignmentIntent({ version: 1, owner: mockUser.id, order: id, key: "existing-intent", mode: "manual", rider: "r" });
let rows: typeof order[];
beforeEach(() => {
  jest.resetAllMocks(); sessionStorage.clear(); clearFeedback(); clearStoredTokens();
  storeTokens({ access_token: "catalog318", refresh_token: "refresh318" });
  mockUser = { id: "staff318", role: "GERENTE" }; rows = [order];
  jest.mocked(api.get).mockImplementation(async u => {
    const path = String(u);
    if (!path.startsWith("/orders/page?")) return [];
    const query = new URL(path, "http://test").searchParams;
    const items = query.get("search") ? [] : rows;
    return { items, total: items.length, limit: Number(query.get("limit")), offset: Number(query.get("offset")) };
  });
});
afterEach(() => { jest.restoreAllMocks(); clearFeedback(); clearStoredTokens(); });

it.each(["GERENTE", "SUPERADMIN", "OPERADOR"])("opens the dedicated verified route for %s without submitting in the catalogue", async role => {
  mockUser.role = role; render(<Page/>);
  fireEvent.click(await screen.findByRole("button", { name: "Asignar" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/operations/orders/order-318/assignment");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(api.patch).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled();
});
it("routes an eligible initiated reassignment through the same verified flow", async () => {
  rows = [{ ...order, status: "ASIGNADO", assigned_rider_id: "r", rider_id: "r", assigned_rider: { id: "r" }, delivery: { id: "d", order_id: order.id, rider_id: "r", status: "INICIADA" } } as never];
  render(<Page/>); fireEvent.click(await screen.findByRole("button", { name: "Reasignar" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/operations/orders/order-318/assignment"); expect(api.patch).not.toHaveBeenCalled();
});
it("blocks cancellation and assignment for an existing detail reminder and permits only its read/review route", async () => {
  const raw = remember(); render(<Page/>);
  const card = await screen.findByRole("article", { name: "Orden CAT-318" });
  expect(within(card).queryByRole("button", { name: "Asignar" })).not.toBeInTheDocument();
  expect(within(card).queryByRole("button", { name: /Cancelar orden/ })).not.toBeInTheDocument();
  const panel = screen.getByRole("region", { name: "Asignaciones por revisar" });
  fireEvent.click(within(panel).getByRole("button", { name: "Revisar asignación" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/operations/orders/order-318/assignment");
  expect(assignmentRaw(mockUser.id, order.id)).toBe(raw); expect(api.patch).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled();
});
it("blocks delivery and failure controls for the order with a pending assignment", async () => {
  rows = [{ ...order, status: "EN_RUTA" }]; remember(); render(<Page/>);
  const card = await screen.findByRole("article", { name: "Orden CAT-318" });
  expect(within(card).queryByRole("button", { name: "ENTREGADO" })).not.toBeInTheDocument();
  expect(within(card).queryByRole("button", { name: "FALLIDO" })).not.toBeInTheDocument();
  expect(api.patch).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled();
});
it("keeps recovery discoverable when the order is filtered out, without exposing the stored rider", async () => {
  remember(); render(<Page/>); await screen.findByRole("article");
  fireEvent.change(screen.getByLabelText("Buscar órdenes"), { target: { value: "absent" } });
  fireEvent.click(screen.getByRole("button", { name: "Consultar filtros" }));
  await screen.findByText("No se encontraron órdenes.");
  const panel = screen.getByRole("region", { name: "Asignaciones por revisar" });
  expect(panel).toHaveTextContent(order.id); expect(panel).not.toHaveTextContent("Repartidor solicitado");
  expect(api.patch).not.toHaveBeenCalled();
});
it("observes a reminder introduced after rendering before navigating to a new assignment", async () => {
  render(<Page/>); const button = await screen.findByRole("button", { name: "Asignar" }); remember();
  fireEvent.click(button);
  expect(mockRouter.push).not.toHaveBeenCalled();
  await screen.findByRole("region", { name: "Asignaciones por revisar" });
  expect(api.patch).not.toHaveBeenCalled();
});
it("observes raw credential replacement before navigating from the old account", async () => {
  render(<Page/>); const button = await screen.findByRole("button", { name: "Asignar" });
  localStorage.setItem("access_token", "replacement318");
  fireEvent.click(button); expect(mockRouter.push).not.toHaveBeenCalled();
});
it("keeps a malformed existing record and blocks commands instead of treating it as no pending send", async () => {
  sessionStorage.setItem("delivery360-manager-assignment-v1:staff318:order-318", "{");
  render(<Page/>); const card = await screen.findByRole("article");
  expect(screen.getByRole("region", { name: "Asignaciones por revisar" })).toHaveTextContent("Recordatorio no verificable");
  expect(within(card).queryByRole("button", { name: "Asignar" })).not.toBeInTheDocument();
  expect(sessionStorage.getItem("delivery360-manager-assignment-v1:staff318:order-318")).toBe("{");
});
it("does not list another account's reminders", async () => {
  remember(); mockUser = { id: "another-staff", role: "GERENTE" };
  render(<Page/>); await screen.findByRole("article");
  await waitFor(() => expect(screen.queryByRole("region", { name: "Asignaciones por revisar" })).not.toBeInTheDocument());
  expect(screen.getByRole("button", { name: "Asignar" })).toBeEnabled();
});
