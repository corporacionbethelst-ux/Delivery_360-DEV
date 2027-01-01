import {
  render,
  screen,
  fireEvent,
  within,
  waitFor,
  act,
} from "@testing-library/react";
import { CustomerCollectionsPanel } from "@/components/orders/CustomerCollectionsPanel";
import { financialReminderKey, reserveFinancialReminder } from "@/lib/financial-request-reminder";
import { recoverFinancialRequest } from "@/services/financial-request-recovery.service";
jest.mock("@/services/financial-request-recovery.service", () => ({ recoverFinancialRequest: jest.fn() }));
jest.mock("@/lib/feedback", () => ({ toast: { info: jest.fn() } }));
import { toast } from "@/lib/feedback";
import { customerCollectionsService as service } from "@/services/customer-collections.service";
import {
  collection,
  collectionContext,
  pendingContext,
  reviewerId,
  reviewed,
} from "../../test-utils/customer-collection-fixtures";
import { orderId } from "../../test-utils/order-currency-fixtures";
import { actorId, nextId } from "../../test-utils/currency-fixtures";
let mockState: any = {
  isAuthenticated: true, user: { is_active: true, id: actorId, role: "OPERADOR" },
  sessionRevision: 1,
};
jest.mock("@/stores/authStore", () => ({
  useAuthStore: Object.assign((select: any) => select(mockState), { getState: () => mockState }),
}));
jest.mock("@/services/customer-collections.service", () => ({
  customerCollectionsService: {
    context: jest.fn(),
    declare: jest.fn(),
    review: jest.fn(),
    receipt: jest.fn(),
  },
}));
const descriptor = Object.getOwnPropertyDescriptor(window.crypto, "randomUUID");
beforeEach(() => {
  jest.restoreAllMocks();
  jest.resetAllMocks();
  sessionStorage.clear();
  localStorage.setItem("access_token", "phase2-unit-access");
  localStorage.setItem("refresh_token", "phase2-unit-refresh");
  window.history.replaceState(
    null,
    "",
    "/manager/operations/orders/" + orderId,
  );
  mockState = { isAuthenticated: true, user: { is_active: true, id: actorId, role: "OPERADOR" }, sessionRevision: 1 };
  Object.defineProperty(window.crypto, "randomUUID", {
    configurable: true,
    value: () => nextId,
  });
  jest.mocked(service.context).mockResolvedValue(collectionContext);
  jest.mocked(service.declare).mockResolvedValue(collection);
  jest.mocked(service.review).mockResolvedValue(reviewed);
});
afterEach(() => {
  if (descriptor)
    Object.defineProperty(window.crypto, "randomUUID", descriptor);
  else delete (window.crypto as any).randomUUID;
});
const openDeclaration = async () => {
  await screen.findByText("Declarar un abono recibido");
  for (const [label, value] of [
    ["Abono a la orden en USD", "0.20"],
    ["Importe realmente recibido", "0.20"],
    ["Alias interno de caja o cuenta", "CAJA"],
    ["Referencia completa o recibo único", "RECIBO-94"],
  ])
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.click(screen.getByLabelText(/Confirmo que el importe/));
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar declaración de cobro" }),
  );
  return screen.findByRole("dialog");
};
it("requires explicit review and supports cancel without writing", async () => {
  render(<CustomerCollectionsPanel orderId={orderId} />);
  const modal = await openDeclaration();
  expect(service.declare).not.toHaveBeenCalled();
  fireEvent.click(within(modal).getByRole("button", { name: "Cancelar" }));
  expect(service.declare).not.toHaveBeenCalled();
});
it("saves a pending declaration with the reviewed amount and reference", async () => {
  render(<CustomerCollectionsPanel orderId={orderId} />);
  const modal = await openDeclaration();
  fireEvent.click(
    within(modal).getByRole("button", { name: "Confirmar y guardar" }),
  );
  await waitFor(() => expect(service.declare).toHaveBeenCalledTimes(1));
  expect(jest.mocked(service.declare).mock.calls[0][1]).toMatchObject({
    amount_usd: "0.20",
    paid_amount: "0.20",
    source_key: "CAJA",
    reference_key: "RECIBO-94",
    confirmed_received: true,
    request_key: nextId,
  });
  await screen.findByText(/Pendiente de revisión · USD/);
});
it("retains the same request after an ambiguous response and closing the dialog", async () => {
  jest
    .mocked(service.declare)
    .mockRejectedValueOnce(new Error("Connection lost"))
    .mockResolvedValueOnce(collection);
  render(<CustomerCollectionsPanel orderId={orderId} />);
  const modal = await openDeclaration();
  fireEvent.click(
    within(modal).getByRole("button", { name: "Confirmar y guardar" }),
  );
  await within(modal).findByRole("button", {
    name: "Reintentar misma solicitud",
  });
  fireEvent.click(within(modal).getByRole("button", { name: "Cerrar" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Reintentar solicitud de cobro" }),
  );
  await screen.findByText(/Pendiente de revisión · USD/);
  expect(jest.mocked(service.declare).mock.calls[1]).toEqual(
    jest.mocked(service.declare).mock.calls[0],
  );
});
it("refreshes and requires a new review after a definitive freshness conflict", async () => {
  jest.mocked(service.declare).mockRejectedValue({
    response: { status: 412, data: { detail: "Los cobros cambiaron" } },
  });
  render(<CustomerCollectionsPanel orderId={orderId} />);
  const modal = await openDeclaration();
  fireEvent.click(
    within(modal).getByRole("button", { name: "Confirmar y guardar" }),
  );
  await waitFor(() => expect(service.context).toHaveBeenCalledTimes(2));
  const notice = await screen.findByRole("dialog", { name: "Revisa el cobro" });
  expect(within(notice).getByRole("alert")).toHaveTextContent("Los cobros cambiaron");
  fireEvent.click(within(notice).getByRole("button", { name: "Cerrar aviso de cobros" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Reintentar solicitud de cobro" }),
  ).not.toBeInTheDocument();
});
it("prevents self review and allows another supervisor with evidence and note", async () => {
  mockState.user = { is_active: true, id: reviewerId, role: "GERENTE" };
  jest.mocked(service.context).mockResolvedValue(pendingContext);
  render(<CustomerCollectionsPanel orderId={orderId} />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Revisar este cobro" }),
  );
  fireEvent.change(screen.getByLabelText("Comprobación o motivo"), {
    target: { value: "Ingreso comprobado con el recibo" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Revisar decisión" }));
  expect(service.review).not.toHaveBeenCalled();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Confirma la evidencia",
  );
  fireEvent.click(within(screen.getByRole("dialog", { name: "Revisa el cobro" })).getByRole("button", { name: "Cerrar aviso de cobros" }));
  fireEvent.change(screen.getByLabelText("Comprobación o motivo"), { target: { value: "Ingreso comprobado y motivo corregido tras el aviso" } });
  fireEvent.click(screen.getByLabelText(/He comprobado el efectivo/));
  fireEvent.click(screen.getByRole("button", { name: "Revisar decisión" }));
  const modal = await screen.findByRole("dialog");
  fireEvent.click(
    within(modal).getByRole("button", { name: "Confirmar y guardar" }),
  );
  await screen.findByText(/Verificado manualmente · USD/);
  expect(service.review).toHaveBeenCalledWith(
    orderId,
    collection.id,
    expect.objectContaining({
      decision: "VERIFICADO",
      verified_evidence: true,
      note: "Ingreso comprobado y motivo corregido tras el aviso",
    }),
  );
});
it("hides review of own declarations and all write controls for auditors", async () => {
  mockState.user.role = "GERENTE";
  jest.mocked(service.context).mockResolvedValue(pendingContext);
  const view = render(<CustomerCollectionsPanel orderId={orderId} />);
  await screen.findByText("Pendiente de revisión");
  expect(
    screen.queryByRole("button", { name: "Revisar este cobro" }),
  ).not.toBeInTheDocument();
  mockState = { isAuthenticated: true, user: { is_active: true, id: reviewerId, role: "AUDITOR" }, sessionRevision: 2 };
  view.rerender(<CustomerCollectionsPanel orderId={orderId} />);
  await screen.findByText("Pendiente de revisión");
  expect(
    screen.queryByRole("button", { name: "Revisar declaración de cobro" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Revisar este cobro" }),
  ).not.toBeInTheDocument();
});
it("retires delayed private history when the account changes", async () => {
  let resolve!: (value: any) => void;
  jest
    .mocked(service.context)
    .mockReturnValueOnce(new Promise((yes) => (resolve = yes)))
    .mockResolvedValueOnce(collectionContext);
  const view = render(<CustomerCollectionsPanel orderId={orderId} />);
  mockState = { isAuthenticated: true, user: { is_active: true, id: reviewerId, role: "GERENTE" }, sessionRevision: 2 };
  view.rerender(<CustomerCollectionsPanel orderId={orderId} />);
  await screen.findByText("Declarar un abono recibido");
  await act(async () => resolve(pendingContext));
  expect(screen.queryByText("RECIBO-94")).not.toBeInTheDocument();
});
it("blocks declarations on terminal orders and indicates refund liability", async () => {
  jest.mocked(service.context).mockResolvedValue({
    ...pendingContext,
    order_status: "CANCELADO",
    summary: { ...pendingContext.summary, refund_due_usd: "0.20" },
  });
  render(<CustomerCollectionsPanel orderId={orderId} />);
  await screen.findByText(/saldo pendiente y los importes ya devueltos/);
  expect(
    screen.queryByRole("button", { name: "Revisar declaración de cobro" }),
  ).not.toBeInTheDocument();
});

it("recovers a retained declaration by link even outside the recent list", async () => {
  window.history.replaceState(
    null,
    "",
    "/manager/operations/orders/" +
      orderId +
      "?customer_collection=" +
      collection.id,
  );
  jest.mocked(service.receipt).mockResolvedValue(collection);
  render(<CustomerCollectionsPanel orderId={orderId} />);
  await screen.findByRole("generic", { name: "Registro de cobro conservado" });
  expect(service.receipt).toHaveBeenCalledWith(orderId, collection.id);
});

const retainedCollection = () => {
  const marker = { version:1 as const,owner:actorId,order:orderId,domain:"collections" as const,kind:"collection_declare" as const,key:nextId,target:null,action:null,revision:null };
  const raw = reserveFinancialReminder(marker);
  return { marker,raw,key:financialReminderKey(actorId,orderId,"collections") };
};
it("survives a lost acknowledgement and reload with identifiers only, then recovers without POST", async () => {
  jest.mocked(service.declare).mockRejectedValueOnce(new Error("lost"));
  const view = render(<CustomerCollectionsPanel orderId={orderId}/>);
  const modal = await openDeclaration();
  fireEvent.click(within(modal).getByRole("button",{name:"Confirmar y guardar"}));
  await within(modal).findByRole("button",{name:"Reintentar misma solicitud"});
  const key = financialReminderKey(actorId,orderId,"collections"), raw = sessionStorage.getItem(key)!;
  expect(JSON.parse(raw)).toMatchObject({ kind:"collection_declare",key:nextId });
  expect(raw).not.toMatch(/RECIBO-94|CAJA|0.20|confirmed_received/);
  view.unmount();
  render(<CustomerCollectionsPanel orderId={orderId}/>);
  const notice = await screen.findByRole("region",{name:"Recuperación de cobro"});
  expect(service.declare).toHaveBeenCalledTimes(1);
  expect(recoverFinancialRequest).not.toHaveBeenCalled();
  jest.mocked(recoverFinancialRequest).mockResolvedValue({
    domain:"collections",receipt:collection,
    reference:{version:1,scope:"manual_financial_request",bank_verified:false,kind:"collection_declare",request_key:nextId,actor_id:actorId,order_id:orderId,record_id:collection.id,collection_id:collection.id,refund_id:null,action:null,revision:null},
  });
  fireEvent.click(within(notice).getByRole("button",{name:"Consultar solicitud original de cobro"}));
  await screen.findByText(/Referencia original localizada/);
  expect(sessionStorage.getItem(key)).toBe(raw);
  fireEvent.click(within(notice).getByRole("button",{name:"Revisar retiro del aviso de cobro"}));
  const retirement = await screen.findByRole("dialog",{name:"Retirar aviso de cobro"});
  fireEvent.click(within(retirement).getByRole("button",{name:"Conservar aviso"}));
  expect(sessionStorage.getItem(key)).toBe(raw);
  fireEvent.click(within(notice).getByRole("button",{name:"Revisar retiro del aviso de cobro"}));
  fireEvent.click(within(await screen.findByRole("dialog",{name:"Retirar aviso de cobro"})).getByRole("button",{name:"He revisado; retirar aviso local"}));
  await waitFor(() => expect(sessionStorage.getItem(key)).toBeNull());
  expect(service.declare).toHaveBeenCalledTimes(1); expect(service.review).not.toHaveBeenCalled();
});
it("keeps a 404 warning until a separate current read and explicit local retirement", async () => {
  const {raw,key} = retainedCollection();
  jest.mocked(recoverFinancialRequest).mockRejectedValue({response:{status:404}});
  render(<CustomerCollectionsPanel orderId={orderId}/>);
  const notice = await screen.findByRole("region",{name:"Recuperación de cobro"});
  fireEvent.click(within(notice).getByRole("button",{name:"Consultar solicitud original de cobro"}));
  const dialog = await screen.findByRole("dialog",{name:"Revisa la recuperación de cobro"});
  expect(dialog).toHaveTextContent("no demuestra");
  fireEvent.click(within(dialog).getByRole("button",{name:"Cerrar"}));
  expect(within(notice).getByRole("button",{name:"Revisar retiro del aviso de cobro"})).toBeDisabled();
  expect(sessionStorage.getItem(key)).toBe(raw);
  fireEvent.click(within(notice).getByRole("button",{name:"Consultar estado actual de cobro"}));
  await screen.findByText(/Estado actual consultado/);
  expect(service.context).toHaveBeenCalledTimes(2);
  expect(service.declare).not.toHaveBeenCalled();
});
it("retires private recovery after 403 and a later 503 cannot restore it", async () => {
  const {raw,key} = retainedCollection();
  jest.mocked(recoverFinancialRequest).mockRejectedValue({response:{status:403}});
  render(<CustomerCollectionsPanel orderId={orderId}/>);
  const notice = await screen.findByRole("region",{name:"Recuperación de cobro"});
  fireEvent.click(within(notice).getByRole("button",{name:"Consultar solicitud original de cobro"}));
  await waitFor(() => expect(screen.queryByRole("region",{name:"Recuperación de cobro"})).not.toBeInTheDocument());
  fireEvent.click(within(await screen.findByRole("dialog",{name:"Revisa el cobro"})).getByRole("button",{name:"Cerrar aviso de cobros"}));
  jest.mocked(service.context).mockRejectedValueOnce({response:{status:503}});
  fireEvent.click(screen.getByRole("button",{name:"Actualizar cobros"}));
  await waitFor(() => expect(service.context).toHaveBeenCalledTimes(2));
  expect(screen.queryByRole("region",{name:"Recuperación de cobro"})).not.toBeInTheDocument();
  fireEvent.click(within(await screen.findByRole("dialog",{name:"Revisa el cobro"})).getByRole("button",{name:"Cerrar aviso de cobros"}));
  jest.mocked(service.context).mockResolvedValueOnce(collectionContext);
  await waitFor(() => expect(screen.getByRole("button",{name:"Actualizar cobros"})).toBeEnabled());
  fireEvent.click(screen.getByRole("button",{name:"Actualizar cobros"}));
  await screen.findByRole("region",{name:"Recuperación de cobro"});
  expect(sessionStorage.getItem(key)).toBe(raw);
});
it("blocks a retained confirmation when the live account changed before rerender", async () => {
  render(<CustomerCollectionsPanel orderId={orderId}/>);
  const modal = await openDeclaration();
  mockState.user = {is_active:true,id:reviewerId,role:"GERENTE"};
  fireEvent.click(within(modal).getByRole("button",{name:"Confirmar y guardar"}));
  expect(service.declare).not.toHaveBeenCalled();
});
it("blocks dispatch if the minimal reference cannot be written", async () => {
  render(<CustomerCollectionsPanel orderId={orderId}/>);
  const modal = await openDeclaration();
  const spy = jest.spyOn(Storage.prototype,"setItem").mockImplementation(() => { throw Error("Storage unavailable"); });
  fireEvent.click(within(modal).getByRole("button",{name:"Confirmar y guardar"}));
  await screen.findByRole("alert");
  expect(service.declare).not.toHaveBeenCalled();
  spy.mockRestore();
});
it("leaves corrupt stored bodies hidden and requires a current read before retirement", async () => {
  const key = financialReminderKey(actorId,orderId,"collections");
  sessionStorage.setItem(key,'{"secret":"PRIVATE_BANK_REFERENCE"}');
  render(<CustomerCollectionsPanel orderId={orderId}/>);
  const notice = await screen.findByRole("region",{name:"Recuperación de cobro"});
  expect(notice).not.toHaveTextContent("PRIVATE_BANK_REFERENCE");
  expect(within(notice).getByRole("button",{name:"Consultar solicitud original de cobro"})).toBeDisabled();
  expect(service.declare).not.toHaveBeenCalled();
  expect(sessionStorage.getItem(key)).toContain("PRIVATE_BANK_REFERENCE");
});

it("clears the receipt acknowledgement whenever an amount, source or reference changes", async () => {
  render(<CustomerCollectionsPanel orderId={orderId} />);
  const modal = await openDeclaration();
  fireEvent.click(within(modal).getByRole("button", { name: "Cancelar" }));
  const acknowledgement = screen.getByLabelText(/Confirmo que el importe/);
  for (const [label, value] of [
    ["Abono a la orden en USD", "0.10"], ["Importe realmente recibido", "0.10"],
    ["Alias interno de caja o cuenta", "OTRA-CAJA"], ["Referencia completa o recibo único", "OTRO-RECIBO"],
  ]) {
    expect(acknowledgement).toBeChecked();
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
    expect(acknowledgement).not.toBeChecked();
    expect(screen.getByRole("button", { name: "Revisar declaración de cobro" })).toBeDisabled();
    fireEvent.click(acknowledgement);
  }
  expect(service.declare).not.toHaveBeenCalled();
});
it("switching from USD to mobile payment clears the old received amount and requires a new acknowledgement", async () => {
  render(<CustomerCollectionsPanel orderId={orderId} />);
  const modal = await openDeclaration();
  fireEvent.click(within(modal).getByRole("button", { name: "Cancelar" }));
  fireEvent.change(screen.getByLabelText("Medio de cobro"), { target: { value: "PAGO_MOVIL" } });
  expect(screen.getByLabelText("Moneda recibida")).toHaveValue("VES");
  expect(screen.getByLabelText("Moneda recibida")).toBeDisabled();
  expect(screen.getByLabelText("Importe realmente recibido")).toHaveValue("");
  const acknowledgement = screen.getByLabelText(/Confirmo que el importe/);
  expect(acknowledgement).not.toBeChecked();
  fireEvent.click(acknowledgement);
  fireEvent.change(screen.getByLabelText("Cotización BCV conservada"), { target: { value: collectionContext.ves_quotes[0].id } });
  expect(acknowledgement).not.toBeChecked();
  expect(service.declare).not.toHaveBeenCalled();
});
it("acknowledges a failed context read in a centered dialog without triggering a retry", async () => {
  jest.mocked(service.context).mockRejectedValueOnce(new Error("Consulta temporalmente no disponible"));
  render(<CustomerCollectionsPanel orderId={orderId} />);
  const dialog = await screen.findByRole("dialog", { name: "Revisa el cobro" });
  expect(within(dialog).getByRole("alert")).toHaveTextContent("Consulta temporalmente no disponible");
  fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar aviso de cobros" }));
  expect(service.context).toHaveBeenCalledTimes(1);
  expect(service.declare).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Actualizar cobros" }));
  await screen.findByText("Declarar un abono recibido");
  expect(service.context).toHaveBeenCalledTimes(2);
});

const receiptClipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, "clipboard");
afterEach(() => {
  if (receiptClipboardDescriptor) Object.defineProperty(navigator, "clipboard", receiptClipboardDescriptor);
  else delete (navigator as { clipboard?: Clipboard }).clipboard;
});
it.each(["missing", "rejected", "success"])("copies a retained collection safely without financial writes: %s", async mode => {
  window.history.replaceState(null, "", "/manager/operations/orders/" + orderId + "?customer_collection=" + collection.id + "&token=PRIVATE#PRIVATE");
  jest.mocked(service.receipt).mockResolvedValue(collection);
  const writeText = jest.fn();
  if (mode === "rejected") writeText.mockRejectedValue(Error("PRIVATE BROWSER ERROR"));
  else writeText.mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: mode === "missing" ? undefined : { writeText } });
  render(<CustomerCollectionsPanel orderId={orderId} />);
  const button = await screen.findByRole("button", { name: "Copiar enlace del cobro", exact: true });
  const reads = jest.mocked(service.context).mock.calls.length, receipts = jest.mocked(service.receipt).mock.calls.length;
  fireEvent.click(button);
  if (mode === "success") await waitFor(() => expect(toast.info).toHaveBeenCalledWith(expect.stringContaining("copiado")));
  else {
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("textbox", { name: "Enlace del registro conservado" })).toHaveValue(window.location.origin + "/manager/operations/orders/" + orderId + "?customer_collection=" + collection.id);
    expect(dialog).not.toHaveTextContent("PRIVATE");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar enlace manual" }));
  }
  expect(service.context).toHaveBeenCalledTimes(reads); expect(service.receipt).toHaveBeenCalledTimes(receipts);
  expect(service.declare).not.toHaveBeenCalled(); expect(service.review).not.toHaveBeenCalled();
});
