import { act, fireEvent, render, screen } from "@testing-library/react";
import { OrderCreationLookupFileExport, OrderCreationLookupFileInput } from "@/components/orders/OrderCreationLookupFiles";
import { OrderCreationReceiptLookup } from "@/components/orders/OrderCreationReceiptLookup";
import Page from "@/app/(dashboard)/manager/operations/orders/new/page";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
import { api } from "@/lib/api";
import { toast } from "@/lib/feedback";
const actor = "11111111-1111-4111-8111-111111111111", key = "abcdefab-cdef-4abc-8abc-abcdefabcdef", other = "123e4567-e89b-42d3-a456-426614174000";
const slot = `delivery360-order-creation-review-v1:${actor}`, raw = JSON.stringify({ version: 2, owner: actor, request_key: key });
const text = JSON.stringify({ format: "delivery360.order-creation-lookup", version: 1, actor_id: actor, request_key: key });
let mockAuth = { isAuthenticated: true, user: { id: actor, role: "SUPERADMIN" } };
jest.mock("@/stores/authStore", () => ({ useAuthStore: Object.assign(() => mockAuth, { getState: () => mockAuth }) }));
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn(), info: jest.fn() } }));
jest.mock("next/navigation", () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn() }) }));
const onKey = jest.fn(() => true);
const showInput = (scope = "initial") => render(<OrderCreationLookupFileInput owner={actor} scope={scope} disabled={false} onKey={onKey} />);
const open = () => fireEvent.click(screen.getByRole("button", { name: "Cargar archivo de clave" }));
const select = async (contents = text, file?: File) => {
  const f = file ?? new File([contents], "clave.json", { type: "application/json" });
  if (!file) Object.defineProperty(f, "text", { value: jest.fn().mockResolvedValue(contents) });
  await act(async () => fireEvent.change(screen.getByLabelText("Archivo de clave de creación"), { target: { files: [f] } })); return f;
};
beforeEach(() => { jest.resetAllMocks(); onKey.mockReturnValue(true); clearStoredTokens(); storeTokens({ access_token: "files210", refresh_token: "refresh210" }); mockAuth = { isAuthenticated: true, user: { id: actor, role: "SUPERADMIN" } }; sessionStorage.clear(); URL.createObjectURL = jest.fn(() => "blob:210"); URL.revokeObjectURL = jest.fn(); });
afterEach(() => { clearStoredTokens(); sessionStorage.clear(); });
it.each(["SUPERADMIN", "GERENTE", "OPERADOR"])("%s explicitly loads a key without HTTP or replacing a reminder", async role => {
  mockAuth.user.role = role; sessionStorage.setItem(slot, raw); showInput(); expect(api.get).not.toHaveBeenCalled(); open(); await select();
  expect(await screen.findByRole("status", { name: "Clave de archivo leída" })).toHaveTextContent(key); expect(onKey).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Usar clave para consultar" })); expect(onKey).toHaveBeenCalledWith(key);
  expect(api.get).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled(); expect(sessionStorage.getItem(slot)).toBe(raw); expect(toast.info).toHaveBeenCalledTimes(1);
});
it.each(["CLIENTE", "AUDITOR", "REPARTIDOR"])("does not expose files for %s", role => {
  mockAuth.user.role = role; showInput(); expect(screen.queryByRole("button")).not.toBeInTheDocument();
});
it.each(["actor", "role", "logout", "credentials"])("does not open a stale import action after %s changes", change => {
  showInput(); const b = screen.getByRole("button");
  if (change === "actor") mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: other } };
  if (change === "role") mockAuth = { ...mockAuth, user: { ...mockAuth.user, role: "OPERADOR" } };
  if (change === "logout") mockAuth = { ...mockAuth, isAuthenticated: false };
  if (change === "credentials") act(() => storeTokens({ access_token: "rotated210", refresh_token: "rotated210r" }));
  fireEvent.click(b); expect(screen.queryByRole("dialog")).not.toBeInTheDocument(); expect(onKey).not.toHaveBeenCalled();
});
it.each(["bad-json", "other-account", "receipt", "legacy"])("keeps invalid %s local and private", async kind => {
  showInput(); open(); await select(kind === "bad-json" ? "private_token210" : kind === "other-account" ? text.replace(actor, other) : kind === "receipt" ? text.replace("order-creation-lookup", "order-creation-receipt") : JSON.stringify({ version: 1, owner: actor, nonce: key }));
  expect(screen.getByRole("alert")).not.toHaveTextContent("private_token210"); expect(onKey).not.toHaveBeenCalled(); expect(api.get).not.toHaveBeenCalled();
});
it.each([0, 4097])("rejects a file of %s bytes before reading it", async size => {
  const f = new File(["x".repeat(size)], "private.json"); const read = jest.fn(); Object.defineProperty(f, "text", { value: read });
  showInput(); open(); await select("", f); expect(read).not.toHaveBeenCalled(); expect(screen.getByRole("alert")).toHaveTextContent("4 KB");
});
it("keeps file read failures private", async () => {
  const f = new File([text], "private.json"); Object.defineProperty(f, "text", { value: jest.fn().mockRejectedValue(Error("private token")) });
  showInput(); open(); await select("", f); expect(screen.getByRole("alert")).not.toHaveTextContent("private token"); expect(onKey).not.toHaveBeenCalled();
});
it.each(["close", "unmount", "credentials", "scope"])("discards a delayed file after %s", async change => {
  let resolve!: (s: string) => void; const f = new File([text], "file.json"); Object.defineProperty(f, "text", { value: () => new Promise<string>(r => { resolve = r; }) });
  const view = showInput(); open(); await select("", f);
  if (change === "close") fireEvent.click(screen.getByRole("button", { name: "Cerrar archivo" }));
  if (change === "unmount") view.unmount();
  if (change === "credentials") act(() => storeTokens({ access_token: "new210", refresh_token: "new210r" }));
  if (change === "scope") view.rerender(<OrderCreationLookupFileInput owner={actor} scope="edited" disabled={false} onKey={onKey} />);
  await act(async () => resolve(text)); expect(onKey).not.toHaveBeenCalled(); expect(screen.queryByRole("status", { name: "Clave de archivo leída" })).not.toBeInTheDocument();
});
it("lets a newer file win over a delayed older one", async () => {
  let resolve!: (s: string) => void; const f = new File([text], "old.json"); Object.defineProperty(f, "text", { value: () => new Promise<string>(r => { resolve = r; }) });
  showInput(); open(); await select("", f); await select(text.replace(key, other)); await act(async () => resolve(text));
  expect(screen.getByRole("status", { name: "Clave de archivo leída" })).toHaveTextContent(other);
});
it("does not apply a parsed file after credentials change", async () => {
  showInput(); open(); await select(); const b = screen.getByRole("button", { name: "Usar clave para consultar" });
  act(() => storeTokens({ access_token: "changed210", refresh_token: "changed210r" })); fireEvent.click(b); expect(onKey).not.toHaveBeenCalled();
});
it("honors a parent rejection without reporting that the key loaded", async () => {
  onKey.mockReturnValue(false); showInput(); open(); await select(); fireEvent.click(screen.getByRole("button", { name: "Usar clave para consultar" }));
  expect(screen.getByRole("alert")).toHaveTextContent("No se pudo cargar"); expect(toast.info).not.toHaveBeenCalled();
});
it("disables import while the server query is pending", () => {
  render(<OrderCreationLookupFileInput owner={actor} scope="query" disabled onKey={onKey} />); expect(screen.getByRole("button")).toBeDisabled();
});
describe("exact pending reminder export", () => {
  let click: jest.SpyInstance;
  const show = () => render(<OrderCreationLookupFileExport owner={actor} requestKey={key} expectedRaw={raw} />);
  const save = () => fireEvent.click(screen.getByRole("button", { name: "Guardar clave para consultar" }));
  beforeEach(() => { sessionStorage.setItem(slot, raw); click = jest.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {}); });
  afterEach(() => click.mockRestore());
  it.each(["SUPERADMIN", "GERENTE", "OPERADOR"])("%s exports only on click with unchanged storage", role => {
    mockAuth.user.role = role; show(); expect(click).not.toHaveBeenCalled(); save(); expect(click).toHaveBeenCalledTimes(1);
    expect(sessionStorage.getItem(slot)).toBe(raw); expect(api.get).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled();
  });
  it.each(["changed", "removed", "legacy", "malformed"])("does not export a %s reminder", state => {
    show(); if (state === "removed") sessionStorage.removeItem(slot); else sessionStorage.setItem(slot, state === "changed" ? raw.replace(key, other) : state === "legacy" ? JSON.stringify({ version: 1, owner: actor, nonce: key }) : "private token");
    const before = sessionStorage.getItem(slot); save(); expect(click).not.toHaveBeenCalled(); expect(screen.getByRole("dialog")).not.toHaveTextContent("private token"); expect(sessionStorage.getItem(slot)).toBe(before);
  });
  it("keeps a browser download failure in a central dialog", () => {
    click.mockImplementationOnce(() => { throw Error("private token"); }); show(); save(); const d = screen.getByRole("dialog", { name: "No se pudo guardar la clave" });
    expect(d).not.toHaveTextContent("private token"); fireEvent.click(screen.getByRole("button", { name: "Entendido" })); save(); expect(click).toHaveBeenCalledTimes(2); expect(sessionStorage.getItem(slot)).toBe(raw);
  });
  it("rejects a stale export click after credential rotation", () => {
    show(); const b = screen.getByRole("button"); act(() => storeTokens({ access_token: "export-other210", refresh_token: "export-other210r" })); fireEvent.click(b); expect(click).not.toHaveBeenCalled();
  });
});
it("loads a file into lookup without HTTP until the separate explicit query", async () => {
  const receipt = { version: 1, actor_id: actor, request_key: key, order_id: other, created_at: "2026-12-21T00:00:00Z", pricing: { version: 1, revision: 1, currency: "USD", subtotal: "0.30", delivery_fee: "0.20", total: "0.50" } };
  jest.mocked(api.get).mockResolvedValue(receipt as never); sessionStorage.setItem(slot, raw); render(<OrderCreationReceiptLookup />);
  fireEvent.click(screen.getByRole("button", { name: "Buscar creación por clave" })); open(); await select(); fireEvent.click(screen.getByRole("button", { name: "Usar clave para consultar" }));
  expect(screen.getByLabelText("Clave de creación a consultar")).toHaveValue(key); expect(api.get).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Consultar creación" })); await screen.findByRole("status", { name: "Creación original verificada" });
  expect(api.get).toHaveBeenCalledTimes(1); expect(api.post).not.toHaveBeenCalled(); expect(sessionStorage.getItem(slot)).toBe(raw);
});
it("offers the minimal file only for a current v2 pending reminder", async () => {
  sessionStorage.setItem(slot, raw); render(<Page />); expect(await screen.findByRole("button", { name: "Guardar clave para consultar" })).toBeInTheDocument(); expect(api.post).not.toHaveBeenCalled();
});
