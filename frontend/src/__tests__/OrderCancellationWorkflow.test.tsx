import "@testing-library/jest-dom";
import { useState } from "react";
import { saveAssignmentIntent, assignmentRaw } from "@/lib/manager-order-assignment";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { OrderCancellationWorkflow } from "@/components/orders/OrderCancellationWorkflow";
import { useOrderCancellationGuard } from "@/hooks/useOrderCancellationGuard";
import { beginCancellationReminder, readCancellationReminder } from "@/lib/order-cancellation-reminder";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { clearFeedback } from "@/lib/feedback";
import { api } from "@/lib/api";

jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), patch: jest.fn() } }));
jest.mock("sonner", () => ({ toast: { success: jest.fn(), info: jest.fn(), dismiss: jest.fn() } }));
const owner = "manager-317";
const order = { id: "order-317", external_id: "ORD-317", status: "PENDIENTE", customer_name: "Private client", delivery_address: "Private address", priority: "NORMAL", created_at: "2026-12-01T12:00:00Z", items: [], currency: "USD", total: 0, assigned_rider_id: null, rider_id: null, delivery: null };
const reason = "Cliente solicitó cancelar la entrega";
const onRefresh = jest.fn(async () => null), onDenied = jest.fn(), onBusy = jest.fn();
function Harness({ account = owner, allowed = true, initiallyOpen = true }: { account?: string; allowed?: boolean; initiallyOpen?: boolean }) {
  const guard = useOrderCancellationGuard(account);
  const [open, setOpen] = useState(initiallyOpen);
  return <><button onClick={() => setOpen(true)}>Abrir propuesta</button>
    <OrderCancellationWorkflow owner={account} canCancel={allowed} proposal={open ? { id: order.id, externalId: order.external_id } : null} guard={guard} onClose={() => setOpen(false)} onRefresh={onRefresh} onDenied={onDenied} onBusy={onBusy}/>
    <output aria-label="Bloqueo">{String(guard.isBlocked(order.id))}</output></>;
}
function deferred<T>() { let resolve!: (v: T) => void, reject!: (v: unknown) => void; const promise = new Promise<T>((a, b) => { resolve = a; reject = b; }); return { promise, resolve, reject }; }
async function fill() {
  const input = await screen.findByLabelText("Motivo obligatorio (8 a 500 caracteres)");
  fireEvent.change(input, { target: { value: "  " + reason + "  " } });
  return screen.getByRole("button", { name: "Confirmar" });
}
async function openReminder() {
  fireEvent.click(await screen.findByRole("button", { name: "Consultar orden" }));
  return screen.findByRole("dialog", { name: "Cancelación por revisar" });
}
beforeEach(() => {
  jest.resetAllMocks(); sessionStorage.clear(); clearFeedback(); clearStoredTokens();
  storeTokens({ access_token: "test317", refresh_token: "refresh317" });
  onRefresh.mockResolvedValue(null);
  jest.mocked(api.get).mockResolvedValue({ ...order, status: "CANCELADO", cancellation_reason: reason });
  jest.mocked(api.patch).mockResolvedValue({ ...order, status: "CANCELADO", cancellation_reason: reason });
});
afterEach(() => { jest.restoreAllMocks(); clearFeedback(); clearStoredTokens(); });

it("saves a minimal reminder before one PATCH, rejects double submission and removes it only after the validated receipt", async () => {
  const response = deferred<any>(); jest.mocked(api.patch).mockImplementation(() => {
    expect(readCancellationReminder(owner, order.id)?.valid).toBe(true);
    return response.promise;
  });
  render(<Harness/>); const button = await fill(); fireEvent.click(button); fireEvent.click(button);
  expect(api.patch).toHaveBeenCalledTimes(1);
  expect(api.patch).toHaveBeenCalledWith("/orders/order-317/cancel", { reason });
  const raw = readCancellationReminder(owner, order.id)!.raw;
  expect(raw).not.toMatch(/Cliente|Private|reason|address/);
  expect(onRefresh).not.toHaveBeenCalled();
  await act(async () => response.resolve({ ...order, status: "CANCELADO", cancellation_reason: reason }));
  await waitFor(() => expect(onRefresh).toHaveBeenCalledTimes(1));
  expect(readCancellationReminder(owner, order.id)).toBeNull();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});
