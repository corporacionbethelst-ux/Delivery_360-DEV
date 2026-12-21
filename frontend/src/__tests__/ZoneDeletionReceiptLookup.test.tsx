import { act, fireEvent, render, screen } from "@testing-library/react";
import { ZoneDeletionReceiptLookup } from "@/components/zones/ZoneDeletionReceiptLookup";
import { zoneService } from "@/services/zone.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
const actor = "11111111-1111-4111-8111-111111111111",
  zone = "123e4567-e89b-42d3-a456-426614174000",
  key = "11111111-1111-4111-8111-111111111120";
let mockRole = "GERENTE",
  mockActor = actor,
  mockAuthenticated = true;
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({
    isAuthenticated: mockAuthenticated,
    user: { id: mockActor, role: mockRole },
  }),
}));
jest.mock("@/services/zone.service", () => ({
  zoneService: {
    getDeletionReceipt: jest.fn(),
    deleteWithReceipt: jest.fn(),
    delete: jest.fn(),
  },
}));
const receipt = () => ({
  version: 1,
  actor_id: actor,
  request_key: key,
  zone_id: zone,
  metadata_revision: "a".repeat(64),
  created_at: "2026-12-21T00:00:00Z",
  result: {
    id: zone,
    message: "Zona eliminada exitosamente",
    metadata_revision: "a".repeat(64),
  },
});
const service = jest.mocked(zoneService);
beforeEach(() => {
  jest.resetAllMocks();
  clearStoredTokens();
  storeTokens({ access_token: "synthetic202", refresh_token: "refresh202" });
  mockRole = "GERENTE";
  mockActor = actor;
  mockAuthenticated = true;
  service.getDeletionReceipt.mockResolvedValue(receipt() as never);
});
afterEach(() => clearStoredTokens());
function open() {
  fireEvent.click(
    screen.getByRole("button", {
      name: "Consultar comprobante de eliminación",
    }),
  );
}
function query(value = key) {
  fireEvent.change(screen.getByLabelText("Clave a consultar"), {
    target: { value },
  });
  fireEvent.click(screen.getByRole("button", { name: "Buscar comprobante" }));
}
it("opens without fetching and reads only after explicit key submission", async () => {
  render(<ZoneDeletionReceiptLookup />);
  open();
  expect(service.getDeletionReceipt).not.toHaveBeenCalled();
  query();
  const result = await screen.findByRole("status", {
    name: "Comprobante de eliminación verificado",
  });
  expect(result).toHaveTextContent(zone);
  expect(result).toHaveTextContent("20/12/26");
  expect(service.getDeletionReceipt).toHaveBeenCalledWith(key, actor);
  expect(service.deleteWithReceipt).not.toHaveBeenCalled();
  expect(service.delete).not.toHaveBeenCalled();
});
it.each(["", "not-a-key", key + "suffix"])(
  "rejects a complete invalid key %s before HTTP",
  (value) => {
    render(<ZoneDeletionReceiptLookup />);
    open();
    query(value);
    expect(screen.getByRole("alert")).toHaveTextContent("clave UUID completa");
    expect(service.getDeletionReceipt).not.toHaveBeenCalled();
  },
);
it.each([404, 401, 403, 500])(
  "shows a private bounded message for lookup HTTP %s",
  async (status) => {
    service.getDeletionReceipt.mockRejectedValueOnce({
      status,
      message: "private diagnostic",
    });
    render(<ZoneDeletionReceiptLookup />);
    open();
    query();
    const alert = await screen.findByRole("alert");
    expect(alert).not.toHaveTextContent("private diagnostic");
    expect(
      screen.queryByText("Eliminación confirmada por comprobante"),
    ).not.toBeInTheDocument();
    if (status === 404) expect(alert).toHaveTextContent("no demuestra");
    expect(service.getDeletionReceipt).toHaveBeenCalledTimes(1);
    expect(service.deleteWithReceipt).not.toHaveBeenCalled();
  },
);
it.each([
  { actor_id: zone },
  { request_key: zone },
  { version: 2 },
  { created_at: "bad" },
  { result: { ...receipt().result, id: actor } },
])("rejects a contradictory read %j", async (change) => {
  service.getDeletionReceipt.mockResolvedValueOnce({
    ...receipt(),
    ...change,
  } as never);
  render(<ZoneDeletionReceiptLookup />);
  open();
  query();
  await screen.findByRole("alert");
  expect(
    screen.queryByText("Eliminación confirmada por comprobante"),
  ).not.toBeInTheDocument();
});
it("reserves one same-tick GET and discards it when closed and reopened", async () => {
  let resolve!: (value: never) => void;
  service.getDeletionReceipt.mockReturnValueOnce(
    new Promise((r) => {
      resolve = r;
    }),
  );
  render(<ZoneDeletionReceiptLookup />);
  open();
  fireEvent.change(screen.getByLabelText("Clave a consultar"), {
    target: { value: key },
  });
  const button = screen.getByRole("button", { name: "Buscar comprobante" });
  act(() => {
    button.click();
    button.click();
  });
  expect(service.getDeletionReceipt).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", { name: "Cerrar consulta" }));
  open();
  await act(async () => resolve(receipt() as never));
  expect(screen.getByLabelText("Clave a consultar")).toHaveValue("");
  expect(
    screen.queryByText("Eliminación confirmada por comprobante"),
  ).not.toBeInTheDocument();
});
it("clears a confirmed result when the input changes", async () => {
  render(<ZoneDeletionReceiptLookup />);
  open();
  query();
  await screen.findByRole("status", {
    name: "Comprobante de eliminación verificado",
  });
  fireEvent.change(screen.getByLabelText("Clave a consultar"), {
    target: { value: zone },
  });
  expect(
    screen.queryByText("Eliminación confirmada por comprobante"),
  ).not.toBeInTheDocument();
  expect(service.getDeletionReceipt).toHaveBeenCalledTimes(1);
});
it("drops a late result after another account becomes current", async () => {
  let resolve!: (value: never) => void;
  service.getDeletionReceipt.mockReturnValueOnce(
    new Promise((r) => {
      resolve = r;
    }),
  );
  const view = render(<ZoneDeletionReceiptLookup />);
  open();
  query();
  mockActor = zone;
  view.rerender(<ZoneDeletionReceiptLookup />);
  await act(async () => resolve(receipt() as never));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(service.deleteWithReceipt).not.toHaveBeenCalled();
});
it.each(["OPERADOR", "CLIENTE", "REPARTIDOR"])(
  "does not expose lookup to role %s",
  (role) => {
    mockRole = role;
    render(<ZoneDeletionReceiptLookup />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(service.getDeletionReceipt).not.toHaveBeenCalled();
  },
);
it("does not expose private lookup without a session", () => {
  mockAuthenticated = false;
  render(<ZoneDeletionReceiptLookup />);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});
