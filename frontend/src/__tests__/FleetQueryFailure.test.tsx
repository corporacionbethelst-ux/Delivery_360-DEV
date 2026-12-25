import React from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { fleetReadFailure } from "@/lib/fleet-read-failure";
import { RiderDirectorySnapshot } from "@/components/riders/RiderDirectorySnapshot";
import { VehicleInventorySnapshot } from "@/components/vehicles/VehicleInventorySnapshot";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { useAuthStore } from "@/stores/authStore";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { fetchRiderDirectory } from "@/services/rider-directory.service";
import { fetchInventory } from "@/services/vehicle-inventory-snapshot.service";
import { credentials, profile, deferred } from "../../test-utils/realtime";
jest.mock("@/services/rider-directory.service", () => ({
  fetchRiderDirectory: jest.fn(),
}));
jest.mock("@/services/vehicle-inventory-snapshot.service", () => ({
  fetchInventory: jest.fn(),
}));
jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace: jest.fn() }),
}));
jest.mock("@/lib/feedback", () => ({ toast: { info: jest.fn() } }));
const riderPage: any = {
  version: 1,
  snapshot_scope: "single_statement_per_page",
  generated_at: "2026-12-24T00:00:00Z",
  filters: {
    status: null,
    online: null,
    account_active: null,
    search_applied: false,
  },
  counts: {
    total: 51,
    active: 50,
    pending: 0,
    inactive: 0,
    busy: 0,
    suspended: 0,
    status_unknown: 1,
    online: 50,
    online_unknown: 1,
    accounts_active: 50,
    accounts_unknown: 1,
    order_linked: 1,
    company_linked: 0,
    undated: 1,
  },
  limit: 50,
  items: [],
  next_cursor: null,
};

const vehiclePage: any = {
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

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  storeTokens(credentials);
  useAuthStore.setState({
    user: { ...profile, role: "SUPERADMIN" },
    isAuthenticated: true,
    sessionRevision: 1,
  });
  jest.mocked(fetchRiderDirectory).mockReset().mockResolvedValue(riderPage);
  jest.mocked(fetchInventory).mockReset().mockResolvedValue(vehiclePage);
});
afterEach(() => {
  cleanup();
  clearStoredTokens();
});
const click = async (name: string) => {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name }));
  });
};

for (const kind of ["directorio", "inventario"] as const)
  describe(kind, () => {
    it.each([401, 403])(
      "explains denied access %s without exposing the server detail",
      (status) => {
        const text = fleetReadFailure(
          { response: { status, data: { detail: "PRIVATE token" } } },
          kind,
        );
        expect(text).toContain("Tu sesión no permite");
        expect(text).not.toContain("PRIVATE");
      },
    );
    it("explains invalid queries without echoing values", () => {
      const text = fleetReadFailure(
        { response: { status: 422, data: { detail: "PRIVATE query" } } },
        kind,
      );
      expect(text).toContain("filtros o paginación");
      expect(text).not.toContain("PRIVATE");
    });
    it.each([
      null,
      undefined,
      { status: 500, message: "PRIVATE" },
      { response: { status: "422" }, message: "PRIVATE" },
    ])(
      "retains a safe fallback for malformed and other failures %s",
      (error) => {
        expect(fleetReadFailure(error, kind)).toBe(
          `No se pudo verificar el ${kind}. Revisa la sesión y vuelve a consultar.`,
        );
      },
    );
    it("a hostile property getter cannot break error handling", () => {
      const error = Object.defineProperty({}, "response", {
        get() {
          throw Error("PRIVATE");
        },
      });
      expect(fleetReadFailure(error, kind)).not.toContain("PRIVATE");
    });
  });

for (const [kind, Component, service, fixture, query, field, total] of [
  [
    "riders",
    RiderDirectorySnapshot,
    fetchRiderDirectory,
    riderPage,
    "Consultar directorio completo",
    "Buscar por nombre",
    "directory-count-total",
  ],
  [
    "vehicles",
    VehicleInventorySnapshot,
    fetchInventory,
    vehiclePage,
    "Consultar inventario completo",
    "Buscar placa o modelo",
    "count-total",
  ],
] as const)
  describe(kind, () => {
    const mount = () =>
      render(
        <ManagerPageBoundary scope="query-failure">
          <Component />
        </ManagerPageBoundary>,
      );
    it("a422 clears old exports, reports centrally and keeps filters for an explicit retry", async () => {
      mount();
      await click(query);
      fireEvent.change(screen.getByLabelText(field), {
        target: { value: "review" },
      });
      jest
        .mocked(service)
        .mockRejectedValueOnce({
          response: { status: 422, data: { detail: "PRIVATE query" } },
        });
      await click(query);
      expect(screen.getByRole("dialog")).toHaveTextContent(
        "filtros o paginación",
      );
      expect(screen.queryByText("PRIVATE query")).not.toBeInTheDocument();
      expect(screen.queryByTestId(total)).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Descargar resumen JSON" }),
      ).not.toBeInTheDocument();
      expect(service).toHaveBeenCalledTimes(2);
      await click("Entendido");
      expect(screen.getByLabelText(field)).toHaveValue("review");
      expect(service).toHaveBeenCalledTimes(2);
      await click(query);
      expect(screen.getByTestId(total)).toBeVisible();
      expect(service).toHaveBeenCalledTimes(3);
    });
    it("a withdrawn request cannot publish a late422 over a newer read", async () => {
      const old = deferred<any>(),
        current = deferred<any>();
      jest
        .mocked(service)
        .mockReturnValueOnce(old.promise)
        .mockReturnValueOnce(current.promise);
      mount();
      await click(query);
      await click("Cancelar consulta");
      await click(query);
      await act(async () => {
        old.reject({ response: { status: 422, data: { detail: "PRIVATE" } } });
        await old.promise.catch(() => {});
      });
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: query })).toBeDisabled();
      await act(async () => {
        current.resolve(fixture);
        await current.promise;
      });
      expect(screen.getByTestId(total)).toBeVisible();
    });
  });
