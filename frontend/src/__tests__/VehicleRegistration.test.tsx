import React from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { VehicleRegistration } from "@/components/vehicles/VehicleRegistration";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import {
  registerVehicle,
  lookupVehicleCreation,
} from "@/services/vehicle-creation.service";
import { useAuthStore } from "@/stores/authStore";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import {
  makeVehicleCreationKey,
  vehicleCreationStorage,
} from "@/lib/vehicle-creation-receipt";
import { credentials, deferred, profile } from "../../test-utils/realtime";
jest.mock("@/services/vehicle-creation.service", () => ({
  registerVehicle: jest.fn(),
  lookupVehicleCreation: jest.fn(),
}));
jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace: jest.fn() }),
}));
jest.mock("@/lib/feedback", () => ({ toast: { info: jest.fn() } }));
const create = jest.mocked(registerVehicle),
  lookup = jest.mocked(lookupVehicleCreation);
const actor = "11111111-1111-4111-8111-111111111111",
  key = "22222222-2222-4222-8222-222222222222";
const payload = {
  plate: "ABC123",
  type: "MOTO" as const,
  model: "Model",
  color: "Blue",
  year: 2026,
  insurance_expiry: null,
  notes: null,
};
const receipt = {
  version: 1 as const,
  actor_id: actor,
  request_key: key,
  vehicle_id: "33333333-3333-4333-8333-333333333333",
  created_at: "2026-12-24T00:00:00Z",
  original: payload,
  current_state_verified: false as const,
};
beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  storeTokens(credentials);
  useAuthStore.setState({
    user: { ...profile, id: actor, role: "SUPERADMIN" },
    isAuthenticated: true,
    sessionRevision: 1,
  });
  Object.defineProperty(crypto, "randomUUID", {
    configurable: true,
    value: () => key,
  });
  create.mockReset();
  lookup.mockReset();
});
afterEach(() => {
  cleanup();
  clearStoredTokens();
});
const mount = () =>
  render(
    <ManagerPageBoundary scope="test-registration">
      <VehicleRegistration />
    </ManagerPageBoundary>,
  );
function prepare() {
  for (const [label, value] of [
    ["Placa", "ABC123"],
    ["Modelo", "Model"],
    ["Color", "Blue"],
    ["Año", "2026"],
  ])
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.change(screen.getByLabelText("Tipo de vehículo"), {
    target: { value: "MOTO" },
  });
  fireEvent.submit(
    screen
      .getByRole("button", { name: /Revisar (registro|envío)/ })
      .closest("form")!,
  );
}
test("key is durably reserved before one explicit send, including a double click", async () => {
  const waiting = deferred<typeof receipt>();
  create.mockImplementation(() => {
    expect(sessionStorage.getItem(vehicleCreationStorage(actor))).toContain(
      key,
    );
    return waiting.promise;
  });
  mount();
  prepare();
  const button = screen.getByRole("button", {
    name: "Confirmar envío del vehículo",
  });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(create).toHaveBeenCalledTimes(1);
  await act(async () => waiting.resolve(receipt));
  expect(screen.getByTestId("vehicle-creation-receipt")).toHaveTextContent(
    "ABC123",
  );
});
test("uncertain send retains its key and explicit retry uses that exact key", async () => {
  create.mockRejectedValueOnce(Error("network")).mockResolvedValueOnce(receipt);
  mount();
  prepare();
  fireEvent.click(
    screen.getByRole("button", { name: "Confirmar envío del vehículo" }),
  );
  await screen.findByRole("dialog", { name: "Revisar registro del vehículo" });
  fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
  prepare();
  fireEvent.click(
    screen.getByRole("button", { name: "Confirmar envío del vehículo" }),
  );
  await screen.findByTestId("vehicle-creation-receipt");
  expect(create).toHaveBeenCalledTimes(2);
  expect(create.mock.calls[0]).toEqual(create.mock.calls[1]);
});
test("loading a saved key performs no request; a404 does not clear it or POST", async () => {
  sessionStorage.setItem(
    vehicleCreationStorage(actor),
    JSON.stringify(makeVehicleCreationKey(actor, key)),
  );
  lookup.mockRejectedValue({ status: 404 });
  mount();
  expect(lookup).not.toHaveBeenCalled();
  expect(create).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar comprobante del vehículo" }),
  );
  await screen.findByRole("dialog", { name: "Revisar registro del vehículo" });
  expect(create).not.toHaveBeenCalled();
  expect(sessionStorage.getItem(vehicleCreationStorage(actor))).toContain(key);
});
test("corrupt journal blocks rather than replacing the original", async () => {
  sessionStorage.setItem(vehicleCreationStorage(actor), "broken-private");
  mount();
  await screen.findByRole("dialog", { name: "Revisar registro del vehículo" });
  expect(screen.queryByLabelText("Placa")).toBeNull();
  expect(create).not.toHaveBeenCalled();
  expect(sessionStorage.getItem(vehicleCreationStorage(actor))).toBe(
    "broken-private",
  );
});
test("old response cannot publish another account registration", async () => {
  const waiting = deferred<typeof receipt>();
  create.mockReturnValue(waiting.promise);
  mount();
  prepare();
  fireEvent.click(
    screen.getByRole("button", { name: "Confirmar envío del vehículo" }),
  );
  act(() =>
    useAuthStore.setState({
      user: { ...profile, id: key, role: "SUPERADMIN" },
    }),
  );
  await act(async () => waiting.resolve(receipt));
  expect(screen.queryByTestId("vehicle-creation-receipt")).toBeNull();
  expect(sessionStorage.getItem(vehicleCreationStorage(actor))).toContain(key);
});