it.each([new Error("private SQL detail"), { ...order, id: "other", status: "CANCELADO", cancellation_reason: reason }, { ...order, status: "PENDIENTE", cancellation_reason: reason }, { ...order, status: "CANCELADO", cancellation_reason: "otro motivo" }])("retains uncertainty after lost or contradictory receipts and never repeats or reads automatically", async outcome => {
  if (outcome instanceof Error) jest.mocked(api.patch).mockRejectedValue(outcome);
  else jest.mocked(api.patch).mockResolvedValue(outcome);
  const view = render(<Harness/>); fireEvent.click(await fill());
  const modal = await screen.findByRole("dialog", { name: "Cancelación por revisar" });
  await within(modal).findByText(/No se pudo confirmar el resultado/);
  expect(modal).toHaveTextContent(reason); expect(modal).not.toHaveTextContent("private SQL");
  expect(api.patch).toHaveBeenCalledTimes(1); expect(api.get).not.toHaveBeenCalled(); expect(onRefresh).not.toHaveBeenCalled();
  const raw = readCancellationReminder(owner, order.id)!.raw;
  view.unmount(); render(<Harness initiallyOpen={false}/>);
  expect(await screen.findByRole("region", { name: "Cancelaciones por revisar" })).toBeInTheDocument();
  await openReminder();
  expect(screen.queryByText(reason)).not.toBeInTheDocument();
  expect(api.patch).toHaveBeenCalledTimes(1); expect(api.get).not.toHaveBeenCalled();
  expect(readCancellationReminder(owner, order.id)?.raw).toBe(raw);
});
it("requires an explicit current GET and separate central confirmation to retire the same reminder, without another cancellation", async () => {
  const raw = beginCancellationReminder(owner, order.id); render(<Harness initiallyOpen={false}/>);
  const modal = await openReminder();
  const retireButton = within(modal).getByRole("button", { name: "Retirar recordatorio tras revisar" });
  expect(retireButton).toBeDisabled(); expect(api.get).not.toHaveBeenCalled();
  fireEvent.click(within(modal).getByRole("button", { name: "Consultar estado actual" }));
  const review = await screen.findByRole("region", { name: "Versión de cancelación consultada" });
  expect(review).toHaveTextContent("Estado consultado: CANCELADO"); expect(review).toHaveTextContent(reason);
  expect(readCancellationReminder(owner, order.id)?.raw).toBe(raw); expect(api.patch).not.toHaveBeenCalled();
  fireEvent.click(retireButton);
  const confirmation = screen.getByRole("dialog", { name: "Retirar recordatorio de cancelación" });
  expect(confirmation).toHaveTextContent("no prueba que fallara");
  expect(screen.getAllByRole("dialog")).toHaveLength(1);
  fireEvent.click(within(confirmation).getByRole("button", { name: "Ya revisé; retirar recordatorio" }));
  await waitFor(() => expect(onRefresh).toHaveBeenCalledTimes(1));
  expect(readCancellationReminder(owner, order.id)).toBeNull(); expect(api.patch).not.toHaveBeenCalled();
});
it("invalidates the retirement basis before a failed re-read and preserves the reminder", async () => {
  const raw = beginCancellationReminder(owner, order.id); render(<Harness initiallyOpen={false}/>);
  const modal = await openReminder(), read = within(modal).getByRole("button", { name: "Consultar estado actual" });
  fireEvent.click(read); await screen.findByRole("region", { name: "Versión de cancelación consultada" });
  jest.mocked(api.get).mockRejectedValue({ response: { status: 503, data: { detail: "secret" } } });
  fireEvent.click(read); await screen.findByText(/No se pudo verificar la consulta/);
  expect(screen.queryByRole("region", { name: "Versión de cancelación consultada" })).not.toBeInTheDocument();
  expect(within(modal).getByRole("button", { name: "Retirar recordatorio tras revisar" })).toBeDisabled();
  expect(readCancellationReminder(owner, order.id)?.raw).toBe(raw); expect(modal).not.toHaveTextContent("secret");
});
it.each(["during-read", "after-read"])("cannot retire a different nonce %s", async when => {
  beginCancellationReminder(owner, order.id); const response = deferred<any>();
  jest.mocked(api.get).mockReturnValue(response.promise); render(<Harness initiallyOpen={false}/>);
  const modal = await openReminder();
  fireEvent.click(within(modal).getByRole("button", { name: "Consultar estado actual" }));
  const replace = () => { sessionStorage.clear(); return beginCancellationReminder(owner, order.id); };
  let next = ""; if (when === "during-read") next = replace();
  await act(async () => response.resolve({ ...order, status: "CANCELADO", cancellation_reason: reason }));
  if (when === "during-read") {
    await screen.findByText(/El recordatorio cambió/);
    expect(within(modal).getByRole("button", { name: "Retirar recordatorio tras revisar" })).toBeDisabled();
  } else {
    await screen.findByRole("region", { name: "Versión de cancelación consultada" }); next = replace();
    fireEvent.click(within(modal).getByRole("button", { name: "Retirar recordatorio tras revisar" }));
    fireEvent.click(screen.getByRole("button", { name: "Ya revisé; retirar recordatorio" }));
    await screen.findByText(/No se pudo retirar el recordatorio/);
  }
  expect(readCancellationReminder(owner, order.id)?.raw).toBe(next); expect(api.patch).not.toHaveBeenCalled();
});
it("does not PATCH if the reminder cannot be written", async () => {
  render(<Harness/>); const button = await fill();
  jest.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw Error("quota"); });
  fireEvent.click(button); await screen.findByText(/No se inició una nueva cancelación/);
  expect(api.patch).not.toHaveBeenCalled();
});
it.each([401, 403])("delegates a current denied cancellation %s to private data retirement, preserving evidence", async status => {
  jest.mocked(api.patch).mockRejectedValue({ response: { status, data: { detail: "credential" } } });
  render(<Harness/>); fireEvent.click(await fill());
  await waitFor(() => expect(onDenied).toHaveBeenCalledTimes(1));
  expect(readCancellationReminder(owner, order.id)).not.toBeNull(); expect(screen.queryByText(/credential/)).not.toBeInTheDocument();
});
it.each(["unmount", "new-session"])("ignores a late cancellation result after %s and preserves its reminder", async change => {
  const response = deferred<any>(); jest.mocked(api.patch).mockReturnValue(response.promise);
  const view = render(<Harness/>); fireEvent.click(await fill());
  if (change === "unmount") view.unmount();
  else act(() => storeTokens({ access_token: "new317", refresh_token: "newrefresh317" }));
  await act(async () => response.resolve({ ...order, status: "CANCELADO", cancellation_reason: reason }));
  expect(onRefresh).not.toHaveBeenCalled(); expect(readCancellationReminder(owner, order.id)).not.toBeNull();
});
it("observes raw credential replacement before dispatch and refuses the PATCH", async () => {
  render(<Harness/>); const button = await fill();
  localStorage.setItem("access_token", "rawreplacement317");
  fireEvent.click(button); expect(api.patch).not.toHaveBeenCalled(); expect(readCancellationReminder(owner, order.id)).toBeNull();
});
it("hides proposals and private reminder references from an operator without cancellation authority", async () => {
  beginCancellationReminder(owner, order.id); render(<Harness allowed={false}/>);
  await screen.findByText(/requieren revisión de Gerencia/);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument(); expect(screen.queryByText(order.id)).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Consultar orden" })).not.toBeInTheDocument(); expect(api.patch).not.toHaveBeenCalled();
});

