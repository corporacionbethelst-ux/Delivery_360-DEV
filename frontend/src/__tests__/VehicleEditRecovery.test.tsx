import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/fleet/vehicles/[id]/page";
import { vehicleService, type Vehicle } from "@/services/vehicle.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { toast } from "@/lib/feedback";
const id = "123e4567-e89b-42d3-a456-426614174000";
const mockRouter = { push: jest.fn(), replace: jest.fn(), back: jest.fn() };
let mockRole = "GERENTE",
  mockAuthenticated = true;
jest.mock("next/navigation", () => ({
  useParams: () => ({ id: "123e4567-e89b-42d3-a456-426614174000" }),
  useRouter: () => mockRouter,
}));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({
    isAuthenticated: mockAuthenticated,
    user: { id: "11111111-1111-4111-8111-111111111111", role: mockRole },
  }),
}));
jest.mock("@/services/vehicle.service", () => ({
  vehicleService: { getById: jest.fn(), update: jest.fn() },
}));
jest.mock("@/lib/feedback", () => ({
  toast: { success: jest.fn(), error: jest.fn() },
}));
const service = jest.mocked(vehicleService);
const row = {
  id,
  edit_revision: "a".repeat(64),
  plate: "TEST-195",
  model: "Modelo",
  color: "Azul",
  year: 2026,
  status: "ACTIVO",
  type: "MOTO",
  notes: "Original",
  insurance_expiry: null,
  created_at: "2026-01-01",
} as Vehicle;
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}
async function start() {
  render(<Page />);
  await screen.findByDisplayValue("Original");
}
const save = () =>
  fireEvent.click(screen.getByRole("button", { name: "Guardar Cambios" }));
