import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { OrderCreationReceiptLookup } from "@/components/orders/OrderCreationReceiptLookup";
import Page from "@/app/(dashboard)/manager/operations/orders/new/page";
import { api } from "@/lib/api";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
const actor = "11111111-1111-4111-8111-111111111111";
const key = "11111111-1111-4111-8111-111111111120";
const order = "123e4567-e89b-42d3-a456-426614174000";
let mockAuth = { isAuthenticated: true, user: { id: actor, role: "SUPERADMIN" } };
const mockRouter = { push: jest.fn(), replace: jest.fn(), back: jest.fn() };
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter }));
jest.mock("@/stores/authStore", () => ({ useAuthStore: Object.assign(() => mockAuth, { getState: () => mockAuth }) }));
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
const receipt = () => ({ version: 1, actor_id: actor, request_key: key, order_id: order,
  created_at: "2026-12-21T00:00:00Z", pricing: { version: 1, revision: 1, currency: "USD", subtotal: "0.30", delivery_fee: "0.20", total: "0.50" } });
const get = jest.mocked(api.get);
const open = () => fireEvent.click(screen.getByRole("button", { name: "Buscar creación por clave" }));
const query = (value = key) => { fireEvent.change(screen.getByLabelText("Clave de creación a consultar"), { target: { value } }); fireEvent.click(screen.getByRole("button", { name: "Consultar creación" })); };
const verified = () => screen.findByRole("status", { name: "Creación original verificada" });
beforeEach(() => { jest.resetAllMocks(); sessionStorage.clear(); clearStoredTokens(); storeTokens({ access_token: "lookup208", refresh_token: "refresh208" }); mockAuth = { isAuthenticated: true, user: { id: actor, role: "SUPERADMIN" } }; get.mockResolvedValue(receipt() as never); });
afterEach(() => { clearStoredTokens(); sessionStorage.clear(); });
it.each(["SUPERADMIN", "GERENTE", "OPERADOR"])("reads original exact USD only on explicit action by %s, then navigates explicitly", async role => {
  mockAuth.user.role = role; sessionStorage.setItem("untouched", "pending"); render(<OrderCreationReceiptLookup />); open();
  expect(get).not.toHaveBeenCalled(); query("  " + key + "  "); const result = await verified();
  expect(result).toHaveTextContent(order); expect(result).toHaveTextContent("0,30"); expect(result).toHaveTextContent("0,20"); expect(result).toHaveTextContent("0,50");
  expect(result).toHaveTextContent("20/12/26"); expect(result).toHaveTextContent("No confirma un cobro");
  expect(get).toHaveBeenCalledWith("/orders/creation-requests/" + key);
  expect(api.post).not.toHaveBeenCalled(); expect(sessionStorage.getItem("untouched")).toBe("pending"); expect(mockRouter.push).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Ver estado actual de la orden" }));
  expect(mockRouter.push).toHaveBeenCalledWith(role === "OPERADOR" ? `/operator/orders/${order}` : `/manager/operations/orders/${order}`);
});
it.each(["", "bad-key", key + "suffix"])("rejects invalid UUID %s without HTTP", value => { render(<OrderCreationReceiptLookup />); open(); query(value); expect(get).not.toHaveBeenCalled(); expect(screen.getByRole("alert")).toHaveTextContent("UUID completa"); });
it("canonicalizes a manually copied uppercase UUID before identity validation", async () => {
  const canonical = "abcdefab-cdef-4abc-8abc-abcdefabcdef";
  get.mockResolvedValueOnce({ ...receipt(), request_key: canonical } as never);
  render(<OrderCreationReceiptLookup />); open(); query("  " + canonical.toUpperCase() + "  ");
  expect(await verified()).toHaveTextContent(canonical);
  expect(get).toHaveBeenCalledWith("/orders/creation-requests/" + canonical);
});
it.each([404, 401, 403, 500])("keeps HTTP%s private and never offers a creation or navigation", async status => {
  get.mockRejectedValueOnce({ status, message: "private server details" }); render(<OrderCreationReceiptLookup />); open(); query();
  expect(await screen.findByRole("alert")).not.toHaveTextContent("private server details");
  expect(screen.queryByRole("status", { name: "Creación original verificada" })).not.toBeInTheDocument(); expect(screen.queryByRole("button", { name: "Ver estado actual de la orden" })).not.toBeInTheDocument(); expect(api.post).not.toHaveBeenCalled();
  if (status === 404) expect(screen.getByRole("alert")).toHaveTextContent("no demuestra");
});
it.each(["actor", "key", "id", "date", "revision", "currency", "sum", "extra"])("does not display a contradictory %s receipt", async field => {
  const r = receipt(); if (field === "actor") r.actor_id = order; if (field === "key") r.request_key = order;
  if (field === "id") r.order_id = "bad"; if (field === "date") r.created_at = "2026-02-30T00:00:00Z";
  if (field === "revision") r.pricing.revision = 2; if (field === "currency") r.pricing.currency = "VES";
  if (field === "sum") r.pricing.total = "0.60"; if (field === "extra") Object.assign(r, { private: "secret" });
  get.mockResolvedValueOnce(r as never); render(<OrderCreationReceiptLookup />); open(); query(); expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo verificar"); expect(screen.queryByRole("button", { name: "Ver estado actual de la orden" })).not.toBeInTheDocument();
});
it("reserves one GET synchronously against double click", async () => {
  let resolve!: (value: unknown) => void; get.mockReturnValueOnce(new Promise(r => { resolve = r; }) as never); render(<OrderCreationReceiptLookup />); open();
  fireEvent.change(screen.getByLabelText("Clave de creación a consultar"), { target: { value: key } }); const b = screen.getByRole("button", { name: "Consultar creación" });
  act(() => { b.click(); b.click(); }); expect(get).toHaveBeenCalledTimes(1); await act(async () => resolve(receipt())); await verified();
});
it("retires the old receipt immediately when the query text changes", async () => { render(<OrderCreationReceiptLookup />); open(); query(); await verified(); fireEvent.change(screen.getByLabelText("Clave de creación a consultar"), { target: { value: order } }); expect(screen.queryByRole("status", { name: "Creación original verificada" })).not.toBeInTheDocument(); expect(get).toHaveBeenCalledTimes(1); });
it("ignores a late reply after closing", async () => {
  let resolve!: (v: unknown) => void; get.mockReturnValueOnce(new Promise(r => { resolve = r; }) as never); render(<OrderCreationReceiptLookup />); open(); query(); fireEvent.click(screen.getByRole("button", { name: "Cerrar consulta" })); await act(async () => resolve(receipt())); open(); expect(screen.queryByRole("status", { name: "Creación original verificada" })).not.toBeInTheDocument(); expect(screen.getByLabelText("Clave de creación a consultar")).toHaveValue("");
});
it("a new query wins over an older closed request", async () => {
  let resolve!: (v: unknown) => void; get.mockReturnValueOnce(new Promise(r => { resolve = r; }) as never); render(<OrderCreationReceiptLookup />); open(); query(); fireEvent.click(screen.getByRole("button", { name: "Cerrar consulta" })); open(); query(); await verified(); await act(async () => resolve({ ...receipt(), order_id: key })); expect(screen.getByRole("status", { name: "Creación original verificada" })).toHaveTextContent(order);
});
it("hides verified private data on a credential generation change", async () => { render(<OrderCreationReceiptLookup />); open(); query(); await verified(); act(() => storeTokens({ access_token: "other208", refresh_token: "other208r" })); expect(screen.queryByRole("dialog")).not.toBeInTheDocument(); expect(mockRouter.push).not.toHaveBeenCalled(); });
it("rejects an account switched before the click continuation", () => { render(<OrderCreationReceiptLookup />); open(); fireEvent.change(screen.getByLabelText("Clave de creación a consultar"), { target: { value: key } }); const button = screen.getByRole("button", { name: "Consultar creación" }); mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: order } }; fireEvent.click(button); expect(get).not.toHaveBeenCalled(); });
it("ignores a response after unmount without publishing or navigating", async () => { let resolve!: (v: unknown) => void; get.mockReturnValueOnce(new Promise(r => { resolve = r; }) as never); const view = render(<OrderCreationReceiptLookup />); open(); query(); view.unmount(); await act(async () => resolve(receipt())); expect(mockRouter.push).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled(); });
it.each(["CLIENTE", "AUDITOR", "REPARTIDOR"])("does not expose a lookup to %s", role => { mockAuth.user.role = role; render(<OrderCreationReceiptLookup />); expect(screen.queryByRole("button")).not.toBeInTheDocument(); });
it("shows a conserved request key while lookup never clears or replaces that reminder", async () => {
  const slot = `delivery360-order-creation-review-v1:${actor}`; const raw = JSON.stringify({ version: 2, owner: actor, request_key: key }); sessionStorage.setItem(slot, raw);
  render(<Page />); expect(await screen.findByLabelText("Clave de creación conservada")).toHaveValue(key); expect(get).not.toHaveBeenCalled(); open(); expect(screen.getByLabelText("Clave de creación a consultar")).toHaveValue(""); query(); await verified(); expect(sessionStorage.getItem(slot)).toBe(raw); expect(api.post).not.toHaveBeenCalled();
});
it("never reinterprets a legacy nonce as a recoverable server key", async () => {
  const slot = `delivery360-order-creation-review-v1:${actor}`; const raw = JSON.stringify({ version: 1, owner: actor, nonce: key }); sessionStorage.setItem(slot, raw); render(<Page />); await waitFor(() => expect(screen.getByRole("region", { name: "Revisión de creación pendiente" })).toBeInTheDocument()); expect(screen.queryByLabelText("Clave de creación conservada")).not.toBeInTheDocument(); expect(get).not.toHaveBeenCalled(); expect(sessionStorage.getItem(slot)).toBe(raw);
});
it("also sends an operator's original confirmed-creation action to its authorized detail route", async () => {
  mockAuth.user.role = "OPERADOR"; sessionStorage.setItem(`delivery360-order-creation-review-v1:${actor}`, JSON.stringify({ version: 2, owner: actor, request_key: key }));
  render(<Page />); fireEvent.click(await screen.findByRole("button", { name: "Consultar comprobante" }));
  const button = await screen.findByRole("button", { name: "Ver orden creada" }); fireEvent.click(button);
  expect(mockRouter.push).toHaveBeenCalledWith(`/operator/orders/${order}`); expect(api.post).not.toHaveBeenCalled();
});
