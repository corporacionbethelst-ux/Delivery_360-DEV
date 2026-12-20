import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/fleet/vehicles/new/page";
import { vehicleService, type Vehicle } from "@/services/vehicle.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { toast } from "@/lib/feedback";
const mockRouter = { push: jest.fn(), replace: jest.fn(), back: jest.fn() };
let mockRole = "GERENTE",
  mockUser = "11111111-1111-4111-8111-111111111111",
  mockAuthenticated = true;
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter }));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({
    isAuthenticated: mockAuthenticated,
    user: { id: mockUser, role: mockRole },
  }),
}));
jest.mock("@/services/vehicle.service", () => ({
  vehicleService: { create: jest.fn(), getAll: jest.fn() },
}));
jest.mock("@/lib/feedback", () => ({
  toast: { success: jest.fn(), error: jest.fn() },
}));
jest.mock("@/components/ui/select", () => ({
  Select: ({ children, value, disabled, onValueChange }: any) => (
    <select
      aria-label="Tipo de Vehículo"
      value={value}
      disabled={disabled}
      onChange={(e) => onValueChange(e.target.value)}
    >
      <option value="" />
      {children}
    </select>
  ),
  SelectTrigger: () => null,
  SelectValue: () => null,
  SelectContent: ({ children }: any) => <>{children}</>,
  SelectItem: ({ children, value }: any) => (
    <option value={value}>{children}</option>
  ),
}));
const service = jest.mocked(vehicleService);
const row = {
  id: "123e4567-e89b-42d3-a456-426614174000",
  edit_revision: "a".repeat(64),
  plate: "TEST-196",
  type: "MOTO",
  model: "Modelo",
  color: "Azul",
  year: 2026,
  status: "ACTIVO",
  notes: null,
  insurance_expiry: null,
  created_at: "2026-01-01",
} as Vehicle;
function fill() {
  for (const [label, value] of [
    ["Placa / Patente *", "TEST-196"],
    ["Modelo *", "Modelo"],
    ["Color *", "Azul"],
    ["Año *", "2026"],
  ])
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "MOTO" } });
}
const save = () =>
  fireEvent.submit(
    screen.getByRole("button", { name: "Guardar Vehículo" }).closest("form")!,
  );
