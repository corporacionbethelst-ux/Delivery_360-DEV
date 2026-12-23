import { act, fireEvent, render, screen } from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/operations/orders/new/page";
import { OrderCreationReceiptLookup } from "@/components/orders/OrderCreationReceiptLookup";
import { OrderCreationLocalCopy } from "@/components/orders/OrderCreationLocalCopy";
import { loadCreationLookupCopy as load, saveCreationLookupCopy as save, removeVerifiedCreationLookupCopy as remove, removeReviewedCreationLookupCopy as retire } from "@/lib/order-creation-local-copy";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { downloadCreationLookupFile as download } from "@/lib/order-creation-lookup-file";
import { api } from "@/lib/api";
import { toast } from "@/lib/feedback";
const owner = "11111111-1111-4111-8111-111111111111", key = "abcdefab-cdef-4abc-8abc-abcdefabcdef", other = "22222222-2222-4222-8222-222222222222";
const slot = "delivery360-order-creation-review-v1:" + owner, raw = JSON.stringify({ version: 2, owner, request_key: key });
const receipt = { version: 1 as const, actor_id: owner, request_key: key, order_id: other, created_at: "2026-12-22T00:00:00Z", pricing: { version: 1 as const, revision: 1 as const, currency: "USD" as const, subtotal: "0.30", delivery_fee: "0.20", total: "0.50" } };
let mockAuth = { isAuthenticated: true, user: { id: owner, role: "SUPERADMIN" } };
jest.mock("@/stores/authStore", () => ({ useAuthStore: Object.assign(() => mockAuth, { getState: () => mockAuth }) }));
jest.mock("next/navigation", () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn() }) }));
jest.mock("@/lib/order-creation-local-copy");
jest.mock("@/lib/order-creation-lookup-file", () => ({ ...jest.requireActual("@/lib/order-creation-lookup-file"), downloadCreationLookupFile: jest.fn() }));
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn(), info: jest.fn() } }));
const onKey = jest.fn(() => true), loadMock = jest.mocked(load), saveMock = jest.mocked(save), removeMock = jest.mocked(remove);
const click = async (name: string) => { await act(async () => fireEvent.click(screen.getByRole("button", { name }))); };
const show = (mode: "save" | "load" | "remove" = "load", disabled = false) => render(mode === "save"
  ? <OrderCreationLocalCopy mode="save" owner={owner} requestKey={key} expectedRaw={raw} disabled={disabled} />
  : mode === "load" ? <OrderCreationLocalCopy mode="load" owner={owner} scope="initial" onKey={onKey} disabled={disabled} />
  : <OrderCreationLocalCopy mode="remove" owner={owner} receipt={receipt} disabled={disabled} />);
