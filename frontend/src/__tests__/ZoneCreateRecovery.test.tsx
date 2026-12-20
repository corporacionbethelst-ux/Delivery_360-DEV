import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { useState } from "react";
import {
  ZoneCreateDialog,
  type ZoneCreatePhase,
} from "@/components/zones/ZoneCreateDialog";
import { zoneService } from "@/services/zone.service";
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
jest.mock("@/services/zone.service", () => ({
  zoneService: { create: jest.fn() },
}));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn() } }));
const create = jest.mocked(zoneService.create),
  refresh = jest.fn<Promise<boolean>, []>();
const row = {
  id: "123e4567-e89b-42d3-a456-426614174000",
  name: "Nueva",
  code: "AB CD",
  estimated_time_min: 45,
  is_priority: false,
  is_active: true,
  color_hex: "#6b7280",
};
function Shell() {
  const [open, setOpen] = useState(true),
    [phase, setPhase] = useState<ZoneCreatePhase>("editing");
  return (
    <>
      <button onClick={() => setOpen(true)}>Abrir {phase}</button>
      <ZoneCreateDialog
        open={open}
        onOpenChange={setOpen}
        onPhaseChange={setPhase}
        onRefresh={refresh}
      />
    </>
  );
}
function fill() {
  fireEvent.change(screen.getByLabelText("Nombre *"), {
    target: { value: " Nueva " },
  });
  fireEvent.change(screen.getByLabelText("Código *"), {
    target: { value: " ab cd " },
  });
  fireEvent.change(screen.getByLabelText("Tiempo estimado (minutos)"), {
    target: { value: "45" },
  });
}
const save = () =>
  fireEvent.click(screen.getByRole("button", { name: "Crear Zona" }));