it("does not restore a private recovery read after unmount", async () => {
  beginCancellationReminder(owner, order.id);
  const response = deferred<any>(); jest.mocked(api.get).mockReturnValue(response.promise);
  const view = render(<Harness initiallyOpen={false}/>); const modal = await openReminder();
  fireEvent.click(within(modal).getByRole("button", { name: "Consultar estado actual" }));
  view.unmount();
  await act(async () => response.resolve({ ...order, status: "CANCELADO", cancellation_reason: reason }));
  expect(screen.queryByText(reason)).not.toBeInTheDocument(); expect(onRefresh).not.toHaveBeenCalled();
  expect(readCancellationReminder(owner, order.id)).not.toBeNull();
});

it("rejects a recovery GET for another order without enabling local retirement", async () => {
  const raw = beginCancellationReminder(owner, order.id);
  jest.mocked(api.get).mockResolvedValue({ ...order, id: "other-order", status: "CANCELADO", cancellation_reason: reason });
  render(<Harness initiallyOpen={false}/>); const modal = await openReminder();
  fireEvent.click(within(modal).getByRole("button", { name: "Consultar estado actual" }));
  await within(modal).findByText(/No se pudo verificar la consulta/);
  expect(within(modal).getByRole("button", { name: "Retirar recordatorio tras revisar" })).toBeDisabled();
  expect(readCancellationReminder(owner, order.id)?.raw).toBe(raw); expect(api.patch).not.toHaveBeenCalled();
});

it("refuses cancellation when a detail assignment marker appeared after the proposal opened", async () => {
  render(<Harness/>); const button = await fill();
  const raw = saveAssignmentIntent({ version: 1, owner, order: order.id, key: "pending-assignment", mode: "auto", rider: null });
  fireEvent.click(button);
  await screen.findByText(/No se inició una nueva cancelación/);
  expect(api.patch).not.toHaveBeenCalled();
  expect(assignmentRaw(owner, order.id)).toBe(raw);
  expect(readCancellationReminder(owner, order.id)).toBeNull();
});
