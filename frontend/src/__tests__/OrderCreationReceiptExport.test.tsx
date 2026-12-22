import { act, fireEvent, render, screen } from "@testing-library/react";
import { OrderCreationReceiptExport } from "@/components/orders/OrderCreationReceiptExport";
import { OrderCreationReceiptLookup } from "@/components/orders/OrderCreationReceiptLookup";
import Page from "@/app/(dashboard)/manager/operations/orders/new/page";
import { downloadOrderCreationExport } from "@/lib/order-creation-export";
import { api } from "@/lib/api";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
import { toast } from "@/lib/feedback";
const actor = "11111111-1111-4111-8111-111111111111";
const key = "abcdefab-cdef-4abc-8abc-abcdefabcdef";
const order = "123e4567-e89b-42d3-a456-426614174000";
const expected = { actorId: actor, requestKey: key, orderId: order };
const r = { version: 1 as const, actor_id: actor, request_key: key, order_id: order, created_at: "2026-12-21T00:00:00Z",
  pricing: { version: 1 as const, revision: 1 as const, currency: "USD" as const, subtotal: "0.30", delivery_fee: "0.20", total: "0.50" } };
let mockAuth = { isAuthenticated: true, user: { id: actor, role: "SUPERADMIN" } };
jest.mock("@/stores/authStore", () => ({ useAuthStore: Object.assign(() => mockAuth, { getState: () => mockAuth }) }));
jest.mock("@/lib/order-creation-export", () => ({ downloadOrderCreationExport: jest.fn() }));
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn() } }));
jest.mock("next/navigation", () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn() }) }));
const download = jest.mocked(downloadOrderCreationExport);
const show = () => render(<OrderCreationReceiptExport receipt={r} expected={expected} />);
const click = () => fireEvent.click(screen.getByRole("button", { name: "Descargar comprobante de creación" }));
beforeEach(() => { jest.resetAllMocks(); sessionStorage.clear(); clearStoredTokens(); storeTokens({ access_token: "evidence209", refresh_token: "refresh209" }); mockAuth = { isAuthenticated: true, user: { id: actor, role: "SUPERADMIN" } }; jest.mocked(api.get).mockResolvedValue(r as never); });
afterEach(() => { clearStoredTokens(); sessionStorage.clear(); });
it.each(["SUPERADMIN", "GERENTE", "OPERADOR"])("downloads only after explicit action by original %s without API or storage changes", role => {
  mockAuth.user.role = role; sessionStorage.setItem("pending", "untouched"); show(); expect(download).not.toHaveBeenCalled();
  expect(screen.getByText(/sin firma digital/)).toBeInTheDocument(); click(); expect(download).toHaveBeenCalledWith(r, expected);
  expect(download).toHaveBeenCalledTimes(1); expect(api.get).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled(); expect(sessionStorage.getItem("pending")).toBe("untouched");
});
it.each(["CLIENTE", "REPARTIDOR", "AUDITOR"])("does not expose export for %s", role => { mockAuth.user.role = role; show(); expect(screen.queryByRole("button")).not.toBeInTheDocument(); });
it.each(["actor", "key", "order"])("does not expose mismatched expected %s", field => {
  render(<OrderCreationReceiptExport receipt={r} expected={{ ...expected, [field === "actor" ? "actorId" : field === "key" ? "requestKey" : "orderId"]: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa" }} />);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});
it("hides after logout", () => { mockAuth.isAuthenticated = false; show(); expect(screen.queryByRole("button")).not.toBeInTheDocument(); });
it.each(["actor", "role", "logout", "credentials"])("rejects stale click after %s changes, with no downloaded private data", change => {
  show(); const b = screen.getByRole("button");
  if (change === "actor") mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: order } };
  if (change === "role") mockAuth = { ...mockAuth, user: { ...mockAuth.user, role: "OPERADOR" } };
  if (change === "logout") mockAuth = { ...mockAuth, isAuthenticated: false };
  if (change === "credentials") act(() => storeTokens({ access_token: "new209", refresh_token: "new209r" }));
  fireEvent.click(b); expect(download).not.toHaveBeenCalled(); expect(screen.queryByRole("button", { name: "Descargar comprobante de creación" })).not.toBeInTheDocument();
});
it("keeps browser failures private in a central dialog, preserving the reminder and allowing explicit retry", () => {
  sessionStorage.setItem("pending", "unchanged"); download.mockImplementationOnce(() => { throw Error("private token209"); }); show(); click();
  const d = screen.getByRole("dialog", { name: "No se pudo preparar la copia" }); expect(d).not.toHaveTextContent("private token209"); expect(d).toHaveTextContent("no se envió otra orden");
  expect(toast.success).not.toHaveBeenCalled(); fireEvent.click(screen.getByRole("button", { name: "Entendido" })); click();
  expect(download).toHaveBeenCalledTimes(2); expect(toast.success).toHaveBeenCalledTimes(1); expect(sessionStorage.getItem("pending")).toBe("unchanged");
});
it("retires an open download error on credential rotation", () => {
  download.mockImplementationOnce(() => { throw Error(); }); show(); click(); expect(screen.getByRole("dialog")).toBeInTheDocument();
  act(() => storeTokens({ access_token: "rotated209", refresh_token: "rotated209r" })); expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});
it("exports the lookup result without another GET, POST or reminder change", async () => {
  sessionStorage.setItem("pending", "unchanged"); render(<OrderCreationReceiptLookup />);
  fireEvent.click(screen.getByRole("button", { name: "Buscar creación por clave" })); fireEvent.change(screen.getByLabelText("Clave de creación a consultar"), { target: { value: key } });
  fireEvent.click(screen.getByRole("button", { name: "Consultar creación" })); await screen.findByRole("status", { name: "Creación original verificada" }); click();
  expect(download).toHaveBeenCalledWith(r, expected); expect(api.get).toHaveBeenCalledTimes(1); expect(api.post).not.toHaveBeenCalled(); expect(sessionStorage.getItem("pending")).toBe("unchanged");
});
it("does not retain a download after editing or closing the lookup", async () => {
  render(<OrderCreationReceiptLookup />); fireEvent.click(screen.getByRole("button", { name: "Buscar creación por clave" })); fireEvent.change(screen.getByLabelText("Clave de creación a consultar"), { target: { value: key } }); fireEvent.click(screen.getByRole("button", { name: "Consultar creación" }));
  await screen.findByRole("button", { name: "Descargar comprobante de creación" }); fireEvent.change(screen.getByLabelText("Clave de creación a consultar"), { target: { value: order } }); expect(screen.queryByRole("button", { name: "Descargar comprobante de creación" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Cerrar consulta" })); expect(download).not.toHaveBeenCalled();
});
it.each(["SUPERADMIN", "GERENTE", "OPERADOR"])("exports recovered creation confirmation for %s without clearing its pending record", async role => {
  mockAuth.user.role = role; const slot = `delivery360-order-creation-review-v1:${actor}`; const raw = JSON.stringify({ version: 2, owner: actor, request_key: key }); sessionStorage.setItem(slot, raw);
  render(<Page />); fireEvent.click(await screen.findByRole("button", { name: "Consultar comprobante" })); await screen.findByRole("region", { name: "Creación confirmada de orden" });
  click(); expect(download).toHaveBeenCalledWith(r, expected); expect(sessionStorage.getItem(slot)).toBe(raw); expect(api.get).toHaveBeenCalledTimes(1); expect(api.post).not.toHaveBeenCalled();
});
