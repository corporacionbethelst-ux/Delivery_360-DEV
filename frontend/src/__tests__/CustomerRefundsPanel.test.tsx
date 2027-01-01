import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { CustomerRefundsPanel } from "@/components/orders/CustomerRefundsPanel";
import { financialReminderKey, reserveFinancialReminder } from "@/lib/financial-request-reminder";
import { recoverFinancialRequest } from "@/services/financial-request-recovery.service";
jest.mock("@/services/financial-request-recovery.service", () => ({ recoverFinancialRequest: jest.fn() }));
jest.mock("@/lib/feedback", () => ({ toast: { info: jest.fn() } }));
import { toast } from "@/lib/feedback";
import { customerRefundsService as service } from "@/services/customer-refunds.service";
import {
  refund,
  refundContext,
  refundRequest,
  withRefund,
  approved,
  declared,
  returned,
  approval,
  execution,
  verification,
} from "../../test-utils/customer-refund-fixtures";
import { orderId } from "../../test-utils/order-currency-fixtures";
import { actorId, nextId } from "../../test-utils/currency-fixtures";
import { reviewerId } from "../../test-utils/customer-collection-fixtures";
let mockState: any = {
  isAuthenticated: true, user: { is_active: true, id: actorId, role: "SUPERADMIN" },
  sessionRevision: 1,
};
jest.mock("@/stores/authStore", () => ({
  useAuthStore: Object.assign((select: any) => select(mockState), { getState: () => mockState }),
}));
jest.mock("@/services/customer-refunds.service", () => ({
  customerRefundsService: {
    context: jest.fn(),
    receipt: jest.fn(),
    request: jest.fn(),
    event: jest.fn(),
    events: jest.fn(),
  },
}));
const descriptor = Object.getOwnPropertyDescriptor(window.crypto, "randomUUID");
beforeEach(() => {
  jest.restoreAllMocks();
  jest.resetAllMocks();
  sessionStorage.clear();
  localStorage.setItem("access_token", "phase2-unit-access");
  localStorage.setItem("refresh_token", "phase2-unit-refresh");
  mockState = { isAuthenticated: true, user: { is_active: true, id: actorId, role: "SUPERADMIN" }, sessionRevision: 1 };
  window.history.replaceState(
    null,
    "",
    "/manager/operations/orders/" + orderId,
  );
  Object.defineProperty(window.crypto, "randomUUID", {
    configurable: true,
    value: () => nextId,
  });
  jest.mocked(service.context).mockResolvedValue(refundContext);
  jest.mocked(service.request).mockResolvedValue(refund);
});
afterEach(() => {
  if (descriptor)
    Object.defineProperty(window.crypto, "randomUUID", descriptor);
  else delete (window.crypto as any).randomUUID;
});
const panel = () =>
  render(<CustomerRefundsPanel orderId={orderId} orderStatus="CANCELADO" />);