const open = () => click("Recuperar clave de este navegador");
beforeEach(() => {
  jest.resetAllMocks(); clearStoredTokens(); storeTokens({ access_token: "local211", refresh_token: "refresh211" });
  mockAuth = { isAuthenticated: true, user: { id: owner, role: "SUPERADMIN" } }; sessionStorage.clear(); sessionStorage.setItem(slot, raw);
  jest.mocked(retire).mockImplementation(async (_, __, ___, guard) => { guard(); return true; });
  onKey.mockReturnValue(true); loadMock.mockImplementation(async (_, guard) => { guard(); return key; });
  saveMock.mockImplementation(async (_, __, guard) => { guard(); }); removeMock.mockImplementation(async (_, __, ___, guard) => { guard(); return true; });
});
afterEach(() => { clearStoredTokens(); sessionStorage.clear(); });
it.each(["SUPERADMIN", "GERENTE", "OPERADOR"])("%s reads and applies explicitly without HTTP or replacing a reminder", async role => {
  mockAuth.user.role = role; show(); expect(load).not.toHaveBeenCalled(); await open(); expect(load).not.toHaveBeenCalled();
  await click("Leer clave local"); expect(screen.getByRole("status", { name: "Clave local leída" })).toHaveTextContent(key); expect(onKey).not.toHaveBeenCalled();
  await click("Usar clave local para consultar"); expect(onKey).toHaveBeenCalledWith(key); expect(load).toHaveBeenCalledTimes(2); expect(api.get).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled(); expect(sessionStorage.getItem(slot)).toBe(raw);
});
it.each(["CLIENTE", "AUDITOR", "REPARTIDOR"])("hides local references for %s", role => { mockAuth.user.role = role; show(); expect(screen.queryByRole("button")).not.toBeInTheDocument(); });
it("saves only the exact pending v2 reminder after an explicit confirmation", async () => {
  show("save"); expect(save).not.toHaveBeenCalled(); await click("Conservar clave en este navegador"); expect(save).not.toHaveBeenCalled();
  await click("Conservar clave local"); expect(save).toHaveBeenCalledWith(owner, key, expect.any(Function)); expect(sessionStorage.getItem(slot)).toBe(raw); expect(toast.success).toHaveBeenCalledTimes(1); expect(api.post).not.toHaveBeenCalled();
});
it.each(["changed", "removed", "legacy", "damaged"])("does not save a %s reminder", async change => {
  show("save"); await click("Conservar clave en este navegador");
  if (change === "removed") sessionStorage.removeItem(slot); else sessionStorage.setItem(slot, change === "changed" ? raw.replace(key, other) : change === "legacy" ? JSON.stringify({ version: 1, owner, nonce: key }) : "private-token");
  const before = sessionStorage.getItem(slot); await click("Conservar clave local"); expect(save).not.toHaveBeenCalled(); expect(screen.getByRole("alert")).not.toHaveTextContent("private-token"); expect(sessionStorage.getItem(slot)).toBe(before);
});
it("revalidates the reminder at the storage guard", async () => {
  show("save"); await click("Conservar clave en este navegador"); await click("Conservar clave local");
  sessionStorage.setItem(slot, raw.replace(key, other)); expect(() => saveMock.mock.calls[0][2]()).toThrow();
});
it.each(["actor", "role", "logout", "credentials"])("retires a stale control after %s", async change => {
  show(); const b = screen.getByRole("button");
  if (change === "actor") mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: other } };
  if (change === "role") mockAuth = { ...mockAuth, user: { ...mockAuth.user, role: "OPERADOR" } };
  if (change === "logout") mockAuth = { ...mockAuth, isAuthenticated: false };
  if (change === "credentials") act(() => storeTokens({ access_token: "rotated211", refresh_token: "rotated211r" }));
  await act(async () => fireEvent.click(b)); expect(screen.queryByRole("dialog")).not.toBeInTheDocument(); expect(load).not.toHaveBeenCalled();
});
it.each(["close", "unmount", "scope", "credentials", "disabled"])("discards a delayed local read after %s", async change => {
  let resolve!: (v: string) => void; loadMock.mockImplementationOnce(() => new Promise(r => { resolve = r; }));
  const view = show(); await open(); await click("Leer clave local");
  if (change === "close") await click("Cerrar clave local");
  if (change === "unmount") view.unmount();
  if (change === "scope") view.rerender(<OrderCreationLocalCopy mode="load" owner={owner} scope="edited" onKey={onKey} />);
  if (change === "disabled") view.rerender(<OrderCreationLocalCopy mode="load" owner={owner} scope="initial" onKey={onKey} disabled />);
  if (change === "credentials") act(() => storeTokens({ access_token: "late211", refresh_token: "late211r" }));
  await act(async () => resolve(key)); expect(screen.queryByRole("status", { name: "Clave local leída" })).not.toBeInTheDocument(); expect(onKey).not.toHaveBeenCalled();
});
it("reports absence without manufacturing a new key", async () => { loadMock.mockResolvedValueOnce(null); show(); await open(); await click("Leer clave local"); expect(screen.getByText(/No hay una clave conservada/)).toBeInTheDocument(); expect(screen.queryByRole("button", { name: "Usar clave local para consultar" })).not.toBeInTheDocument(); });
it.each(["save", "load", "remove"] as const)("keeps %s storage failures private and retryable", async mode => {
  show(mode); await click(mode === "save" ? "Conservar clave en este navegador" : mode === "load" ? "Recuperar clave de este navegador" : "Revisar copia local de clave");
  if (mode === "save") { saveMock.mockRejectedValueOnce(Error("private-token")); await click("Conservar clave local"); }
  else { loadMock.mockRejectedValueOnce(Error("private-token")); await click("Leer clave local"); }
  expect(screen.getByRole("alert")).not.toHaveTextContent("private-token"); expect(toast.success).not.toHaveBeenCalled(); expect(sessionStorage.getItem(slot)).toBe(raw);
});
it.each([null, other])("does not apply a copy replaced or removed in another tab", async changed => {
  show(); await open(); await click("Leer clave local"); loadMock.mockResolvedValueOnce(changed); await click("Usar clave local para consultar"); expect(onKey).not.toHaveBeenCalled(); expect(toast.info).not.toHaveBeenCalled(); expect(screen.getByRole("alert")).toBeInTheDocument();
});
it("honors rejection by the parent query", async () => { onKey.mockReturnValue(false); show(); await open(); await click("Leer clave local"); await click("Usar clave local para consultar"); expect(toast.info).not.toHaveBeenCalled(); expect(screen.getByRole("alert")).toBeInTheDocument(); });
it("suppresses a repeated read while storage is pending", async () => {
  let resolve!: (v: string) => void; loadMock.mockImplementationOnce(() => new Promise(r => { resolve = r; })); show(); await open();
  await click("Leer clave local"); await click("Leer clave local"); expect(load).toHaveBeenCalledTimes(1); await act(async () => resolve(key));
});
it("removes only after reading the key matching the already verified receipt", async () => {
  show("remove"); await click("Revisar copia local de clave"); expect(remove).not.toHaveBeenCalled(); await click("Leer clave local"); expect(remove).not.toHaveBeenCalled();
  await click("Retirar copia local verificada"); expect(remove).toHaveBeenCalledWith(owner, key, receipt, expect.any(Function)); expect(sessionStorage.getItem(slot)).toBe(raw); expect(api.get).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled();
});
it("preserves a local copy belonging to a different creation", async () => {
  loadMock.mockResolvedValueOnce(other); show("remove"); await click("Revisar copia local de clave"); await click("Leer clave local"); expect(screen.getByRole("button", { name: "Retirar copia local verificada" })).toBeDisabled(); expect(remove).not.toHaveBeenCalled();
});
it.each(["save", "load", "remove"] as const)("disables %s entry during a parent operation", mode => { show(mode, true); expect(screen.getByRole("button")).toBeDisabled(); });

