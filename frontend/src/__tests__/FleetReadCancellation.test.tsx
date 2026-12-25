import React from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { RiderDirectorySnapshot } from "@/components/riders/RiderDirectorySnapshot";
import { VehicleInventorySnapshot } from "@/components/vehicles/VehicleInventorySnapshot";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { useAuthStore } from "@/stores/authStore";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { downloadLocalEvidence } from "@/lib/local-evidence-export";
import { fetchRiderDirectory } from "@/services/rider-directory.service";
import { fetchInventory } from "@/services/vehicle-inventory-snapshot.service";
import { FLEET_READ_TIMEOUT_MS } from "@/hooks/useCancellableFleetRead";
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
jest.mock("@/lib/local-evidence-export", () => ({
  downloadLocalEvidence: jest.fn(),
}));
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
  jest.mocked(downloadLocalEvidence).mockReset();
});
afterEach(() => {
  cleanup();
  clearStoredTokens();
  jest.useRealTimers();
});
const click = async (name: string) => {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name }));
  });
};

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
        <ManagerPageBoundary scope="cancellation">
          <Component />
        </ManagerPageBoundary>,
      );
    it("cancels pending reads, clears exports and enables an explicit retry", async () => {
      const pending = deferred<any>();
      jest.mocked(service).mockReturnValueOnce(pending.promise);
      mount();
      await click(query);
      const signal = jest.mocked(service).mock.calls[0][2]!;
      expect(screen.getByLabelText(field)).toBeDisabled();
      await click("Cancelar consulta");
      expect(signal.aborted).toBe(true);
      expect(screen.getByRole("button", { name: query })).toBeEnabled();
      expect(screen.getByLabelText(field)).toBeEnabled();
      expect(service).toHaveBeenCalledTimes(1);
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Descargar resumen JSON" }),
      ).not.toBeInTheDocument();
      await click(query);
      expect(screen.getByTestId(total)).toHaveTextContent(
        String(fixture.counts.total),
      );
      expect(service).toHaveBeenCalledTimes(2);
    });
    it("ignores an old success without unlocking a newer request", async () => {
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
        old.resolve(fixture);
        await old.promise;
      });
      expect(screen.queryByTestId(total)).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: query })).toBeDisabled();
      expect(
        screen.getByRole("button", { name: "Cancelar consulta" }),
      ).toBeEnabled();
      await act(async () => {
        current.resolve(fixture);
        await current.promise;
      });
      expect(screen.getByTestId(total)).toBeVisible();
    });
    it("ignores a late rejection without showing a false modal or unlocking the retry", async () => {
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
        old.reject(Error("private old failure"));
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
    it("a deadline clears the pending state, reports centrally and allows retry without automatic HTTP", async () => {
      jest.useFakeTimers();
      const old = deferred<any>();
      jest.mocked(service).mockReturnValueOnce(old.promise);
      mount();
      await click(query);
      act(() => jest.advanceTimersByTime(FLEET_READ_TIMEOUT_MS));
      expect(screen.getByRole("dialog")).toHaveTextContent("30 segundos");
      expect(jest.mocked(service).mock.calls[0][2]!.aborted).toBe(true);
      expect(service).toHaveBeenCalledTimes(1);
      await click("Entendido");
      await click(query);
      await act(async () => {
        old.resolve(fixture);
        await old.promise;
      });
      expect(screen.getByTestId(total)).toBeVisible();
      expect(service).toHaveBeenCalledTimes(2);
    });
    it("unmount aborts transport and rejects a late response", async () => {
      const pending = deferred<any>();
      jest.mocked(service).mockReturnValueOnce(pending.promise);
      const ui = mount();
      await click(query);
      const signal = jest.mocked(service).mock.calls[0][2]!;
      ui.unmount();
      expect(signal.aborted).toBe(true);
      await act(async () => {
        pending.resolve(fixture);
        await pending.promise;
      });
      expect(downloadLocalEvidence).not.toHaveBeenCalled();
    });
    it("credential withdrawal aborts the read and suppresses a later deadline", async () => {
      jest.useFakeTimers();
      const pending = deferred<any>();
      jest.mocked(service).mockReturnValueOnce(pending.promise);
      mount();
      await click(query);
      const signal = jest.mocked(service).mock.calls[0][2]!;
      act(() => clearStoredTokens());
      expect(signal.aborted).toBe(true);
      act(() => jest.advanceTimersByTime(FLEET_READ_TIMEOUT_MS));
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(screen.queryByTestId(total)).not.toBeInTheDocument();
    });
    it("two synchronous lookup clicks issue only one request", () => {
      const pending = deferred<any>();
      jest.mocked(service).mockReturnValueOnce(pending.promise);
      mount();
      const button = screen.getByRole("button", { name: query });
      act(() => {
        fireEvent.click(button);
        fireEvent.click(button);
      });
      expect(service).toHaveBeenCalledTimes(1);
    });
  });