const open = async () => {
  await screen.findByText("Solicitar devolución parcial o total");
  fireEvent.change(screen.getByLabelText("Importe a devolver en USD"), {
    target: { value: "0.10" },
  });
  fireEvent.change(screen.getByLabelText("Motivo de devolución"), {
    target: { value: refundRequest.reason },
  });
  fireEvent.click(screen.getByLabelText(/Confirmo que solicito este importe/));
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar solicitud de devolución" }),
  );
  return screen.findByRole("dialog");
};
it("does not add requests on active orders or for client/rider roles", () => {
  const view = render(
    <CustomerRefundsPanel orderId={orderId} orderStatus="PENDIENTE" />,
  );
  expect(service.context).not.toHaveBeenCalled();
  mockState.user.role = "CLIENTE";
  view.rerender(
    <CustomerRefundsPanel orderId={orderId} orderStatus="CANCELADO" />,
  );
  expect(service.context).not.toHaveBeenCalled();
});
it("requires prior review and allows cancel without writes", async () => {
  panel();
  const modal = await open();
  expect(service.request).not.toHaveBeenCalled();
  fireEvent.click(within(modal).getByRole("button", { name: "Cancelar" }));
  expect(service.request).not.toHaveBeenCalled();
});
it("saves the reviewed request and preserves a recoverable link", async () => {
  panel();
  const modal = await open();
  fireEvent.click(
    within(modal).getByRole("button", {
      name: "Confirmar y guardar devolución",
    }),
  );
  await screen.findByRole("generic", { name: "Devolución conservada" });
  expect(service.request).toHaveBeenCalledWith(orderId, refundRequest);
  expect(window.location.search).toContain("refund=" + refund.id);
});
it("retries exactly the same request after a lost response and closing review", async () => {
  jest
    .mocked(service.request)
    .mockRejectedValueOnce(new Error("Connection lost"))
    .mockResolvedValueOnce(refund);
  panel();
  const modal = await open();
  fireEvent.click(
    within(modal).getByRole("button", {
      name: "Confirmar y guardar devolución",
    }),
  );
  await within(modal).findByRole("button", {
    name: "Reintentar misma devolución",
  });
  fireEvent.click(within(modal).getByRole("button", { name: "Cerrar" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Reintentar devolución pendiente" }),
  );
  await screen.findByRole("generic", { name: "Devolución conservada" });
  expect(jest.mocked(service.request).mock.calls[1]).toEqual(
    jest.mocked(service.request).mock.calls[0],
  );
});
it("refreshes after a definitive conflict and requires review again", async () => {
  jest.mocked(service.request).mockRejectedValue({
    response: { status: 412, data: { detail: "Las devoluciones cambiaron" } },
  });
  panel();
  const modal = await open();
  fireEvent.click(
    within(modal).getByRole("button", {
      name: "Confirmar y guardar devolución",
    }),
  );
  await waitFor(() => expect(service.context).toHaveBeenCalledTimes(2));
  const notice = await screen.findByRole("dialog", { name: "Revisa la devolución" });
  expect(within(notice).getByRole("alert")).toHaveTextContent("Las devoluciones cambiaron");
  fireEvent.click(within(notice).getByRole("button", { name: "Cerrar aviso de devoluciones" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Reintentar devolución pendiente" }),
  ).not.toBeInTheDocument();
});
it("lets another supervisor authorize without pretending that money was returned", async () => {
  mockState.user = { is_active: true, id: reviewerId, role: "GERENTE" };
  const row = { ...refund, allowed_actions: ["APROBAR", "RECHAZAR"] as const };
  jest
    .mocked(service.context)
    .mockResolvedValue(
      withRefund({ ...row, allowed_actions: [...row.allowed_actions] }),
    );
  jest
    .mocked(service.event)
    .mockResolvedValue({ refund: approved, applied_event: approval });
  panel();
  fireEvent.click(
    await screen.findByRole("button", {
      name: "Aprobar solicitud",
    }),
  );
  fireEvent.change(
    screen.getByLabelText("Motivo o comprobación de devolución"),
    { target: { value: approval.note } },
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar acción de devolución" }),
  );
  const modal = await screen.findByRole("dialog");
  expect(service.event).not.toHaveBeenCalled();
  fireEvent.click(
    within(modal).getByRole("button", {
      name: "Confirmar y guardar devolución",
    }),
  );
  await screen.findByRole("generic", { name: "Devolución conservada" });
  expect(service.event).toHaveBeenCalledWith(
    orderId,
    refund.id,
    expect.objectContaining({
      kind: "APROBAR",
      verified_evidence: false,
      confirmed_execution: false,
    }),
  );
});
it("requires an actual matching execution and explicit confirmation", async () => {
  jest.mocked(service.context).mockResolvedValue(withRefund(approved));
  jest
    .mocked(service.event)
    .mockResolvedValue({ refund: declared, applied_event: execution });
  panel();
  fireEvent.click(
    await screen.findByRole("button", {
      name: "Registrar devolución realizada",
    }),
  );
  fireEvent.change(
    screen.getByLabelText("Motivo o comprobación de devolución"),
    { target: { value: execution.note } },
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar acción de devolución" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Confirma la comprobación",
  );
  expect(service.event).not.toHaveBeenCalled();
  fireEvent.click(within(screen.getByRole("dialog", { name: "Revisa la devolución" })).getByRole("button", { name: "Cerrar aviso de devoluciones" }));
  fireEvent.change(screen.getByLabelText("Motivo o comprobación de devolución"), { target: { value: "Ejecución corregida después de revisar la validación" } });
  fireEvent.click(screen.getByLabelText(/Confirmo que ya realicé/));
  for (const [label, value] of [
    ["Importe realmente devuelto", "0.10"],
    ["Alias de caja o cuenta de salida", "CAJA"],
    ["Referencia única de devolución", "SALIDA-95"],
  ])
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar acción de devolución" }),
  );
  const modal = await screen.findByRole("dialog");
  fireEvent.click(
    within(modal).getByRole("button", {
      name: "Confirmar y guardar devolución",
    }),
  );
  await screen.findByRole("generic", { name: "Devolución conservada" });
  expect(service.event).toHaveBeenCalledWith(
    orderId,
    refund.id,
    expect.objectContaining({
      kind: "DECLARAR_EJECUCION",
      note: "Ejecución corregida después de revisar la validación",
      paid_amount: "0.10",
      paid_currency: "USD",
      confirmed_execution: true,
      source_key: "CAJA",
      reference_key: "SALIDA-95",
    }),
  );
});
it("requires independent evidence before confirming the refund", async () => {
  mockState.user = { is_active: true, id: reviewerId, role: "GERENTE" };
  jest.mocked(service.context).mockResolvedValue(withRefund(declared));
  jest
    .mocked(service.event)
    .mockResolvedValue({ refund: returned, applied_event: verification });
  panel();
  fireEvent.click(
    await screen.findByRole("button", {
      name: "Verificar devolución",
    }),
  );
  expect(screen.getByLabelText("Ejecución a conciliar")).toHaveTextContent(
    "CAJA / SALIDA-95",
  );
  fireEvent.change(
    screen.getByLabelText("Motivo o comprobación de devolución"),
    { target: { value: verification.note } },
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar acción de devolución" }),
  );
  expect(service.event).not.toHaveBeenCalled();
  fireEvent.click(within(screen.getByRole("dialog", { name: "Revisa la devolución" })).getByRole("button", { name: "Cerrar aviso de devoluciones" }));
  fireEvent.click(screen.getByLabelText(/He comprobado el efectivo/));
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar acción de devolución" }),
  );
  const modal = await screen.findByRole("dialog");
  fireEvent.click(
    within(modal).getByRole("button", {
      name: "Confirmar y guardar devolución",
    }),
  );
  await screen.findByRole("generic", { name: "Devolución conservada" });
  expect(service.event).toHaveBeenCalledWith(
    orderId,
    refund.id,
    expect.objectContaining({
      kind: "VERIFICAR_DEVOLUCION",
      verified_evidence: true,
      confirmed_execution: false,
    }),
  );
});
it("keeps auditors read-only even if a stale response contains actions", async () => {
  mockState.user.role = "AUDITOR";
  jest.mocked(service.context).mockResolvedValue(withRefund(declared));
  panel();
  await screen.findByText("Solicitudes conservadas · últimas 1");
  expect(
    screen.queryByRole("button", { name: "Verificar devolución" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Revisar solicitud de devolución" }),
  ).not.toBeInTheDocument();
});
it("recovers an old request by retained link outside the recent list", async () => {
  window.history.replaceState(
    null,
    "",
    "/manager/operations/orders/" + orderId + "?refund=" + refund.id,
  );
  jest.mocked(service.receipt).mockResolvedValue(returned);
  panel();
  await screen.findByRole("generic", { name: "Devolución conservada" });
  expect(service.receipt).toHaveBeenCalledWith(orderId, refund.id);
});
it("retires late private context when identity changes", async () => {
  let resolve!: (value: any) => void;
  jest
    .mocked(service.context)
    .mockReturnValueOnce(new Promise((yes) => (resolve = yes)))
    .mockResolvedValueOnce(refundContext);
  const view = panel();
  mockState = { isAuthenticated: true, user: { is_active: true, id: reviewerId, role: "GERENTE" }, sessionRevision: 2 };
  view.rerender(
    <CustomerRefundsPanel orderId={orderId} orderStatus="CANCELADO" />,
  );
  await screen.findByText("Solicitar devolución parcial o total");
  await act(async () => resolve(withRefund(refund)));
  expect(screen.queryByText(refund.reason)).not.toBeInTheDocument();
});

const retainedRefund = () => {
  const marker = { version:1 as const,owner:actorId,order:orderId,domain:"refunds" as const,kind:"refund_request" as const,key:nextId,target:refund.collection_id,action:null,revision:null };
  const raw = reserveFinancialReminder(marker);
  return {marker,raw,key:financialReminderKey(actorId,orderId,"refunds")};
};
it("recovers a request across reload without repeating a monetary POST", async () => {
  jest.mocked(service.request).mockRejectedValueOnce(new Error("lost"));
  const view = panel(), modal = await open();
  fireEvent.click(within(modal).getByRole("button",{name:"Confirmar y guardar devolución"}));
  await within(modal).findByRole("button",{name:"Reintentar misma devolución"});
  const key = financialReminderKey(actorId,orderId,"refunds"),raw = sessionStorage.getItem(key)!;
  expect(JSON.parse(raw)).toMatchObject({kind:"refund_request",key:nextId,target:refund.collection_id});
  expect(raw).not.toMatch(/0.10|reason|paid_amount|source_key/);
  view.unmount(); panel();
  const notice = await screen.findByRole("region",{name:"Recuperación de devolución"});
  expect(service.request).toHaveBeenCalledTimes(1);
  jest.mocked(recoverFinancialRequest).mockResolvedValue({
    domain:"refunds",receipt:refund,
    reference:{version:1,scope:"manual_financial_request",bank_verified:false,kind:"refund_request",request_key:nextId,actor_id:actorId,order_id:orderId,record_id:refund.id,collection_id:refund.collection_id,refund_id:refund.id,action:null,revision:null},
  });
  fireEvent.click(within(notice).getByRole("button",{name:"Consultar solicitud original de devolución"}));
  await screen.findByText(/Referencia original localizada/);
  expect(sessionStorage.getItem(key)).toBe(raw);
  fireEvent.click(within(notice).getByRole("button",{name:"Revisar retiro del aviso de devolución"}));
  const dialog = await screen.findByRole("dialog",{name:"Retirar aviso de devolución"});
  expect(dialog).toHaveTextContent("No cancela");
  fireEvent.click(within(dialog).getByRole("button",{name:"He revisado; retirar aviso local"}));
  await waitFor(() => expect(sessionStorage.getItem(key)).toBeNull());
  expect(service.request).toHaveBeenCalledTimes(1); expect(service.event).not.toHaveBeenCalled();
});
it("keeps recovery visible on a nonterminal prop when the original scoped marker exists", async () => {
  retainedRefund();
  render(<CustomerRefundsPanel orderId={orderId} orderStatus="PENDIENTE"/>);
  await screen.findByRole("region",{name:"Recuperación de devolución"});
  expect(service.request).not.toHaveBeenCalled();
});
it("blocks old confirmation callbacks after credentials are withdrawn before rerender", async () => {
  panel(); const modal = await open();
  localStorage.removeItem("access_token");
  fireEvent.click(within(modal).getByRole("button",{name:"Confirmar y guardar devolución"}));
  expect(service.request).not.toHaveBeenCalled();
});
it("does not infer that a 404 released the reservation or enables a new request", async () => {
  const {key,raw}=retainedRefund();
  jest.mocked(recoverFinancialRequest).mockRejectedValue({response:{status:404}});
  panel();
  const notice=await screen.findByRole("region",{name:"Recuperación de devolución"});
  fireEvent.click(within(notice).getByRole("button",{name:"Consultar solicitud original de devolución"}));
  const error=await screen.findByRole("dialog",{name:"Revisa la recuperación de devolución"});
  expect(error).toHaveTextContent("no demuestra");
  expect(sessionStorage.getItem(key)).toBe(raw);
  expect(service.request).not.toHaveBeenCalled();
});
it("cannot retire a replaced marker from an earlier successful read", async () => {
  const {marker,key}=retainedRefund(); panel();
  const notice=await screen.findByRole("region",{name:"Recuperación de devolución"});
  fireEvent.click(within(notice).getByRole("button",{name:"Consultar estado actual de devolución"}));
  await screen.findByText(/Estado actual consultado/);
  fireEvent.click(within(notice).getByRole("button",{name:"Revisar retiro del aviso de devolución"}));
  const dialog=await screen.findByRole("dialog",{name:"Retirar aviso de devolución"});
  const changed=JSON.stringify({...marker,key:reviewerId});
  sessionStorage.setItem(key,changed);
  fireEvent.click(within(dialog).getByRole("button",{name:"He revisado; retirar aviso local"}));
  expect(sessionStorage.getItem(key)).toBe(changed);
  expect(service.request).not.toHaveBeenCalled(); expect(service.event).not.toHaveBeenCalled();
});
it("keeps corrupt warning content opaque to the financial UI", async () => {
  const key=financialReminderKey(actorId,orderId,"refunds");
  sessionStorage.setItem(key,"PRIVATE_TRANSFER_BODY");
  panel();
  const notice=await screen.findByRole("region",{name:"Recuperación de devolución"});
  expect(notice).not.toHaveTextContent("PRIVATE_TRANSFER_BODY");
  expect(within(notice).getByRole("button",{name:"Consultar solicitud original de devolución"})).toBeDisabled();
  expect(sessionStorage.getItem(key)).toBe("PRIVATE_TRANSFER_BODY");
});

it("acknowledges a failed refund read without requesting or repeating a payout", async () => {
  jest.mocked(service.context).mockRejectedValueOnce(new Error("Devolución temporalmente no disponible"));
  panel();
  const dialog = await screen.findByRole("dialog", { name: "Revisa la devolución" });
  expect(within(dialog).getByRole("alert")).toHaveTextContent("Devolución temporalmente no disponible");
  fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar aviso de devoluciones" }));
  expect(service.context).toHaveBeenCalledTimes(1);
  expect(service.request).not.toHaveBeenCalled();
  expect(service.event).not.toHaveBeenCalled();
});

it("keeps the reason editable by its accessible name after dismissing an invalid amount", async () => {
  panel();
  const amount = await screen.findByLabelText("Importe a devolver en USD");
  const reason = screen.getByRole("textbox", { name: "Motivo de devolución" });
  fireEvent.change(amount, { target: { value: "999.00" } });
  fireEvent.change(reason, { target: { value: "Solicitud inicial para revisión responsable" } });
  fireEvent.click(screen.getByLabelText(/Confirmo que solicito este importe/));
  fireEvent.click(screen.getByRole("button", { name: "Revisar solicitud de devolución" }));
  const error = await screen.findByRole("dialog", { name: "Revisa la devolución" });
  expect(service.request).not.toHaveBeenCalled();
  fireEvent.click(within(error).getByRole("button", { name: "Cerrar aviso de devoluciones" }));
  expect(screen.getByRole("textbox", { name: "Motivo de devolución" })).toHaveValue("Solicitud inicial para revisión responsable");
  fireEvent.change(amount, { target: { value: "0.10" } });
  fireEvent.change(reason, { target: { value: "Motivo corregido conservado después del aviso" } });
  fireEvent.click(screen.getByRole("button", { name: "Revisar solicitud de devolución" }));
  const review = await screen.findByRole("dialog", { name: "Confirmar solicitud de devolución" });
  expect(review).toHaveTextContent("Motivo corregido conservado después del aviso");
  expect(service.request).not.toHaveBeenCalled();
});

const receiptClipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, "clipboard");
afterEach(() => {
  if (receiptClipboardDescriptor) Object.defineProperty(navigator, "clipboard", receiptClipboardDescriptor);
  else delete (navigator as { clipboard?: Clipboard }).clipboard;
});
it.each(["missing", "rejected", "success"])("copies a retained refund safely without financial writes: %s", async mode => {
  window.history.replaceState(null, "", "/manager/operations/orders/" + orderId + "?refund=" + returned.id + "&token=PRIVATE#PRIVATE");
  jest.mocked(service.receipt).mockResolvedValue(returned);
  const writeText = jest.fn();
  if (mode === "rejected") writeText.mockRejectedValue(Error("PRIVATE BROWSER ERROR"));
  else writeText.mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: mode === "missing" ? undefined : { writeText } });
  panel();
  const button = await screen.findByRole("button", { name: "Copiar enlace de devolución", exact: true });
  const reads = jest.mocked(service.context).mock.calls.length, receipts = jest.mocked(service.receipt).mock.calls.length;
  fireEvent.click(button);
  if (mode === "success") await waitFor(() => expect(toast.info).toHaveBeenCalledWith(expect.stringContaining("copiado")));
  else {
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("textbox", { name: "Enlace del registro conservado" })).toHaveValue(window.location.origin + "/manager/operations/orders/" + orderId + "?refund=" + returned.id);
    expect(dialog).not.toHaveTextContent("PRIVATE");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar enlace manual" }));
  }
  expect(service.context).toHaveBeenCalledTimes(reads); expect(service.receipt).toHaveBeenCalledTimes(receipts);
  expect(service.request).not.toHaveBeenCalled(); expect(service.event).not.toHaveBeenCalled();
});
