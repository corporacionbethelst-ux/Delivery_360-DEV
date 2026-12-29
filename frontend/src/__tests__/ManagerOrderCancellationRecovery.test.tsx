import "@testing-library/jest-dom";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/operations/orders/page";
import { api } from "@/lib/api";
import { beginCancellationReminder, readCancellationReminder } from "@/lib/order-cancellation-reminder";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { clearFeedback } from "@/lib/feedback";
const mockRouter = { push: jest.fn(), replace: jest.fn() };
let mockUser: { id: string; role: string } | null = { id: "manager317", role: "GERENTE" };
let mockAuthenticated = true;
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter, usePathname: () => "/manager/operations/orders" }));
jest.mock("@/stores/authStore", () => ({ useAuthStore: () => ({ user: mockUser, isAuthenticated: mockAuthenticated }) }));
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), patch: jest.fn(), post: jest.fn() } }));
jest.mock("sonner", () => ({ toast: { success: jest.fn(), info: jest.fn(), dismiss: jest.fn() } }));
const order = { id: "order317", external_id: "CAT-317", status: "EN_RUTA", priority: "NORMAL", customer_name: "Cliente privado 317", delivery_address: "Dirección privada 317", created_at: "2026-12-01T12:00:00Z", items: [], currency: "USD", total: 0, assigned_rider_id: null, rider_id: null, delivery: null };
let rows: typeof order[];
const reason = "Cliente solicita cancelar la orden";
function baseRead(url: unknown) {
  const path = String(url);
  if (path.startsWith("/orders/page?")) {
    const query = new URL(path, "http://test").searchParams;
    const items = query.get("search") ? [] : rows;
    return { items, total: items.length, limit: Number(query.get("limit")), offset: Number(query.get("offset")) };
  }
  if (path === "/orders/order317") return { ...order, status: "CANCELADO", cancellation_reason: reason };
  return [];
}
function deferred<T>() { let resolve!: (v: T) => void; const promise = new Promise<T>(r => { resolve = r; }); return { promise, resolve }; }
beforeEach(() => {
  jest.resetAllMocks(); sessionStorage.clear(); clearFeedback(); clearStoredTokens();
  storeTokens({ access_token: "catalog317", refresh_token: "refresh317" });
  mockAuthenticated = true; mockUser = { id: "manager317", role: "GERENTE" }; rows = [order];
  jest.mocked(api.get).mockImplementation(async u => baseRead(u));
});
afterEach(() => { jest.restoreAllMocks(); clearFeedback(); clearStoredTokens(); });

it.each(["REPARTIDOR", "CLIENTE", "unknown"])("redirects an unauthorized role %s before private catalogue reads", async role => {
  mockUser!.role = role; render(<Page/>);
  await waitFor(() => expect(mockRouter.replace).toHaveBeenCalledWith("/login"));
  expect(api.get).not.toHaveBeenCalled(); expect(screen.queryByRole("article")).not.toBeInTheDocument();
});
it("rejects an unauthenticated manager before any private read", async () => {
  mockAuthenticated = false; render(<Page/>);
  await waitFor(() => expect(mockRouter.replace).toHaveBeenCalledWith("/login"));
  expect(api.get).not.toHaveBeenCalled();
});
it("allows the operational operator catalogue while withholding cancellation", async () => {
  mockUser!.role = "OPERADOR"; render(<Page/>);
  await screen.findByRole("article", { name: "Orden CAT-317" });
  expect(screen.getByRole("button", { name: "ENTREGADO" })).toBeEnabled();
  expect(screen.queryByRole("button", { name: /Cancelar orden/ })).not.toBeInTheDocument();
});
it("blocks cancellation and delivery commands for an unresolved order and keeps its reminder visible after filtering it out", async () => {
  beginCancellationReminder("manager317", order.id); render(<Page/>);
  const card = await screen.findByRole("article", { name: "Orden CAT-317" });
  expect(within(card).queryByRole("button", { name: "ENTREGADO" })).not.toBeInTheDocument();
  expect(within(card).queryByRole("button", { name: "FALLIDO" })).not.toBeInTheDocument();
  expect(within(card).queryByRole("button", { name: /Cancelar orden/ })).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Buscar órdenes"), { target: { value: "absent" } });
  fireEvent.click(screen.getByRole("button", { name: "Consultar filtros" }));
  await screen.findByText("No se encontraron órdenes.");
  expect(screen.getByRole("region", { name: "Cancelaciones por revisar" })).toHaveTextContent(order.id);
  expect(api.patch).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled();
});
it("blocks assignment controls for an unresolved pending order", async () => {
  rows = [{ ...order, status: "PENDIENTE" }];
  beginCancellationReminder("manager317", order.id); render(<Page/>);
  const card = await screen.findByRole("article", { name: "Orden CAT-317" });
  expect(within(card).queryByRole("button", { name: "Asignar", exact: true })).not.toBeInTheDocument();
  expect(api.patch).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled();
});
it.each([401, 403])("retires private cards and cancellation draft on a denied cancellation %s", async status => {
  render(<Page/>);
  fireEvent.click(await screen.findByRole("button", { name: "Cancelar orden CAT-317" }));
  fireEvent.change(screen.getByLabelText("Motivo obligatorio (8 a 500 caracteres)"), { target: { value: reason } });
  jest.mocked(api.patch).mockRejectedValue({ response: { status, data: { detail: "SQL credential" } } });
  fireEvent.click(screen.getByRole("button", { name: "Confirmar", exact: true }));
  const modal = await screen.findByRole("dialog", { name: "Revisa la consulta de órdenes" });
  expect(modal).toHaveTextContent("datos privados se retiraron");
  expect(screen.queryByRole("article", { hidden: true })).not.toBeInTheDocument();
  expect(screen.queryByText("Cliente privado 317")).not.toBeInTheDocument();
  expect(screen.queryByText(reason)).not.toBeInTheDocument(); expect(screen.queryByText(/SQL credential/)).not.toBeInTheDocument();
  expect(readCancellationReminder("manager317", order.id)).not.toBeNull();
});
it("keeps an old account receipt from refreshing or clearing evidence after role replacement", async () => {
  const result = deferred<any>(); jest.mocked(api.patch).mockReturnValue(result.promise);
  const view = render(<Page/>);
  fireEvent.click(await screen.findByRole("button", { name: "Cancelar orden CAT-317" }));
  fireEvent.change(screen.getByLabelText("Motivo obligatorio (8 a 500 caracteres)"), { target: { value: reason } });
  fireEvent.click(screen.getByRole("button", { name: "Confirmar", exact: true }));
  mockUser = { id: "manager317", role: "OPERADOR" }; view.rerender(<Page/>);
  await screen.findByRole("article", { name: "Orden CAT-317" });
  const count = jest.mocked(api.get).mock.calls.length;
  await act(async () => result.resolve({ ...order, status: "CANCELADO", cancellation_reason: reason }));
  expect(api.get).toHaveBeenCalledTimes(count);
  expect(readCancellationReminder("manager317", order.id)).not.toBeNull();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});