beforeEach(() => {
  jest.clearAllMocks();
  mockRole = "GERENTE";
  mockUser = "11111111-1111-4111-8111-111111111111";
  mockAuthenticated = true;
  clearStoredTokens();
  storeTokens({ access_token: "create196", refresh_token: "refresh196" });
  service.create.mockResolvedValue(row);
});
afterEach(() => clearStoredTokens());
it("reserves one synchronous POST, freezes all fields, validates success and navigates explicitly", async () => {
  let finish!: (value: Vehicle) => void;
  service.create.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  render(<Page />);
  fill();
  act(() => {
    save();
    save();
  });
  expect(service.create).toHaveBeenCalledTimes(1);
  expect(screen.getByLabelText("Modelo *")).toBeDisabled();
  expect(screen.getByRole("combobox")).toBeDisabled();
  await act(async () => finish(row));
  await screen.findByText("¡Vehículo Registrado!");
  expect(toast.success).toHaveBeenCalledTimes(1);
  expect(mockRouter.push).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Volver al catálogo" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/fleet/vehicles");
  expect(service.getAll).not.toHaveBeenCalled();
});
it.each([
  new Error("private diagnostic"),
  Object.assign(new Error("private"), { status: 500 }),
  Object.assign(new Error("private"), { status: 409 }),
  { ...row, model: "Wrong" },
  { ...row, edit_revision: "bad" },
  null,
])(
  "retains an uncertain creation across closing/reopening without retransmission or automatic reads %#",
  async (value) => {
    if (value instanceof Error) service.create.mockRejectedValueOnce(value);
    else service.create.mockResolvedValueOnce(value as Vehicle);
    render(<Page />);
    fill();
    save();
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Revisar resultado del registro");
    expect(dialog).not.toHaveTextContent("private");
    expect(dialog).toHaveTextContent("Encontrarla no confirma");
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(
      screen.getByRole("button", { name: "Guardar Vehículo" }),
    ).toBeDisabled();
    save();
    expect(service.create).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Revisar resultado" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("TEST-196");
    expect(toast.success).not.toHaveBeenCalled();
    expect(service.getAll).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Ir al catálogo" }));
    expect(mockRouter.push).toHaveBeenCalledWith("/manager/fleet/vehicles");
  },
);
it.each([400, 422, 409])(
  "permits correcting only a known rejection %s while retaining the draft",
  async (status) => {
    service.create.mockRejectedValueOnce(
      Object.assign(new Error("private"), {
        status,
        ...(status === 409 ? { code: "VEHICLE_PLATE_CONFLICT" } : {}),
      }),
    );
    render(<Page />);
    fill();
    save();
    await screen.findByRole("dialog");
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(screen.getByDisplayValue("TEST-196")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Guardar Vehículo" }),
    ).toBeEnabled();
    fireEvent.change(screen.getByLabelText("Placa / Patente *"), {
      target: { value: "FREE-196" },
    });
    service.create.mockResolvedValueOnce({ ...row, plate: "FREE-196" });
    save();
    await screen.findByText("¡Vehículo Registrado!");
    expect(service.create).toHaveBeenCalledTimes(2);
  },
);
it.each([401, 403])(
  "retires private draft after access rejection %s",
  async (status) => {
    service.create.mockRejectedValueOnce(
      Object.assign(new Error("private"), { status }),
    );
    render(<Page />);
    fill();
    save();
    await screen.findByText("El acceso al registro de vehículos fue retirado.");
    expect(screen.queryByDisplayValue("TEST-196")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Guardar Vehículo" }),
    ).not.toBeInTheDocument();
    expect(toast.success).not.toHaveBeenCalled();
  },
);
it.each(["OPERADOR", "RIDER", "CLIENTE"])(
  "prevents creation by unauthorized role %s",
  (role) => {
    mockRole = role;
    render(<Page />);
    expect(
      screen.queryByRole("button", { name: "Guardar Vehículo" }),
    ).not.toBeInTheDocument();
    expect(mockRouter.replace).toHaveBeenCalledWith("/login");
    expect(service.create).not.toHaveBeenCalled();
  },
);
it("prevents creation without authentication", () => {
  mockAuthenticated = false;
  render(<Page />);
  expect(screen.queryByLabelText("Modelo *")).not.toBeInTheDocument();
  expect(service.create).not.toHaveBeenCalled();
});
it.each(["credentials", "account", "role", "unmount"])(
  "discards late success and old draft after %s changes",
  async (change) => {
    let finish!: (value: Vehicle) => void;
    service.create.mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve;
      }),
    );
    const view = render(<Page />);
    fill();
    save();
    if (change === "credentials")
      act(() =>
        storeTokens({
          access_token: "second196",
          refresh_token: "second-refresh196",
        }),
      );
    else if (change === "account") {
      mockUser = "22222222-2222-4222-8222-222222222222";
      view.rerender(<Page />);
    } else if (change === "role") {
      mockRole = "OPERADOR";
      view.rerender(<Page />);
    } else view.unmount();
    await act(async () => finish(row));
    expect(toast.success).not.toHaveBeenCalled();
    expect(mockRouter.push).not.toHaveBeenCalled();
    expect(screen.queryByDisplayValue("TEST-196")).not.toBeInTheDocument();
    expect(screen.queryByText("¡Vehículo Registrado!")).not.toBeInTheDocument();
  },
);
it("shows local validation in the central dialog without POST", async () => {
  render(<Page />);
  save();
  expect(await screen.findByRole("dialog")).toHaveTextContent(
    "La placa es requerida",
  );
  expect(service.create).not.toHaveBeenCalled();
});

it("shows the normalized submitted plate for manual review after uncertain creation", async () => {
  service.create.mockRejectedValueOnce(
    new Error("private transport diagnostic"),
  );
  render(<Page />);
  fill();
  fireEvent.change(screen.getByLabelText("Placa / Patente *"), {
    target: { value: " te st-196 " },
  });
  expect(screen.getByLabelText("Placa / Patente *")).toHaveValue("TEST-196");
  save();
  expect(await screen.findByRole("dialog")).toHaveTextContent("TEST-196");
  expect(service.create).toHaveBeenCalledWith(
    expect.objectContaining({ plate: "TEST-196" }),
  );
  expect(toast.success).not.toHaveBeenCalled();
});