beforeEach(() => {
  jest.clearAllMocks();
  mockRole = "GERENTE";
  mockUser = "11111111-1111-4111-8111-111111111111";
  mockAuthenticated = true;
  clearStoredTokens();
  storeTokens({ access_token: "zone197", refresh_token: "refresh197" });
  create.mockResolvedValue(row as never);
  refresh.mockResolvedValue(true);
});
afterEach(() => clearStoredTokens());
it("reserves one synchronous POST, freezes the whole draft, validates the response and keeps navigation explicit", async () => {
  let finish!: (value: unknown) => void;
  create.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve as never;
    }),
  );
  render(<Shell />);
  fill();
  const button = screen.getByRole("button", { name: "Crear Zona" });
  act(() => {
    button.click();
    button.click();
  });
  expect(create).toHaveBeenCalledTimes(1);
  expect(create).toHaveBeenCalledWith({
    name: "Nueva",
    code: "AB CD",
    estimated_time_min: 45,
    is_priority: false,
    is_active: true,
    color_hex: "#6b7280",
  });
  expect(screen.getByLabelText("Nombre *")).toBeDisabled();
  expect(screen.getByLabelText("Zona Prioritaria")).toBeDisabled();
  expect(screen.getByRole("button", { name: "Color Violeta" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Cancelar" })).toBeDisabled();
  await act(async () => finish(row));
  expect(
    await screen.findByRole("heading", { name: "Zona registrada" }),
  ).toBeInTheDocument();
  expect(refresh).not.toHaveBeenCalled();
  expect(mockRouter.push).not.toHaveBeenCalled();
  expect(toast.success).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", { name: "Ver ficha de la zona" }));
  expect(mockRouter.push).toHaveBeenCalledWith(
    "/manager/fleet/zones/" + row.id,
  );
});
it.each([
  new Error("private diagnostic"),
  Object.assign(new Error("private"), { status: 500 }),
  Object.assign(new Error("private"), { status: 409 }),
  {},
  { ...row, id: "other" },
  { ...row, code: "OTHER" },
  { ...row, estimated_time_min: 60 },
])(
  "keeps an uncertain result fenced across closing and reopening and displays exactly the submitted code %#",
  async (value) => {
    if (value instanceof Error) create.mockRejectedValueOnce(value);
    else create.mockResolvedValueOnce(value as never);
    render(<Shell />);
    fill();
    save();
    const dialog = await screen.findByRole("dialog");
    await screen.findByRole("heading", {
      name: "Revisar resultado del registro",
    });
    expect(dialog).toHaveTextContent("AB CD");
    expect(dialog).not.toHaveTextContent("private");
    expect(dialog).toHaveTextContent(
      "no encontrarlo en una consulta tampoco prueba",
    );
    expect(refresh).not.toHaveBeenCalled();
    expect(toast.success).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Abrir uncertain" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(
      "No se repetirá el registro",
    );
    expect(
      screen.queryByRole("button", { name: "Crear Zona" }),
    ).not.toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Revisar catálogo manualmente" }),
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(create).toHaveBeenCalledTimes(1);
    expect(refresh).not.toHaveBeenCalled();
    expect(mockRouter.push).not.toHaveBeenCalled();
  },
);
it.each([400, 422])(
  "allows explicit correction after a known validation rejection %s without remote diagnostics",
  async (status) => {
    create.mockRejectedValueOnce(
      Object.assign(new Error("private rejection"), { status }),
    );
    render(<Shell />);
    fill();
    save();
    await screen.findByText(/El código puede estar registrado/);
    expect(screen.getByRole("dialog")).not.toHaveTextContent("private");
    expect(screen.getByLabelText("Código *")).toHaveValue("AB CD");
    expect(screen.getByRole("button", { name: "Crear Zona" })).toBeEnabled();
    fireEvent.change(screen.getByLabelText("Código *"), {
      target: { value: "OTRA" },
    });
    create.mockResolvedValueOnce({ ...row, code: "OTRA" } as never);
    save();
    await screen.findByRole("heading", { name: "Zona registrada" });
    expect(create).toHaveBeenCalledTimes(2);
  },
);
it.each([401, 403])(
  "retires the private draft after access rejection %s",
  async (status) => {
    create.mockRejectedValueOnce(
      Object.assign(new Error("private"), { status }),
    );
    render(<Shell />);
    fill();
    save();
    await screen.findByRole("heading", { name: "Revisar acceso" });
    expect(screen.queryByLabelText("Nombre *")).not.toBeInTheDocument();
    expect(screen.getByRole("dialog")).not.toHaveTextContent("AB CD");
    expect(
      screen.queryByRole("button", { name: "Crear Zona" }),
    ).not.toBeInTheDocument();
    expect(toast.success).not.toHaveBeenCalled();
  },
);
it.each([false, new Error("private catalog failure")])(
  "preserves a confirmed creation when its separate catalog refresh fails %#",
  async (value) => {
    if (value instanceof Error) refresh.mockRejectedValueOnce(value);
    else refresh.mockResolvedValueOnce(value);
    render(<Shell />);
    fill();
    save();
    await screen.findByRole("heading", { name: "Zona registrada" });
    expect(refresh).not.toHaveBeenCalled();
    fireEvent.click(
      screen.getByRole("button", { name: "Actualizar catálogo" }),
    );
    await screen.findByText(/El registro continúa confirmado/);
    expect(create).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("heading", { name: "Zona registrada" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("dialog")).not.toHaveTextContent("private");
    expect(
      screen.queryByRole("button", { name: "Crear Zona" }),
    ).not.toBeInTheDocument();
    expect(toast.success).toHaveBeenCalledTimes(1);
  },
);
it("allows a distinct new creation only after the explicit confirmed reset clears the old draft", async () => {
  render(<Shell />);
  fill();
  save();
  await screen.findByRole("heading", { name: "Zona registrada" });
  fireEvent.click(screen.getByRole("button", { name: "Preparar otra zona" }));
  expect(screen.getByLabelText("Nombre *")).toHaveValue("");
  expect(screen.getByLabelText("Código *")).toHaveValue("");
  expect(screen.getByLabelText("Tiempo estimado (minutos)")).toHaveValue(30);
  fill();
  fireEvent.change(screen.getByLabelText("Código *"), {
    target: { value: "NUEVA2" },
  });
  create.mockResolvedValueOnce({
    ...row,
    code: "NUEVA2",
    id: "123e4567-e89b-42d3-a456-426614174001",
  } as never);
  save();
  await screen.findByRole("heading", { name: "Zona registrada" });
  expect(create).toHaveBeenCalledTimes(2);
});
it.each(["credentials", "account", "role", "unmount"])(
  "drops late success and the old draft after %s changes",
  async (change) => {
    let finish!: (value: unknown) => void;
    create.mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve as never;
      }),
    );
    const view = render(<Shell />);
    fill();
    save();
    if (change === "credentials")
      act(() =>
        storeTokens({
          access_token: "other197",
          refresh_token: "other-refresh197",
        }),
      );
    else if (change === "account") {
      mockUser = "22222222-2222-4222-8222-222222222222";
      view.rerender(<Shell />);
    } else if (change === "role") {
      mockRole = "OPERADOR";
      view.rerender(<Shell />);
    } else view.unmount();
    await act(async () => finish(row));
    expect(toast.success).not.toHaveBeenCalled();
    expect(screen.queryByDisplayValue("AB CD")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Zona registrada" }),
    ).not.toBeInTheDocument();
    expect(mockRouter.push).not.toHaveBeenCalled();
  },
);
it.each(["OPERADOR", "REPARTIDOR", "CLIENTE", "AUDITOR"])(
  "does not expose creation to role %s",
  (role) => {
    mockRole = role;
    render(<Shell />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(create).not.toHaveBeenCalled();
  },
);
it("does not expose creation without authentication", () => {
  mockAuthenticated = false;
  render(<Shell />);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(create).not.toHaveBeenCalled();
});
it("validates locally within the central dialog without posting", async () => {
  render(<Shell />);
  save();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "El nombre y el código son obligatorios.",
  );
  expect(create).not.toHaveBeenCalled();
});
it("does not reset a pending command when the parent's notification callback changes", async () => {
  let finish!: (value: unknown) => void;
  create.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve as never;
    }),
  );
  const first = jest.fn(),
    second = jest.fn(),
    view = render(
      <ZoneCreateDialog
        open
        onOpenChange={jest.fn()}
        onPhaseChange={first}
        onRefresh={refresh}
      />,
    );
  fill();
  save();
  view.rerender(
    <ZoneCreateDialog
      open
      onOpenChange={jest.fn()}
      onPhaseChange={second}
      onRefresh={refresh}
    />,
  );
  expect(screen.getByLabelText("Nombre *")).toBeDisabled();
  expect(second).not.toHaveBeenCalledWith("editing");
  await act(async () => finish(row));
  await screen.findByRole("heading", { name: "Zona registrada" });
  expect(second).toHaveBeenCalledWith("confirmed");
  expect(create).toHaveBeenCalledTimes(1);
});
