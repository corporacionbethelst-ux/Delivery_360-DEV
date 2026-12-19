import "@testing-library/jest-dom";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { VehicleDeactivationDialog } from "@/components/vehicles/VehicleDeactivationDialog";
import { vehicleService, type Vehicle } from "@/services/vehicle.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { toast } from "@/lib/feedback";
jest.mock("@/services/vehicle.service", () => ({
  vehicleService: { deactivate: jest.fn(), getById: jest.fn() },
}));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn() } }));
const service = jest.mocked(vehicleService);
const row = {
  id: "123e4567-e89b-42d3-a456-426614174000",
  plate: "TEST-193",
  model: "Modelo",
  status: "ACTIVO",
  edit_revision: "a".repeat(64),
} as Vehicle;
const ack = {
  ...row,
  status: "BAJA",
  edit_revision: "b".repeat(64),
} as Vehicle;
const confirmed = jest.fn(),
  uncertain = jest.fn(),
  close = jest.fn();
const view = (initiallyUncertain = false) => (
  <VehicleDeactivationDialog
    vehicle={row}
    initiallyUncertain={initiallyUncertain}
    onUncertain={uncertain}
    onConfirmed={confirmed}
    onClose={close}
  />
);
function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}
beforeEach(() => {
  jest.clearAllMocks();
  clearStoredTokens();
  storeTokens({ access_token: "fleet193", refresh_token: "refresh193" });
  service.deactivate.mockResolvedValue(ack);
  service.getById.mockResolvedValue(ack);
});
afterEach(() => clearStoredTokens());
it("checks the selected revision and identified BAJA acknowledgement before reporting success", async () => {
  render(view());
  fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  await waitFor(() => expect(confirmed).toHaveBeenCalledWith(row.id));
  expect(service.deactivate).toHaveBeenCalledWith(row.id, row.edit_revision);
  expect(uncertain).toHaveBeenCalledWith(row.id);
  expect(toast.success).toHaveBeenCalledTimes(1);
});
it("sends at most one command and cannot close while acknowledgement is pending", async () => {
  const gate = deferred<Vehicle>();
  service.deactivate.mockReturnValue(gate.promise);
  render(view());
  const button = screen.getByRole("button", { name: "Sí, dar de baja" });
  fireEvent.click(button);
  fireEvent.click(button);
  fireEvent.keyDown(document, { key: "Escape" });
  expect(
    screen.getByRole("button", { name: "Volver al catálogo" }),
  ).toBeDisabled();
  expect(close).not.toHaveBeenCalled();
  expect(service.deactivate).toHaveBeenCalledTimes(1);
  await act(async () => gate.resolve(ack));
  expect(confirmed).toHaveBeenCalledTimes(1);
});
it("recovers a lost acknowledgement with GET without attributing observed BAJA or replaying PATCH", async () => {
  service.deactivate.mockRejectedValue(new Error("private transport"));
  render(view());
  fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  const consult = await screen.findByRole("button", {
    name: "Consultar estado actual",
  });
  await waitFor(() => expect(consult).toBeEnabled());
  fireEvent.click(consult);
  expect(
    await screen.findByText("Estado consultado: Dado de baja"),
  ).toBeVisible();
  expect(screen.getByText(/no identifica quién/)).toBeVisible();
  expect(service.getById).toHaveBeenCalledWith(row.id);
  expect(service.deactivate).toHaveBeenCalledTimes(1);
  expect(confirmed).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
  expect(screen.queryByText("private transport")).not.toBeInTheDocument();
});
it("does not re-enable a command when observed state is still active", async () => {
  service.getById.mockResolvedValue(row);
  render(view(true));
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar estado actual" }),
  );
  expect(await screen.findByText("Estado consultado: Activo")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Sí, dar de baja" }),
  ).not.toBeInTheDocument();
  expect(service.deactivate).not.toHaveBeenCalled();
  expect(confirmed).not.toHaveBeenCalled();
});
it("rejects unrelated read responses and permits only another point read", async () => {
  service.getById.mockResolvedValueOnce({ ...ack, id: "other" });
  render(view(true));
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar estado actual" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "No se pudo consultar un estado válido",
  );
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar estado actual" }),
  );
  expect(
    await screen.findByText("Estado consultado: Dado de baja"),
  ).toBeVisible();
  expect(service.getById).toHaveBeenCalledTimes(2);
  expect(service.deactivate).not.toHaveBeenCalled();
});
it("treats invalid acknowledgement as uncertain instead of inventing success", async () => {
  service.deactivate.mockResolvedValueOnce({ ...ack, id: "other" });
  render(view());
  fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Consultar estado actual" }),
    ).toBeEnabled(),
  );
  expect(confirmed).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
});
it("does not dispatch for a legacy record without revision", async () => {
  render(
    <VehicleDeactivationDialog
      vehicle={{ ...row, edit_revision: undefined }}
      initiallyUncertain={false}
      onUncertain={uncertain}
      onConfirmed={confirmed}
      onClose={close}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  await screen.findByText("Resultado sin confirmar");
  expect(service.deactivate).not.toHaveBeenCalled();
});
it("discards a late acknowledgement after credentials change", async () => {
  const gate = deferred<Vehicle>();
  service.deactivate.mockReturnValue(gate.promise);
  render(view());
  fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  clearStoredTokens();
  await act(async () => gate.resolve(ack));
  expect(confirmed).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
});
it("discards a late acknowledgement after unmount", async () => {
  const gate = deferred<Vehicle>();
  service.deactivate.mockReturnValue(gate.promise);
  const component = render(view());
  fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
  component.unmount();
  await act(async () => gate.resolve(ack));
  expect(confirmed).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
});
it("locks simultaneous recovery reads until completion", async () => {
  const gate = deferred<Vehicle>();
  service.getById.mockReturnValue(gate.promise);
  render(view(true));
  const button = screen.getByRole("button", {
    name: "Consultar estado actual",
  });
  fireEvent.click(button);
  fireEvent.click(button);
  fireEvent.keyDown(document, { key: "Escape" });
  expect(service.getById).toHaveBeenCalledTimes(1);
  expect(close).not.toHaveBeenCalled();
  await act(async () => gate.resolve(ack));
  expect(
    await screen.findByText("Estado consultado: Dado de baja"),
  ).toBeVisible();
});

it.each(["ACTIVO", "MANTENIMIENTO"] as const)(
  "does not accept %s as an acknowledgement of BAJA",
  async (status) => {
    service.deactivate.mockResolvedValueOnce({ ...ack, status });
    render(view());
    fireEvent.click(screen.getByRole("button", { name: "Sí, dar de baja" }));
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Consultar estado actual" }),
      ).toBeEnabled(),
    );
    expect(confirmed).not.toHaveBeenCalled();
    expect(toast.success).not.toHaveBeenCalled();
  },
);
it("discards a recovery read after credentials change", async () => {
  const gate = deferred<Vehicle>();
  service.getById.mockReturnValue(gate.promise);
  render(view(true));
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar estado actual" }),
  );
  clearStoredTokens();
  await act(async () => gate.resolve(ack));
  expect(
    screen.queryByText("Estado consultado: Dado de baja"),
  ).not.toBeInTheDocument();
  expect(confirmed).not.toHaveBeenCalled();
});
it("discards a recovery read after unmount", async () => {
  const gate = deferred<Vehicle>();
  service.getById.mockReturnValue(gate.promise);
  const component = render(view(true));
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar estado actual" }),
  );
  component.unmount();
  await act(async () => gate.resolve(ack));
  expect(confirmed).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
});
