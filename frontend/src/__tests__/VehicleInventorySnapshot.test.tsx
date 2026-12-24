import React from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { VehicleInventorySnapshot } from "@/components/vehicles/VehicleInventorySnapshot";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { useAuthStore } from "@/stores/authStore";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { downloadLocalEvidence } from "@/lib/local-evidence-export";
import { fetchInventory } from "@/services/vehicle-inventory-snapshot.service";
import { credentials, profile, deferred } from "../../test-utils/realtime";
jest.mock("@/services/vehicle-inventory-snapshot.service", () => ({
  fetchInventory: jest.fn(),
}));
jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace: jest.fn() }),
}));
jest.mock("@/lib/feedback", () => ({ toast: { info: jest.fn() } }));
jest.mock("@/lib/local-evidence-export", () => ({
  downloadLocalEvidence: jest.fn(),
}));
const page: any = {
  version: 1,
  snapshot_scope: "single_statement_per_page",
  generated_at: "2026-12-24T00:00:00Z",
  filters: {
    type: null,
    status: null,
    available_only: false,
    search_applied: false,
  },
  counts: {
    total: 507,
    active: 169,
    maintenance: 169,
    inactive: 169,
    available: 169,
    insurance_expired: 253,
    insurance_missing: 254,
  },
  limit: 50,
  items: [],
  next_cursor: null,
};
const click = async (name: string) => {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name }));
  });
};
const mount = () =>
  render(
    <ManagerPageBoundary scope="inventory-test">
      <VehicleInventorySnapshot />
    </ManagerPageBoundary>,
  );
beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  storeTokens(credentials);
  useAuthStore.setState({
    user: { ...profile, role: "SUPERADMIN" },
    isAuthenticated: true,
    sessionRevision: 1,
  });
  jest.mocked(fetchInventory).mockReset().mockResolvedValue(page);
  jest.mocked(downloadLocalEvidence).mockReset();
});
afterEach(() => {
  cleanup();
  clearStoredTokens();
});
it("requires explicit lookup and displays global totals separately", async () => {
  mount();
  expect(fetchInventory).not.toHaveBeenCalled();
  await click("Consultar inventario completo");
  expect(screen.getByTestId("count-total")).toHaveTextContent("507");
  expect(
    screen.getByText(
      "0 filas en esta página · 507 vehículos en toda la selección.",
    ),
  ).toBeVisible();
});
it("filter changes remove rows and export controls until another query", async () => {
  mount();
  await click("Consultar inventario completo");
  fireEvent.change(screen.getByLabelText("Buscar placa o modelo"), {
    target: { value: "test" },
  });
  expect(screen.queryByTestId("count-total")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Descargar resumen JSON" }),
  ).not.toBeInTheDocument();
  expect(fetchInventory).toHaveBeenCalledTimes(1);
});
it("GET errors appear in a central modal and clear old results", async () => {
  mount();
  await click("Consultar inventario completo");
  jest
    .mocked(fetchInventory)
    .mockRejectedValueOnce(Error("private server detail"));
  await click("Consultar inventario completo");
  expect(screen.getByRole("dialog")).toHaveTextContent(
    "Revisar consulta de inventario",
  );
  expect(screen.queryByText("private server detail")).not.toBeInTheDocument();
  expect(screen.queryByTestId("count-total")).not.toBeInTheDocument();
});
it("summary export performs no HTTP and retains no row identities", async () => {
  mount();
  await click("Consultar inventario completo");
  await click("Descargar resumen JSON");
  expect(fetchInventory).toHaveBeenCalledTimes(1);
  const call = jest.mocked(downloadLocalEvidence).mock.calls[0];
  expect(JSON.parse(call[0])).toMatchObject({
    counts: { total: 507 },
    identities_included: false,
  });
  expect(() => call[3]()).not.toThrow();
});
it("download failure leaves results available for review", async () => {
  mount();
  await click("Consultar inventario completo");
  jest.mocked(downloadLocalEvidence).mockImplementationOnce(() => {
    throw Error();
  });
  await click("Descargar resumen CSV");
  expect(screen.getByRole("dialog")).toBeVisible();
  await click("Entendido");
  expect(screen.getByTestId("count-total")).toHaveTextContent("507");
});
it("late data is hidden when credentials are withdrawn", async () => {
  const d = deferred<any>();
  jest.mocked(fetchInventory).mockReturnValueOnce(d.promise);
  mount();
  await click("Consultar inventario completo");
  await act(async () => {
    clearStoredTokens();
    d.resolve(page);
    await d.promise;
  });
  expect(screen.queryByTestId("count-total")).not.toBeInTheDocument();
});