it("loads into the real query with a separate explicit GET and unchanged reminder", async () => {
  jest.mocked(api.get).mockResolvedValue(receipt as never); render(<OrderCreationReceiptLookup />);
  await click("Buscar creación por clave"); await open(); await click("Leer clave local"); await click("Usar clave local para consultar");
  expect(screen.getByLabelText("Clave de creación a consultar")).toHaveValue(key); expect(api.get).not.toHaveBeenCalled();
  await click("Consultar creación"); expect(await screen.findByRole("status", { name: "Creación original verificada" })).toHaveTextContent("USD 0,50");
  expect(api.get).toHaveBeenCalledTimes(1); expect(api.post).not.toHaveBeenCalled(); expect(sessionStorage.getItem(slot)).toBe(raw);
});
it("retires the same local key from the confirmed form without another GET", async () => {
  jest.mocked(api.get).mockResolvedValue(receipt as never); render(<Page />); await screen.findByRole("button", { name: "Consultar comprobante" });
  await click("Consultar comprobante"); await screen.findByRole("region", { name: "Creación confirmada de orden" }); expect(api.get).toHaveBeenCalledTimes(1);
  await click("Revisar copia local de clave"); await click("Leer clave local"); await click("Retirar copia local verificada");
  expect(remove).toHaveBeenCalledWith(owner, key, receipt, expect.any(Function)); expect(api.get).toHaveBeenCalledTimes(1); expect(api.post).not.toHaveBeenCalled(); expect(sessionStorage.getItem(slot)).toBe(raw);
});

it("requires a prepared file and explicit review before retiring an unverified reference", async () => {
  show(); await open(); await click("Leer clave local"); expect(screen.queryByRole("button", { name: "Retirar referencia local tras revisar" })).not.toBeInTheDocument();
  await click("Guardar archivo de clave local"); expect(download).toHaveBeenCalledWith(owner, key); expect(screen.getByRole("button", { name: "Retirar referencia local tras revisar" })).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: "He guardado el archivo y revisado el resultado con un responsable." }));
  await click("Retirar referencia local tras revisar"); expect(retire).toHaveBeenCalledWith(owner, key, true, expect.any(Function)); expect(api.get).not.toHaveBeenCalled(); expect(api.post).not.toHaveBeenCalled(); expect(sessionStorage.getItem(slot)).toBe(raw);
});
it("does not offer retirement after a failed file download", async () => {
  jest.mocked(download).mockImplementationOnce(() => { throw Error("private-token"); }); show(); await open(); await click("Leer clave local"); await click("Guardar archivo de clave local");
  expect(screen.getByRole("alert")).not.toHaveTextContent("private-token"); expect(screen.queryByRole("checkbox")).not.toBeInTheDocument(); expect(retire).not.toHaveBeenCalled();
});
it("checks the saved identity again before preparing the file", async () => {
  show(); await open(); await click("Leer clave local"); loadMock.mockResolvedValueOnce(other); await click("Guardar archivo de clave local"); expect(download).not.toHaveBeenCalled(); expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
});
it.each(["close", "credentials", "scope"])("does not download a delayed local reference after %s", async change => {
  const view = show(); await open(); await click("Leer clave local"); let resolve!: (s: string) => void; loadMock.mockImplementationOnce(() => new Promise(r => { resolve = r; })); await click("Guardar archivo de clave local");
  if (change === "close") await click("Cerrar clave local");
  if (change === "credentials") act(() => storeTokens({ access_token: "archive211", refresh_token: "archive211r" }));
  if (change === "scope") view.rerender(<OrderCreationLocalCopy mode="load" owner={owner} scope="changed" onKey={onKey} />);
  await act(async () => resolve(key)); expect(download).not.toHaveBeenCalled(); expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
});
it("retires a prepared confirmation after credentials change", async () => {
  show(); await open(); await click("Leer clave local"); await click("Guardar archivo de clave local"); fireEvent.click(screen.getByRole("checkbox")); const b = screen.getByRole("button", { name: "Retirar referencia local tras revisar" });
  act(() => storeTokens({ access_token: "retired211", refresh_token: "retired211r" })); fireEvent.click(b); expect(retire).not.toHaveBeenCalled();
});
