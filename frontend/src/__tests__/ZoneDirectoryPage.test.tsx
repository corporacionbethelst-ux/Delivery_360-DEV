import React from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { ZoneDirectorySnapshot } from "@/components/zones/ZoneDirectorySnapshot";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { useAuthStore } from "@/stores/authStore";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { fetchZoneDirectory } from "@/services/zone-directory.service";
import { credentials, profile, deferred } from "../../test-utils/realtime";
jest.mock("@/services/zone-directory.service", () => ({
  fetchZoneDirectory: jest.fn(),
}));
jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace: jest.fn() }),
}));
jest.mock("@/lib/feedback", () => ({ toast: { info: jest.fn() } }));
const page: any = {
  version: 1,
  metric_scope: "direct_zone_id",
  snapshot_scope: "single_statement_per_page",
  generated_at: "2026-12-25T00:00:00Z",
  filters: { active: null, priority: null, search_applied: false },
  counts: { total: 51, active: 50, inactive: 1, priority: 0, with_center: 0 },
  limit: 50,
  offset: 0,
  items: [],
  has_more: true,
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
  jest.mocked(fetchZoneDirectory).mockReset().mockResolvedValue(page);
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
function view() {
  return render(
    <ManagerPageBoundary scope="zone-test">
      <ZoneDirectorySnapshot />
    </ManagerPageBoundary>,
  );
}
it("never reads automatically and advances only with explicit pagination", async () => {
  view();
  expect(fetchZoneDirectory).not.toHaveBeenCalled();
  await click("Consultar directorio completo");
  expect(screen.getByTestId("zone-count-total")).toHaveTextContent("51");
  await click("Página siguiente");
  expect(jest.mocked(fetchZoneDirectory).mock.calls[1][1]).toBe(50);
});
it("filter changes retire the previous totals and private exports", async () => {
  view();
  await click("Consultar directorio completo");
  fireEvent.change(screen.getByLabelText("Buscar nombre o código"), {
    target: { value: "PRIVATE" },
  });
  expect(screen.queryByTestId("zone-count-total")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Descargar resumen JSON" }),
  ).not.toBeInTheDocument();
  expect(fetchZoneDirectory).toHaveBeenCalledTimes(1);
  await click("Consultar directorio completo");
  expect(jest.mocked(fetchZoneDirectory).mock.calls[1][0].search).toBe(
    "PRIVATE",
  );
  expect(jest.mocked(fetchZoneDirectory).mock.calls[1][1]).toBe(0);
});
it.each([401, 403, 422, 503])(
  "uses a private central error and explicit retry after status%s",
  async (status) => {
    jest.mocked(fetchZoneDirectory).mockRejectedValueOnce({
      response: { status, data: { detail: "PRIVATE DATABASE" } },
    });
    view();
    await click("Consultar directorio completo");
    expect(screen.getByRole("dialog")).toHaveTextContent(
      "Revisar consulta de zonas",
    );
    expect(document.body).not.toHaveTextContent("PRIVATE DATABASE");
    expect(
      screen.queryByRole("button", { name: "Descargar resumen JSON" }),
    ).not.toBeInTheDocument();
    await click("Entendido");
    expect(fetchZoneDirectory).toHaveBeenCalledTimes(1);
    await click("Consultar directorio completo");
    expect(fetchZoneDirectory).toHaveBeenCalledTimes(2);
  },
);
it("a cancelled late read cannot replace or finish a newer pending read", async () => {
  const old = deferred<any>(),
    current = deferred<any>();
  jest
    .mocked(fetchZoneDirectory)
    .mockReturnValueOnce(old.promise)
    .mockReturnValueOnce(current.promise);
  view();
  await click("Consultar directorio completo");
  const signal = jest.mocked(fetchZoneDirectory).mock.calls[0][2]!;
  await click("Cancelar consulta");
  expect(signal.aborted).toBe(true);
  await click("Consultar directorio completo");
  await act(async () =>
    old.resolve({ ...page, counts: { ...page.counts, total: 999 } }),
  );
  expect(screen.queryByTestId("zone-count-total")).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Cancelar consulta" }),
  ).toBeEnabled();
  await act(async () => current.resolve(page));
  expect(screen.getByTestId("zone-count-total")).toHaveTextContent("51");
});
it("times out once without retrying and discards a late result", async () => {
  jest.useFakeTimers();
  const pending = deferred<any>();
  jest.mocked(fetchZoneDirectory).mockReturnValueOnce(pending.promise);
  view();
  await click("Consultar directorio completo");
  await act(async () => jest.advanceTimersByTime(30000));
  expect(screen.getByRole("dialog")).toHaveTextContent("30 segundos");
  expect(fetchZoneDirectory).toHaveBeenCalledTimes(1);
  await act(async () => pending.resolve(page));
  expect(screen.queryByTestId("zone-count-total")).not.toBeInTheDocument();
});
it("withdrawn credentials remove private results and exports", async () => {
  view();
  await click("Consultar directorio completo");
  await act(async () => clearStoredTokens());
  expect(screen.queryByTestId("zone-count-total")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Descargar resumen JSON" }),
  ).not.toBeInTheDocument();
});
it("unmount aborts the current read", async () => {
  const pending = deferred<any>();
  jest.mocked(fetchZoneDirectory).mockReturnValueOnce(pending.promise);
  const ui = view();
  await click("Consultar directorio completo");
  const signal = jest.mocked(fetchZoneDirectory).mock.calls[0][2]!;
  ui.unmount();
  expect(signal.aborted).toBe(true);
  await act(async () => pending.resolve(page));
});
