import "@testing-library/jest-dom";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import Page from "@/app/(dashboard)/manager/fleet/vehicles/page";
import { vehicleService, type Vehicle } from "@/services/vehicle.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
jest.mock("@/stores/authStore", () => ({ useAuthStore: () => ({ isAuthenticated: true, user: { id: "11111111-1111-4111-8111-111111111111", role: "GERENTE" } }) }));
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn() }),
}));
jest.mock("@/services/vehicle.service", () => ({
  vehicleService: {
    getAll: jest.fn(),
    deactivate: jest.fn(),
    getById: jest.fn(),
  },
}));
jest.mock("@/lib/feedback", () => ({
  toast: { success: jest.fn(), error: jest.fn() },
}));
jest.mock("@/components/ui/dropdown-menu", () => ({
  DropdownMenu: ({ children }: any) => <div>{children}</div>,
  DropdownMenuTrigger: ({ children }: any) => <>{children}</>,
  DropdownMenuContent: ({ children }: any) => <div>{children}</div>,
  DropdownMenuItem: ({ children, onClick, disabled }: any) => (
    <button onClick={onClick} disabled={disabled}>
      {children}
    </button>
  ),
  DropdownMenuSeparator: () => null,
}));
const service = jest.mocked(vehicleService);
const row = {
  id: "123e4567-e89b-42d3-a456-426614174000",
  type: "MOTO",
  year: 2026,
  color: "Azul",
  plate: "TEST-193",
  model: "Modelo",
  status: "ACTIVO",
  created_at: "2026-01-01",
  edit_revision: "a".repeat(64),
} as Vehicle;
beforeEach(() => {
  jest.clearAllMocks();
  clearStoredTokens();
  storeTokens({ access_token: "fleet193", refresh_token: "refresh193" });
  service.getAll.mockResolvedValue([row]);
});
afterEach(() => clearStoredTokens());
it("keeps an uncertain command blocked after closing, refreshing an active catalog and reopening", async () => {
  service.deactivate.mockRejectedValue(new Error("lost acknowledgement"));
  render(<Page />);
  fireEvent.click(await screen.findByRole("button", { name: /Dar de baja/i }));
  fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Volver al catálogo" }),
    ).toBeEnabled(),
  );
  fireEvent.click(screen.getByRole("button", { name: "Volver al catálogo" }));
  await waitFor(() => expect(service.getAll).toHaveBeenCalledTimes(2));
  fireEvent.click(screen.getByRole("button", { name: /Dar de baja/i }));
  expect(
    screen.getByRole("button", { name: "Consultar estado actual" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Sí, dar de baja" }),
  ).not.toBeInTheDocument();
  expect(service.deactivate).toHaveBeenCalledTimes(1);
});
it("refreshes the inventory only after a matching BAJA acknowledgement", async () => {
  const ack = {
    ...row,
    status: "BAJA",
    edit_revision: "b".repeat(64),
  } as Vehicle;
  service.getAll.mockResolvedValueOnce([row]).mockResolvedValue([ack]);
  service.deactivate.mockResolvedValue(ack);
  render(<Page />);
  fireEvent.click(await screen.findByRole("button", { name: /Dar de baja/i }));
  fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  await waitFor(() => expect(service.getAll).toHaveBeenCalledTimes(2));
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  expect(
    await screen.findByRole("button", { name: /Ya dado de baja/i }),
  ).toBeDisabled();
  expect(service.deactivate).toHaveBeenCalledTimes(1);
});

it("does not repeat an acknowledged command when catalog refresh fails and old active rows remain", async () => {
  service.getAll
    .mockResolvedValueOnce([row])
    .mockRejectedValue(new Error("catalog unavailable"));
  service.deactivate.mockResolvedValue({
    ...row,
    status: "BAJA",
    edit_revision: "b".repeat(64),
  });
  render(<Page />);
  fireEvent.click(await screen.findByRole("button", { name: /Dar de baja/i }));
  fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  await screen.findByText("catalog unavailable");
  fireEvent.click(screen.getByRole("button", { name: /Dar de baja/i }));
  expect(
    screen.getByRole("button", { name: "Consultar estado actual" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Sí, dar de baja" }),
  ).not.toBeInTheDocument();
  expect(service.deactivate).toHaveBeenCalledTimes(1);
});
