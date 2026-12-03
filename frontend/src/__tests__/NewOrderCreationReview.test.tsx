import "@testing-library/jest-dom";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/operations/orders/new/page";
import { api } from "@/lib/api";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
import { creationRaw, saveCreationIntent } from "@/lib/order-creation-intent";
import { priceOrder } from "@/lib/order-pricing";
import { toast } from "sonner";
const mockRouter = { push: jest.fn(), replace: jest.fn(), back: jest.fn() };
let mockAuth = {
  user: { id: "00000000-0000-4000-8000-000000000145", role: "SUPERADMIN" },
  isAuthenticated: true,
};
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter }));
jest.mock("@/stores/authStore", () => ({ useAuthStore: () => mockAuth }));
jest.mock("@/lib/api", () => ({ api: { post: jest.fn(), get: jest.fn() } }));
jest.mock("sonner", () => ({ toast: { success: jest.fn(), info: jest.fn() } }));
const oid = "00000000-0000-4000-8000-000000000144";
function reply(payload: any) {
  const { items, ...pricing } = {
    ...priceOrder(payload.items, payload.delivery_fee),
    revision: 1,
  };
  return {
    version: 1,
    actor_id: "00000000-0000-4000-8000-000000000145",
    request_key: oid,
    order_id: oid,
    created_at: "2026-12-01T00:00:00Z",
    pricing,
  };
}
beforeEach(() => {
  jest.resetAllMocks();
  sessionStorage.clear();
  clearStoredTokens();
  storeTokens({ access_token: "create144", refresh_token: "refresh144" });
  mockAuth = {
    user: { id: "00000000-0000-4000-8000-000000000145", role: "SUPERADMIN" },
    isAuthenticated: true,
  };
  Object.defineProperty(global.crypto, "randomUUID", {
    configurable: true,
    value: () => oid,
  });
  jest
    .mocked(api.post)
    .mockImplementation(async (_url, payload) => reply(payload));
});
afterEach(() => {
  jest.restoreAllMocks();
  clearStoredTokens();
  sessionStorage.clear();
});
async function fill() {
  await waitFor(() =>
    expect(
      screen.queryByText(/Verificando envíos anteriores/),
    ).not.toBeInTheDocument(),
  );
  for (const [placeholder, value] of [
    ["Ej: Juan Pérez", "Cliente 144"],
    ["Nombre y teléfono", "Contacto local"],
    ["Calle, Número, Local", "Origen 144"],
    ["Calle, Número, Apartamento", "Destino 144"],
    ["Nombre del producto", "Producto exacto"],
  ])
    fireEvent.change(screen.getByPlaceholderText(placeholder), {
      target: { value },
    });
  const nums = screen.getAllByRole("spinbutton");
  for (const [i, v] of ["3", "0.10", "0.20"].entries())
    fireEvent.change(nums[i], { target: { value: v } });
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Crear Orden" })).toBeEnabled(),
  );
}
async function propose() {
  await fill();
  fireEvent.click(screen.getByRole("button", { name: "Crear Orden" }));
  return screen.findByRole("dialog", { name: "Confirmar nueva orden" });
}
async function confirm() {
  const d = await propose();
  fireEvent.click(
    within(d).getByRole("button", { name: "Confirmar y crear orden" }),
  );
}
it("shows the exact immutable proposal and cancel makes no write or reminder", async () => {
  render(<Page />);
  const dialog = await propose();
  expect(dialog).toHaveTextContent("Cliente 144");
  expect(dialog).toHaveTextContent("Destino 144");
  expect(dialog).toHaveTextContent("USD 0,50");
  expect(api.post).not.toHaveBeenCalled();
  expect(creationRaw("00000000-0000-4000-8000-000000000145")).toBeNull();
  fireEvent.click(
    within(dialog).getByRole("button", { name: "Volver al formulario" }),
  );
  expect(api.post).not.toHaveBeenCalled();
  expect(screen.getByPlaceholderText("Ej: Juan Pérez")).toHaveValue(
    "Cliente 144",
  );
});
it("saves the reminder before one POST, freezes fields, and displays confirmed prices without a timer redirect", async () => {
  let resolve!: (value: unknown) => void;
  let payload: any;
  jest.mocked(api.post).mockImplementation((_url, value) => {
    expect(creationRaw("00000000-0000-4000-8000-000000000145")).not.toBeNull();
    payload = value;
    return new Promise((yes) => {
      resolve = yes;
    });
  });
  render(<Page />);
  const d = await propose();
  const button = within(d).getByRole("button", {
    name: "Confirmar y crear orden",
  });
  act(() => {
    fireEvent.click(button);
    fireEvent.click(button);
    fireEvent.submit(document.querySelector("form")!);
  });
  expect(api.post).toHaveBeenCalledTimes(1);
  expect(screen.getByPlaceholderText("Ej: Juan Pérez")).toBeDisabled();
  expect(payload).toMatchObject({
    currency: "USD",
    total: "0.50",
    subtotal: "0.30",
    delivery_fee: "0.20",
  });
  expect(payload).not.toHaveProperty("nonce");
  await act(async () => resolve(reply(payload)));
  expect(
    await screen.findByRole("region", { name: "Creación confirmada de orden" }),
  ).toHaveTextContent(oid);
  expect(toast.success).toHaveBeenCalledTimes(1);
  expect(creationRaw("00000000-0000-4000-8000-000000000145")).not.toBeNull();
  expect(mockRouter.push).not.toHaveBeenCalled();
  expect(
    screen.queryByRole("button", { name: "Crear Orden" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ver orden creada" }));
  expect(mockRouter.push).toHaveBeenCalledWith(
    `/manager/operations/orders/${oid}`,
  );
});
it.each([undefined, 408, 500, 502, 503])(
  "never resends an uncertain result (%s), including across a remount",
  async (status) => {
    jest.mocked(api.post).mockRejectedValue({
      message: "Bearer secret",
      response: { status, data: { detail: "SELECT password" } },
    });
    const view = render(<Page />);
    await confirm();
    const dialog = await screen.findByRole("dialog", {
      name: "Revisa la creación de la orden",
    });
    expect(dialog).toHaveTextContent("puede haberse creado");
    expect(dialog).not.toHaveTextContent(/password|SELECT|Bearer/);
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(creationRaw("00000000-0000-4000-8000-000000000145")).not.toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar" }));
    fireEvent.submit(document.querySelector("form")!);
    expect(api.post).toHaveBeenCalledTimes(1);
    view.unmount();
    render(<Page />);
    expect(
      await screen.findByRole("region", {
        name: "Revisión de creación pendiente",
      }),
    ).toHaveTextContent("clave conservada");
    expect(screen.getByRole("button", { name: "Crear Orden" })).toBeDisabled();
    expect(api.post).toHaveBeenCalledTimes(1);
  },
);
it("does not accept an invalid success body as a confirmed creation or allow a retry", async () => {
  jest
    .mocked(api.post)
    .mockResolvedValue({ id: oid, status: "PENDIENTE", pricing: null });
  render(<Page />);
  await confirm();
  expect(
    await screen.findByRole("dialog", {
      name: "Revisa la creación de la orden",
    }),
  ).toHaveTextContent("No se pudo confirmar");
  expect(toast.success).not.toHaveBeenCalled();
  expect(mockRouter.push).not.toHaveBeenCalled();
  expect(creationRaw("00000000-0000-4000-8000-000000000145")).not.toBeNull();
});
it.each([400, 401, 403, 409, 422, 429])(
  "retains a rejected or conflicting submission (%s) without exposing raw details",
  async (status) => {
    jest.mocked(api.post).mockRejectedValue({
      response: {
        status,
        data: { detail: [{ msg: "SELECT private_password" }] },
      },
    });
    render(<Page />);
    await confirm();
    const d = await screen.findByRole("dialog", {
      name: "Revisa la creación de la orden",
    });
    expect(d).toHaveTextContent("No se pudo confirmar");
    expect(d).not.toHaveTextContent(/SELECT|private_password/);
    expect(creationRaw("00000000-0000-4000-8000-000000000145")).not.toBeNull();
    fireEvent.click(within(d).getByRole("button", { name: "Cerrar" }));
    expect(screen.getByRole("button", { name: "Crear Orden" })).toBeDisabled();
  },
);
it("requires explicit review before clearing the reminder and empties the old payload without another write", async () => {
  saveCreationIntent("00000000-0000-4000-8000-000000000145");
  render(<Page />);
  fireEvent.click(
    await screen.findByRole("button", {
      name: "Cerrar recordatorio tras revisar",
    }),
  );
  const d = await screen.findByRole("dialog", {
    name: "Cerrar recordatorio local",
  });
  const close = within(d).getByRole("button", {
    name: "Cerrar recordatorio y vaciar formulario",
  });
  expect(close).toBeDisabled();
  expect(d).toHaveTextContent("No cancela una orden");
  fireEvent.click(within(d).getByRole("checkbox"));
  fireEvent.click(close);
  await waitFor(() =>
    expect(creationRaw("00000000-0000-4000-8000-000000000145")).toBeNull(),
  );
  expect(screen.getByPlaceholderText("Ej: Juan Pérez")).toHaveValue("");
  expect(api.post).not.toHaveBeenCalled();
});
it("fails before writing when local storage is unavailable", async () => {
  render(<Page />);
  const d = await propose();
  jest.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw Error("secret storage");
  });
  fireEvent.click(
    within(d).getByRole("button", { name: "Confirmar y crear orden" }),
  );
  expect(
    await screen.findByRole("dialog", {
      name: "Revisa la creación de la orden",
    }),
  ).not.toHaveTextContent("secret");
  expect(api.post).not.toHaveBeenCalled();
});
it("ignores late acknowledgements after unmount while retaining the reminder", async () => {
  let resolve!: (value: unknown) => void;
  let payload: any;
  jest.mocked(api.post).mockImplementation((_u, p) => {
    payload = p;
    return new Promise((yes) => (resolve = yes));
  });
  const v = render(<Page />);
  await confirm();
  v.unmount();
  await act(async () => resolve(reply(payload)));
  expect(toast.success).not.toHaveBeenCalled();
  expect(mockRouter.push).not.toHaveBeenCalled();
  expect(creationRaw("00000000-0000-4000-8000-000000000145")).not.toBeNull();
});
it("retires proposal data across account changes and never applies the old acknowledgement", async () => {
  let resolve!: (value: unknown) => void;
  let payload: any;
  jest.mocked(api.post).mockImplementation((_u, p) => {
    payload = p;
    return new Promise((yes) => (resolve = yes));
  });
  render(<Page />);
  await confirm();
  act(() => {
    mockAuth = {
      user: { id: "00000000-0000-4000-8000-000000000146", role: "SUPERADMIN" },
      isAuthenticated: true,
    };
    storeTokens({ access_token: "other", refresh_token: "other-refresh" });
  });
  await act(async () => resolve(reply(payload)));
  expect(screen.getByPlaceholderText("Ej: Juan Pérez")).toHaveValue("");
  expect(
    screen.queryByRole("region", { name: "Creación confirmada de orden" }),
  ).not.toBeInTheDocument();
  expect(toast.success).not.toHaveBeenCalled();
  expect(mockRouter.push).not.toHaveBeenCalled();
  expect(creationRaw("00000000-0000-4000-8000-000000000145")).not.toBeNull();
  expect(creationRaw("00000000-0000-4000-8000-000000000146")).toBeNull();
});
it.each(["AUDITOR", "CLIENTE", "REPARTIDOR"])(
  "does not mount the manager form for %s",
  async (role) => {
    mockAuth.user.role = role;
    render(<Page />);
    expect(screen.queryByRole("form")).not.toBeInTheDocument();
    await waitFor(() =>
      expect(mockRouter.replace).toHaveBeenCalledWith("/login"),
    );
    expect(api.post).not.toHaveBeenCalled();
    expect(sessionStorage.length).toBe(0);
  },
);

it.each(["GERENTE", "OPERADOR"])(
  "preserves the existing operational creation access for %s",
  async (role) => {
    mockAuth.user.role = role;
    render(<Page />);
    const d = await propose();
    expect(d).toHaveTextContent("USD 0,50");
    expect(api.post).not.toHaveBeenCalled();
    fireEvent.click(
      within(d).getByRole("button", { name: "Volver al formulario" }),
    );
  },
);

it("recovers after remount with GET only and keeps the key until explicit next order", async () => {
  jest.mocked(api.post).mockRejectedValue({ response: { status: 503 } });
  const v = render(<Page />);
  await confirm();
  const d = await screen.findByRole("dialog", {
    name: "Revisa la creación de la orden",
  });
  fireEvent.click(within(d).getByRole("button", { name: "Cerrar" }));
  v.unmount();
  render(<Page />);
  jest.mocked(api.get).mockResolvedValue(
    reply({
      items: [{ quantity: 3, unit_price: "0.10" }],
      delivery_fee: "0.20",
    }),
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Consultar comprobante" }),
  );
  expect(
    await screen.findByRole("region", { name: "Creación confirmada de orden" }),
  ).toHaveTextContent("importes originales");
  expect(api.post).toHaveBeenCalledTimes(1);
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(creationRaw("00000000-0000-4000-8000-000000000145")).not.toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Preparar otra orden" }));
  await waitFor(() =>
    expect(creationRaw("00000000-0000-4000-8000-000000000145")).toBeNull(),
  );
  expect(screen.getByPlaceholderText("Ej: Juan Pérez")).toHaveValue("");
  expect(api.post).toHaveBeenCalledTimes(1);
});
it.each([404, 401, 403, 409, 500])(
  "retains the reminder after unavailable GET %s",
  async (status) => {
    const { saveReceiptedCreationIntent } =
      await import("@/lib/order-creation-intent");
    saveReceiptedCreationIntent("00000000-0000-4000-8000-000000000145");
    jest.mocked(api.get).mockRejectedValue({
      response: { status, data: { detail: "secretSQL" } },
    });
    render(<Page />);
    fireEvent.click(
      await screen.findByRole("button", { name: "Consultar comprobante" }),
    );
    expect(
      await screen.findByRole("dialog", {
        name: "Revisa la creación de la orden",
      }),
    ).not.toHaveTextContent("secretSQL");
    expect(creationRaw("00000000-0000-4000-8000-000000000145")).not.toBeNull();
    expect(api.post).not.toHaveBeenCalled();
  },
);
it("does not offer server lookup for a legacy reminder", async () => {
  saveCreationIntent("00000000-0000-4000-8000-000000000145");
  render(<Page />);
  await screen.findByRole("region", { name: "Revisión de creación pendiente" });
  expect(
    screen.queryByRole("button", { name: "Consultar comprobante" }),
  ).not.toBeInTheDocument();
  expect(api.get).not.toHaveBeenCalled();
});

it("does not confirm a GET result when its local marker was replaced", async () => {
  const { saveReceiptedCreationIntent } =
    await import("@/lib/order-creation-intent");
  const owner = "00000000-0000-4000-8000-000000000145";
  const saved = saveReceiptedCreationIntent(owner);
  let resolve!: (v: unknown) => void;
  jest
    .mocked(api.get)
    .mockImplementation(() => new Promise((yes) => (resolve = yes)));
  render(<Page />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Consultar comprobante" }),
  );
  sessionStorage.setItem(
    `delivery360-order-creation-review-v1:${owner}`,
    saved.raw + " ",
  );
  await act(async () =>
    resolve(
      reply({
        items: [{ quantity: 3, unit_price: "0.10" }],
        delivery_fee: "0.20",
      }),
    ),
  );
  expect(
    screen.queryByRole("region", { name: "Creación confirmada de orden" }),
  ).not.toBeInTheDocument();
  expect(toast.success).not.toHaveBeenCalled();
  expect(creationRaw(owner)).toBe(saved.raw + " ");
  expect(api.post).not.toHaveBeenCalled();
});