beforeEach(() => {
  jest.clearAllMocks();
  mockRole = "GERENTE";
  mockAuthenticated = true;
  clearStoredTokens();
  storeTokens({ access_token: "vehicle195", refresh_token: "refresh195" });
  service.getById.mockResolvedValue(row);
  service.update.mockResolvedValue(row);
});
afterEach(() => {
  clearStoredTokens();
  jest.useRealTimers();
});
it("sends one synchronous save, freezes the draft, validates its acknowledgement and has explicit navigation", async () => {
  const pending = deferred<Vehicle>();
  service.update.mockReturnValueOnce(pending.promise);
  await start();
  const button = screen.getByRole("button", { name: "Guardar Cambios" });
  act(() => {
    button.click();
    button.click();
  });
  expect(service.update).toHaveBeenCalledTimes(1);
  expect(screen.getByLabelText("Modelo *")).toBeDisabled();
  await act(async () => pending.resolve(row));
  await screen.findByText(/El resultado fue confirmado/);
  expect(toast.success).toHaveBeenCalledTimes(1);
  expect(mockRouter.push).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Volver al catálogo" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/fleet/vehicles");
});
it.each([
  new Error("private-diagnostic"),
  Object.assign(new Error("private"), { status: 500 }),
  { ...row, id: "unrelated" },
  { ...row, notes: "Other" },
  { ...row, edit_revision: "broken" },
])(
  "keeps an unknown or malformed save blocked without raw diagnostics %#",
  async (value) => {
    if (value instanceof Error) service.update.mockRejectedValueOnce(value);
    else service.update.mockResolvedValueOnce(value as Vehicle);
    await start();
    save();
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Revisar resultado del guardado");
    expect(dialog).not.toHaveTextContent("private");
    expect(toast.success).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(
      screen.getByRole("button", { name: "Guardar Cambios" }),
    ).toBeDisabled();
    save();
    expect(service.update).toHaveBeenCalledTimes(1);
    fireEvent.click(
      screen.getByRole("button", { name: "Revisar resultado del guardado" }),
    );
    expect(
      screen.getByRole("button", { name: "Consultar ficha actual" }),
    ).toBeEnabled();
  },
);
it("recovers only by GET, replaces the draft deliberately and uses the newly observed revision for a later manual save", async () => {
  service.update.mockRejectedValueOnce(new Error("lost acknowledgement"));
  await start();
  fireEvent.change(screen.getByLabelText("Notas Internas"), {
    target: { value: "Old draft" },
  });
  save();
  await screen.findByRole("dialog");
  const current = {
    ...row,
    notes: "Server value",
    edit_revision: "b".repeat(64),
  };
  service.getById.mockResolvedValueOnce(current);
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar ficha actual" }),
  );
  await screen.findByDisplayValue("Server value");
  expect(service.update).toHaveBeenCalledTimes(1);
  expect(service.getById).toHaveBeenCalledTimes(2);
  expect(toast.success).not.toHaveBeenCalled();
  service.update.mockResolvedValueOnce(current);
  save();
  await waitFor(() =>
    expect(service.update).toHaveBeenLastCalledWith(
      id,
      expect.objectContaining({ notes: "Server value" }),
      "b".repeat(64),
    ),
  );
});
it("a failed recovery read never restores an editable stale snapshot or replays PATCH", async () => {
  service.update.mockRejectedValueOnce(new Error("lost"));
  await start();
  save();
  await screen.findByRole("dialog");
  service.getById.mockRejectedValueOnce(new Error("private read failure"));
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar ficha actual" }),
  );
  await screen.findByText(/No se pudo cargar una ficha válida/);
  fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
  expect(
    screen.queryByRole("button", { name: "Guardar Cambios" }),
  ).not.toBeInTheDocument();
  expect(service.update).toHaveBeenCalledTimes(1);
  expect(screen.queryByText("private read failure")).not.toBeInTheDocument();
});
it.each([401, 403])(
  "denial %s retires the private draft and cannot trigger another update",
  async (status) => {
    service.update.mockRejectedValueOnce(
      Object.assign(new Error("private"), { status }),
    );
    await start();
    save();
    await screen.findByRole("dialog");
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(screen.queryByDisplayValue("Original")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Guardar Cambios" }),
    ).not.toBeInTheDocument();
    expect(service.update).toHaveBeenCalledTimes(1);
  },
);
it("a known plate rejection preserves the editable draft and does not refresh its revision", async () => {
  service.update.mockRejectedValueOnce(
    Object.assign(new Error("private"), {
      status: 409,
      code: "VEHICLE_PLATE_CONFLICT",
    }),
  );
  await start();
  save();
  await screen.findByText("La placa ya está registrada");
  fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
  expect(screen.getByLabelText("Modelo *")).toBeEnabled();
  expect(service.getById).toHaveBeenCalledTimes(1);
  expect(service.update).toHaveBeenCalledTimes(1);
});
it("a revision conflict preserves the draft but requires reading before another write", async () => {
  service.update.mockRejectedValueOnce(
    Object.assign(new Error("private"), { status: 409 }),
  );
  await start();
  save();
  await screen.findByText(/La ficha o su asignación cambió/);
  fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
  expect(screen.getByDisplayValue("Original")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Guardar Cambios" }),
  ).toBeDisabled();
});
it("withdraws late save acknowledgements on unmount", async () => {
  const pending = deferred<Vehicle>();
  service.update.mockReturnValueOnce(pending.promise);
  const view = render(<Page />);
  await screen.findByDisplayValue("Original");
  save();
  view.unmount();
  await act(async () => pending.resolve(row));
  expect(toast.success).not.toHaveBeenCalled();
  expect(mockRouter.push).not.toHaveBeenCalled();
});
it("credential rotation retires the previous draft and its late save acknowledgement", async () => {
  const pending = deferred<Vehicle>();
  service.update.mockReturnValueOnce(pending.promise);
  await start();
  save();
  service.getById.mockResolvedValueOnce({ ...row, notes: "New account read" });
  act(() =>
    storeTokens({
      access_token: "replacement195",
      refresh_token: "replacement-refresh195",
    }),
  );
  await screen.findByDisplayValue("New account read");
  await act(async () => pending.resolve(row));
  expect(toast.success).not.toHaveBeenCalled();
  expect(screen.queryByDisplayValue("Original")).not.toBeInTheDocument();
  expect(service.update).toHaveBeenCalledTimes(1);
});
it.each(["OPERADOR", "REPARTIDOR"])(
  "rejects editor role %s before loading a private vehicle",
  async (role) => {
    mockRole = role;
    render(<Page />);
    await waitFor(() =>
      expect(mockRouter.replace).toHaveBeenCalledWith("/login"),
    );
    expect(service.getById).not.toHaveBeenCalled();
    expect(service.update).not.toHaveBeenCalled();
  },
);
it("does not load an unauthenticated editor", async () => {
  mockAuthenticated = false;
  render(<Page />);
  await waitFor(() =>
    expect(mockRouter.replace).toHaveBeenCalledWith("/login"),
  );
  expect(service.getById).not.toHaveBeenCalled();
});
