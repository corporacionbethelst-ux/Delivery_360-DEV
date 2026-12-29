import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/operations/orders/[id]/edit/page";
import { api } from "@/lib/api";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { priceOrder } from "@/lib/order-pricing";
import {
  beginOrderEdit,
  clearOrderEdit,
  pendingOrderEdit,
} from "@/lib/order-edit-session";
import { saveOrderEdit } from "@/services/order-edit.service";
import { toast } from "@/lib/feedback";
const actor = "00000000-0000-4000-8000-000000000315",
  oid = "00000000-0000-4000-8000-000000000316",
  other = "00000000-0000-4000-8000-000000000317";
let mockId = oid,
  mockUser: { id: string; role: string } | null;
const mockRouter = { push: jest.fn(), replace: jest.fn(), back: jest.fn() };
jest.mock("next/navigation", () => ({
  useParams: () => ({ id: mockId }),
  useRouter: () => mockRouter,
}));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({ user: mockUser, isAuthenticated: !!mockUser }),
}));
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), patch: jest.fn() } }));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn() } }));
const get = jest.mocked(api.get),
  patch = jest.mocked(api.patch);
const pricing = {
  ...priceOrder(
    [{ product_name: "Producto exacto", quantity: "3", unit_price: "0.10" }],
    "0.20",
  ),
  revision: 4,
};
const original = {
  id: oid,
  external_id: "ED-315",
  status: "PENDIENTE",
  currency: "USD",
  customer_name: "Cliente privado",
  customer_phone: "0123",
  pickup_address: "Recogida inicial",
  pickup_name: "Local",
  pickup_phone: "0456",
  delivery_address: "Destino inicial",
  delivery_reference: "Referencia",
  delivery_instructions: "Instrucciones",
  priority: "NORMAL",
  collection_locked: false,
  pricing,
  subtotal: 0.3,
  delivery_fee: 0.2,
  total: 0.5,
};
let row: typeof original;
function deferred() {
  let resolve!: (v: unknown) => void;
  let reject!: (v: unknown) => void;
  const promise = new Promise((a, b) => {
    resolve = a;
    reject = b;
  });
  return { promise, resolve, reject };
}
const save = () => screen.getByRole("button", { name: "Guardar Cambios" });
const address = () => screen.getByLabelText("Dirección de entrega *");
const fee = () => screen.getByLabelText("Costo de envío");
async function mount() {
  const view = render(<Page />);
  await screen.findByDisplayValue("Destino inicial");
  return view;
}
function prepare() {
  fireEvent.change(address(), { target: { value: "Destino nuevo" } });
  fireEvent.click(save());
  return screen.getByRole("dialog", { name: "Confirmar cambios de la orden" });
}
function confirm() {
  fireEvent.click(
    within(
      screen.getByRole("dialog", { name: "Confirmar cambios de la orden" }),
    ).getByRole("button", { name: "Confirmar cambios" }),
  );
}
async function close(title: string) {
  const modal = await screen.findByRole("dialog", { name: title });
  fireEvent.click(within(modal).getByRole("button", { name: "Volver" }));
}
async function read() {
  fireEvent.click(
    screen.getByRole("button", {
      name: "Consultar estado actual",
    }),
  );
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Revisar versión consultada" }),
    ).toBeEnabled(),
  );
}
function adopt() {
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar versión consultada" }),
  );
  fireEvent.click(
    within(
      screen.getByRole("dialog", { name: "Usar la versión consultada" }),
    ).getByRole("button", { name: "Cargar versión y retirar aviso" }),
  );
}
beforeEach(() => {
  jest.resetAllMocks();
  sessionStorage.clear();
  mockId = oid;
  mockUser = { id: actor, role: "SUPERADMIN" };
  storeTokens({ access_token: "edit-a", refresh_token: "edit-r" });
  row = { ...original };
  get.mockImplementation(async () => row);
  patch.mockImplementation(async (_url, body) => {
    const input = body as Record<string, unknown>;
    row = {
      ...row,
      ...input,
      pickup_name: (input.pickup_contact as string) ?? row.pickup_name,
      pricing: input.items
        ? {
            ...priceOrder(input.items as never, input.delivery_fee as string),
            revision: 5,
          }
        : row.pricing,
    } as typeof row;
    return row;
  });
});
afterEach(() => {
  act(() => clearStoredTokens());
  jest.restoreAllMocks();
});
it.each(["SUPERADMIN", "GERENTE", "OPERADOR"])(
  "allows the backend authorized %s role and reads exact prices",
  async (role) => {
    mockUser!.role = role;
    await mount();
    expect(save()).toBeEnabled();
    expect(fee()).toHaveValue(0.2);
    expect(screen.getByLabelText("Nombre *")).toBeDisabled();
    expect(get).toHaveBeenCalledTimes(1);
    expect(patch).not.toHaveBeenCalled();
  },
);
it.each(["REPARTIDOR", "CLIENTE", "AUDITOR", "unknown", null])(
  "blocks %s before reading private data",
  (role) => {
    mockUser = role ? { id: actor, role } : null;
    render(<Page />);
    expect(get).not.toHaveBeenCalled();
    expect(patch).not.toHaveBeenCalled();
    expect(
      screen.queryByDisplayValue("Cliente privado"),
    ).not.toBeInTheDocument();
  },
);
it("requires a cancellable modal before PATCH and verifies the complete receipt", async () => {
  await mount();
  prepare();
  expect(patch).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Volver al borrador" }));
  expect(address()).toHaveValue("Destino nuevo");
  fireEvent.click(save());
  confirm();
  await waitFor(() =>
    expect(mockRouter.push).toHaveBeenCalledWith(
      "/manager/operations/orders/" + oid,
    ),
  );
  expect(patch).toHaveBeenCalledTimes(1);
  expect(patch).toHaveBeenCalledWith(
    "/orders/" + oid,
    expect.objectContaining({
      delivery_address: "Destino nuevo",
      expected_pricing_revision: 4,
      total: "0.50",
      items: pricing.items,
    }),
  );
  expect(toast.success).toHaveBeenCalledTimes(1);
  expect(pendingOrderEdit(actor, oid)).toBe(false);
});
it("writes only metadata for a collection locked price and supports explicit blank optional fields", async () => {
  row = { ...row, collection_locked: true };
  await mount();
  expect(fee()).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Referencia de entrega"), {
    target: { value: "" },
  });
  prepare();
  confirm();
  await waitFor(() => expect(mockRouter.push).toHaveBeenCalled());
  const body = patch.mock.calls[0][1] as Record<string, unknown>;
  expect(body.delivery_reference).toBe("");
  for (const name of [
    "items",
    "currency",
    "subtotal",
    "total",
    "delivery_fee",
    "expected_pricing_revision",
  ])
    expect(body).not.toHaveProperty(name);
});
it.each(["EN_RUTA", "ENTREGADO", "CANCELADO"])(
  "keeps %s read only",
  async (status) => {
    row = { ...row, status };
    await mount();
    expect(save()).toBeDisabled();
    expect(address()).toBeDisabled();
  },
);
it("does not infer USD or exact values for an unknown currency", async () => {
  row = { ...row, currency: "VES", pricing: undefined as never };
  await mount();
  expect(save()).toBeDisabled();
  expect(patch).not.toHaveBeenCalled();
});
it("historical USD requires entering a valid fee instead of guessing a new price", async () => {
  row = { ...row, pricing: undefined as never };
  await mount();
  expect(fee()).toHaveValue(null);
  expect(save()).toBeDisabled();
  expect(screen.getByText(/Precio histórico/)).toBeInTheDocument();
});
it("blocks duplicate confirmations synchronously while waiting for an acknowledgement", async () => {
  const gate = deferred();
  patch.mockReturnValue(gate.promise as never);
  await mount();
  prepare();
  const button = screen.getByRole("button", {
    name: "Confirmar cambios",
  });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(patch).toHaveBeenCalledTimes(1);
  expect(pendingOrderEdit(actor, oid)).toBe(true);
  expect(toast.success).not.toHaveBeenCalled();
  await act(async () => gate.reject(new Error("PRIVATE_INTERNAL_VALUE")));
  await close("Resultado del guardado por confirmar");
  expect(save()).toBeDisabled();
  expect(address()).toHaveValue("Destino nuevo");
  expect(document.body).not.toHaveTextContent("PRIVATE_INTERNAL_VALUE");
});
it("retains a minimal tab marker after lost acknowledgement and reload never replays a PATCH", async () => {
  patch.mockRejectedValue(new Error("private transport"));
  let view = await mount();
  prepare();
  confirm();
  await close("Resultado del guardado por confirmar");
  expect(address()).toHaveValue("Destino nuevo");
  expect(
    sessionStorage.getItem(`delivery360:order-edit-pending:v1:${actor}:${oid}`),
  ).toBe('{"version":1}');
  view.unmount();
  view = await mount();
  expect(save()).toBeDisabled();
  expect(patch).toHaveBeenCalledTimes(1);
  expect(mockRouter.push).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
});
it("GET preserves the draft; only explicit adoption replaces it and clears the marker without writing", async () => {
  patch.mockRejectedValue(new Error("lost"));
  await mount();
  prepare();
  confirm();
  await close("Resultado del guardado por confirmar");
  row = { ...row, delivery_address: "Destino concurrente" };
  await read();
  expect(address()).toHaveValue("Destino nuevo");
  expect(
    screen.getByText("Entrega consultada: Destino concurrente"),
  ).toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar versión consultada" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Conservar borrador" }));
  expect(pendingOrderEdit(actor, oid)).toBe(true);
  expect(address()).toHaveValue("Destino nuevo");
  adopt();
  expect(address()).toHaveValue("Destino concurrente");
  expect(pendingOrderEdit(actor, oid)).toBe(false);
  expect(save()).toBeEnabled();
  expect(patch).toHaveBeenCalledTimes(1);
});
it("a failed refresh invalidates the review and blocks saving while preserving the draft", async () => {
  await mount();
  fireEvent.change(address(), { target: { value: "Mi borrador" } });
  get.mockRejectedValueOnce(new Error("PRIVATE_INTERNAL_VALUE"));
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar estado actual" }),
  );
  await close("Orden por confirmar");
  expect(address()).toHaveValue("Mi borrador");
  expect(save()).toBeDisabled();
  expect(
    screen.getByRole("button", { name: "Revisar versión consultada" }),
  ).toBeDisabled();
  await read();
  expect(save()).toBeDisabled();
  expect(address()).toHaveValue("Mi borrador");
  adopt();
  expect(address()).toHaveValue("Destino inicial");
  expect(save()).toBeEnabled();
  expect(patch).not.toHaveBeenCalled();
});
it("a failed first read shows an unknown state instead of an empty editable order", async () => {
  get.mockRejectedValueOnce(new Error("PRIVATE_INTERNAL_VALUE"));
  render(<Page />);
  await close("Orden por confirmar");
  expect(
    screen.queryByLabelText("Dirección de entrega *"),
  ).not.toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent(
    "No hay una versión verificada",
  );
  fireEvent.click(screen.getByRole("button", { name: "Consultar orden" }));
  await screen.findByDisplayValue("Destino inicial");
  expect(save()).toBeEnabled();
});
it("412 preserves the draft and demands a new read before another user decision", async () => {
  patch.mockRejectedValue({
    response: { status: 412, data: { detail: "PRIVATE_INTERNAL_VALUE" } },
  });
  await mount();
  fireEvent.change(fee(), { target: { value: "0.50" } });
  prepare();
  confirm();
  await close("Precio por revisar");
  expect(fee()).toHaveValue(0.5);
  expect(address()).toHaveValue("Destino nuevo");
  expect(save()).toBeDisabled();
  expect(patch).toHaveBeenCalledTimes(1);
});
it.each([401, 403])(
  "retires private fields on a %s GET failure",
  async (status) => {
    await mount();
    get.mockRejectedValueOnce({ response: { status } });
    fireEvent.click(
      screen.getByRole("button", { name: "Consultar estado actual" }),
    );
    await close("Orden por confirmar");
    expect(
      screen.queryByDisplayValue("Cliente privado"),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByLabelText("Dirección de entrega *"),
    ).not.toBeInTheDocument();
  },
);
it.each([401, 403])(
  "retires private fields on a %s PATCH denial but retains the marker",
  async (status) => {
    patch.mockRejectedValue({ response: { status } });
    await mount();
    prepare();
    confirm();
    await close("Resultado del guardado por confirmar");
    expect(
      screen.queryByDisplayValue("Cliente privado"),
    ).not.toBeInTheDocument();
    expect(pendingOrderEdit(actor, oid)).toBe(true);
  },
);
it("refuses to start HTTP when the tab reminder cannot be stored", async () => {
  await mount();
  prepare();
  jest.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("storage blocked");
  });
  confirm();
  await close("No se inició el guardado");
  expect(patch).not.toHaveBeenCalled();
  expect(save()).toBeDisabled();
});
it("keeps saving blocked when removing a marker fails after valid acknowledgement", async () => {
  await mount();
  prepare();
  jest.spyOn(Storage.prototype, "removeItem").mockImplementation(() => {
    throw new Error("storage blocked");
  });
  confirm();
  await close("Guardado confirmado; aviso por retirar");
  expect(mockRouter.push).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
  expect(save()).toBeDisabled();
  expect(pendingOrderEdit(actor, oid)).toBe(true);
});
it("never adopts an unreviewed version when marker removal fails", async () => {
  beginOrderEdit(actor, oid);
  await mount();
  jest.spyOn(Storage.prototype, "removeItem").mockImplementation(() => {
    throw new Error("blocked");
  });
  adopt();
  await close("Aviso local por revisar");
  expect(save()).toBeDisabled();
  expect(pendingOrderEdit(actor, oid)).toBe(true);
  expect(patch).not.toHaveBeenCalled();
});
it("malformed markers fail closed without erasing evidence or transmitting", async () => {
  sessionStorage.setItem(
    `delivery360:order-edit-pending:v1:${actor}:${oid}`,
    "bad",
  );
  await mount();
  expect(save()).toBeDisabled();
  expect(patch).not.toHaveBeenCalled();
});
it("the marker is account/order scoped and stores no private payload", () => {
  beginOrderEdit(actor, oid);
  expect(pendingOrderEdit(actor, oid)).toBe(true);
  expect(pendingOrderEdit(other, oid)).toBe(false);
  expect(pendingOrderEdit(actor, other)).toBe(false);
  expect(() => beginOrderEdit(actor, oid)).toThrow();
  clearOrderEdit(actor, oid);
  expect(pendingOrderEdit(actor, oid)).toBe(false);
});
it("raw credential change before React reconciliation cannot confirm the old draft", async () => {
  await mount();
  prepare();
  localStorage.setItem("access_token", "raw-new-session");
  confirm();
  expect(patch).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
});
it("a late PATCH from a replaced session cannot redirect, toast or clear its marker", async () => {
  const gate = deferred();
  patch.mockReturnValue(gate.promise as never);
  await mount();
  prepare();
  confirm();
  act(() =>
    storeTokens({ access_token: "new-session", refresh_token: "new-r" }),
  );
  await act(async () =>
    gate.resolve({
      ...original,
      delivery_address: "Destino nuevo",
      pricing: { ...pricing, revision: 5 },
    }),
  );
  expect(mockRouter.push).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
  expect(pendingOrderEdit(actor, oid)).toBe(true);
});
it("a late read from a different route cannot repopulate the current order", async () => {
  const gate = deferred();
  get.mockReturnValueOnce(gate.promise as never);
  const view = render(<Page />);
  mockId = other;
  row = { ...original, id: other, delivery_address: "Otra orden" };
  view.rerender(<Page />);
  await screen.findByDisplayValue("Otra orden");
  await act(async () => gate.resolve(original));
  expect(address()).toHaveValue("Otra orden");
  expect(screen.queryByDisplayValue("Destino inicial")).not.toBeInTheDocument();
});
it.each([
  "id",
  "pickup_address",
  "pickup_name",
  "delivery_reference",
  "priority",
  "product_name",
  "revision",
  "total",
])(
  "an HTTP 200 with contradictory %s is not accepted as success",
  async (field) => {
    patch.mockImplementation(async (_url, body) => {
      const input = body as Record<string, unknown>;
      const result = {
        ...original,
        ...input,
        pickup_name: input.pickup_contact,
        pricing: { ...pricing, revision: 5 },
      };
      if (field === "product_name")
        result.pricing = {
          ...result.pricing,
          items: [{ ...pricing.items[0], product_name: "Unrequested" }],
        };
      else if (field === "revision") result.pricing.revision = 99;
      else if (field === "total") result.pricing.total = "9.00";
      else
        (result as Record<string, unknown>)[field] =
          field === "id" ? other : "CONTRADICTORY";
      return result;
    });
    await mount();
    prepare();
    confirm();
    await close("Resultado del guardado por confirmar");
    expect(pendingOrderEdit(actor, oid)).toBe(true);
    expect(toast.success).not.toHaveBeenCalled();
    expect(mockRouter.push).not.toHaveBeenCalled();
    expect(patch).toHaveBeenCalledTimes(1);
  },
);
it("the edit wrapper refuses invalid identifiers before sending HTTP", async () => {
  await expect(
    saveOrderEdit("invalid", { delivery_address: "A" }),
  ).rejects.toThrow();
  expect(patch).not.toHaveBeenCalled();
});
it("shared update failures do not log private API payloads", async () => {
  const log = jest.spyOn(console, "error").mockImplementation(() => {});
  patch.mockRejectedValue(new Error("PRIVATE_INTERNAL_VALUE"));
  await expect(saveOrderEdit(oid, { delivery_address: "B" })).rejects.toThrow(
    "PRIVATE_INTERNAL_VALUE",
  );
  expect(log).not.toHaveBeenCalled();
});

it("an invalid route is rejected before any private API request", async () => {
  mockId = "not-an-order";
  render(<Page />);
  await close("Orden por confirmar");
  expect(get).not.toHaveBeenCalled();
  expect(patch).not.toHaveBeenCalled();
});
it("a contradictory GET identity is never adopted as the editable order", async () => {
  get.mockResolvedValueOnce({ ...original, id: other });
  render(<Page />);
  await close("Orden por confirmar");
  expect(screen.queryByDisplayValue("Cliente privado")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Guardar Cambios" }),
  ).not.toBeInTheDocument();
});
