import React from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { RiderDirectorySnapshot } from "@/components/riders/RiderDirectorySnapshot";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { useAuthStore } from "@/stores/authStore";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { downloadLocalEvidence } from "@/lib/local-evidence-export";
import { fetchRiderDirectory } from "@/services/rider-directory.service";
import { credentials, profile, deferred } from "../../test-utils/realtime";
jest.mock("@/services/rider-directory.service", () => ({
  fetchRiderDirectory: jest.fn(),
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
const click = async (name: string) => {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name }));
  });
};
const mount = () =>
  render(
    <ManagerPageBoundary scope="inventory-test">
      <RiderDirectorySnapshot />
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
  jest.mocked(fetchRiderDirectory).mockReset().mockResolvedValue(page);
  jest.mocked(downloadLocalEvidence).mockReset();
});
afterEach(() => {
  cleanup();
  clearStoredTokens();
});
it("requires explicit lookup and displays global totals separately", async () => {
  mount();
  expect(fetchRiderDirectory).not.toHaveBeenCalled();
  await click("Consultar directorio completo");
  expect(screen.getByTestId("directory-count-total")).toHaveTextContent("51");
  expect(
    screen.getByText(
      "0 filas en esta página · 51 repartidores en toda la selección.",
    ),
  ).toBeVisible();
});
it("filter changes remove rows and export controls until another query", async () => {
  mount();
  await click("Consultar directorio completo");
  fireEvent.change(screen.getByLabelText("Buscar por nombre"), {
    target: { value: "test" },
  });
  expect(screen.queryByTestId("directory-count-total")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Descargar resumen JSON" }),
  ).not.toBeInTheDocument();
  expect(fetchRiderDirectory).toHaveBeenCalledTimes(1);
});
it("GET errors appear in a central modal and clear old results", async () => {
  mount();
  await click("Consultar directorio completo");
  jest
    .mocked(fetchRiderDirectory)
    .mockRejectedValueOnce(Error("private server detail"));
  await click("Consultar directorio completo");
  expect(screen.getByRole("dialog")).toHaveTextContent(
    "Revisar consulta de directorio",
  );
  expect(screen.queryByText("private server detail")).not.toBeInTheDocument();
  expect(screen.queryByTestId("directory-count-total")).not.toBeInTheDocument();
});
it("summary export performs no HTTP and retains no row identities", async () => {
  mount();
  await click("Consultar directorio completo");
  await click("Descargar resumen JSON");
  expect(fetchRiderDirectory).toHaveBeenCalledTimes(1);
  const call = jest.mocked(downloadLocalEvidence).mock.calls[0];
  expect(JSON.parse(call[0])).toMatchObject({
    counts: { total: 51 },
    identities_included: false,
  });
  expect(() => call[3]()).not.toThrow();
});
it("download failure leaves results available for review", async () => {
  mount();
  await click("Consultar directorio completo");
  jest.mocked(downloadLocalEvidence).mockImplementationOnce(() => {
    throw Error();
  });
  await click("Descargar resumen CSV");
  expect(screen.getByRole("dialog")).toBeVisible();
  await click("Entendido");
  expect(screen.getByTestId("directory-count-total")).toHaveTextContent("51");
});
it("late data is hidden when credentials are withdrawn", async () => {
  const d = deferred<any>();
  jest.mocked(fetchRiderDirectory).mockReturnValueOnce(d.promise);
  mount();
  await click("Consultar directorio completo");
  await act(async () => {
    clearStoredTokens();
    d.resolve(page);
    await d.promise;
  });
  expect(screen.queryByTestId("directory-count-total")).not.toBeInTheDocument();
});

it("shows unknown flags as missing data rather than inactive or disconnected", async () => {
  jest
    .mocked(fetchRiderDirectory)
    .mockResolvedValueOnce({
      ...page,
      items: [
        {
          id: "33333333-3333-4333-8333-333333333333",
          full_name: "",
          status: null,
          is_online: null,
          account_active: null,
          order_linked: false,
          company_linked: false,
          undated: true,
        },
      ],
    });
  mount();
  await click("Consultar directorio completo");
  expect(screen.getByText("Sin nombre registrado")).toBeVisible();
  expect(screen.getByText("Estado: Sin dato")).toBeVisible();
  expect(screen.getByText("Conexión: Sin dato")).toBeVisible();
  expect(
    screen.getByTestId("directory-count-status_unknown"),
  ).toHaveTextContent("1");
});
