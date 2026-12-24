import React from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { VehicleAdministrativeEditor } from "@/components/vehicles/VehicleAdministrativeEditor";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { useAuthStore } from "@/stores/authStore";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import {
  applyVehicleChange,
  lookupVehicleChange,
  readCurrentVehicleForChange,
} from "@/services/vehicle-change.service";
import {
  changeKeyStorage,
  reserveVehicleChange,
} from "@/lib/vehicle-change-receipt";
import { downloadLocalEvidence } from "@/lib/local-evidence-export";
import { credentials, deferred, profile } from "../../test-utils/realtime";
jest.mock("@/services/vehicle-change.service", () => ({
  applyVehicleChange: jest.fn(),
  lookupVehicleChange: jest.fn(),
  readCurrentVehicleForChange: jest.fn(),
}));
jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace: jest.fn() }),
}));
jest.mock("@/lib/feedback", () => ({ toast: { info: jest.fn() } }));
jest.mock("@/lib/local-evidence-export", () => ({
  downloadLocalEvidence: jest.fn(),
}));
const actor = "11111111-1111-4111-8111-111111111111",
  key = "22222222-2222-4222-8222-222222222222",
  vehicle = "33333333-3333-4333-8333-333333333333";
const before = {
  model: "Model",
  color: "Blue",
  year: 2026,
  insurance_expiry: null,
  notes: "Before",
};
const record = {
  ...before,
  id: vehicle,
  plate: "T270TEST",
  type: "MOTO",
  status: "ACTIVO",
  revision: "a".repeat(64),
  edit_revision: "a".repeat(64),
  created_at: "2026-12-24T00:00:00Z",
  rider_id: null,
};
const receipt = () => ({
  version: 1 as const,
  actor_id: actor,
  request_key: key,
  vehicle_id: vehicle,
  created_at: "2026-12-24T00:00:00Z",
  current_state_verified: false as const,
  original: {
    expected_revision: "a".repeat(64),
    result_revision: "b".repeat(64),
    changes: { color: "Red" },
    before: { ...before },
    after: { ...before, color: "Red" },
  },
});
const apply = jest.mocked(applyVehicleChange),
  lookup = jest.mocked(lookupVehicleChange),
  current = jest.mocked(readCurrentVehicleForChange);
const click = async (name: string) => {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name }));
  });
};
const mount = () =>
  render(
    <ManagerPageBoundary scope={"admin-test:" + vehicle}>
      <VehicleAdministrativeEditor vehicleId={vehicle} />
    </ManagerPageBoundary>,
  );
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
  apply.mockReset();
  lookup.mockReset();
  current.mockReset();
  jest.mocked(downloadLocalEvidence).mockReset();
  current.mockResolvedValue(record as never);
});
afterEach(() => {
  cleanup();
  clearStoredTokens();
});
async function prepare() {
  await click("Consultar ficha actual para edición");
  fireEvent.click(screen.getByLabelText("Modificar color"));
  fireEvent.change(screen.getByLabelText("Valor de color"), {
    target: { value: "Red" },
  });
  await click(
    screen.queryByRole("button", { name: "Revisar reintento del cambio" })
      ? "Revisar reintento del cambio"
      : "Revisar cambio con clave nueva",
  );
}
it("requires read, selection and confirmation; reserves before POST and sends once", async () => {
  const wait = deferred<ReturnType<typeof receipt>>();
  apply.mockImplementationOnce(async (_a, _v, _k, intent) => {
    expect(
      JSON.parse(sessionStorage.getItem(changeKeyStorage(actor, vehicle))!)
        .request_key,
    ).toBe(key);
    expect(intent).toEqual({
      expected_revision: "a".repeat(64),
      changes: { color: "Red" },
    });
    return wait.promise;
  });
  mount();
  expect(current).not.toHaveBeenCalled();
  await prepare();
  expect(apply).not.toHaveBeenCalled();
  const submit = screen.getByRole("button", {
    name: "Confirmar envío del cambio",
  });
  await act(async () => {
    fireEvent.click(submit);
    fireEvent.click(submit);
  });
  expect(apply).toHaveBeenCalledTimes(1);
  await act(async () => wait.resolve(receipt()));
  expect(screen.getByTestId("vehicle-change-receipt")).toHaveTextContent("Red");
  expect(screen.getByTestId("vehicle-change-receipt")).toHaveTextContent(
    "Blue",
  );
});
it("recovers original by explicit GET after reload without replay", async () => {
  reserveVehicleChange(actor, vehicle, "a".repeat(64));
  lookup.mockResolvedValueOnce(receipt());
  mount();
  expect(screen.getByTestId("vehicle-change-key")).toHaveTextContent(key);
  expect(lookup).not.toHaveBeenCalled();
  expect(current).not.toHaveBeenCalled();
  await click("Consultar comprobante del cambio");
  expect(lookup).toHaveBeenCalledWith(
    actor,
    vehicle,
    key,
    expect.any(AbortSignal),
  );
  expect(apply).not.toHaveBeenCalled();
  await click("Preparar otro cambio administrativo");
  await click("Retirar clave del cambio confirmado");
  expect(sessionStorage.getItem(changeKeyStorage(actor, vehicle))).toBeNull();
  expect(current).not.toHaveBeenCalled();
});
it("keeps key and original expected revision after404 and an independent current read", async () => {
  reserveVehicleChange(actor, vehicle, "a".repeat(64));
  lookup.mockRejectedValueOnce({ status: 404 });
  current.mockResolvedValueOnce({
    ...record,
    edit_revision: "c".repeat(64),
  } as never);
  mount();
  await click("Consultar comprobante del cambio");
  expect(screen.getByRole("dialog")).toHaveTextContent("no cancela");
  await click("Entendido");
  await prepare();
  expect(screen.getByRole("dialog")).toHaveTextContent("a".repeat(64));
  expect(apply).not.toHaveBeenCalled();
  expect(
    sessionStorage.getItem(changeKeyStorage(actor, vehicle)),
  ).not.toBeNull();
});
it("preserves corrupted pending data and blocks reads or sends", async () => {
  const slot = changeKeyStorage(actor, vehicle);
  sessionStorage.setItem(slot, "private-corrupt");
  mount();
  expect(screen.getByRole("dialog")).not.toHaveTextContent("private-corrupt");
  await click("Entendido");
  expect(
    screen.getByRole("button", { name: "Consultar ficha actual para edición" }),
  ).toBeDisabled();
  expect(sessionStorage.getItem(slot)).toBe("private-corrupt");
  expect(current).not.toHaveBeenCalled();
});
it("discards a late original after credential withdrawal", async () => {
  const wait = deferred<ReturnType<typeof receipt>>();
  reserveVehicleChange(actor, vehicle, "a".repeat(64));
  lookup.mockReturnValueOnce(wait.promise);
  mount();
  await click("Consultar comprobante del cambio");
  act(() => clearStoredTokens());
  await act(async () => wait.resolve(receipt()));
  expect(
    screen.queryByTestId("vehicle-change-receipt"),
  ).not.toBeInTheDocument();
  expect(apply).not.toHaveBeenCalled();
});
it("requires a prepared private file and review before clearing an uncertain reminder", async () => {
  reserveVehicleChange(actor, vehicle, "a".repeat(64));
  mount();
  await click("Revisar archivo de referencia local");
  expect(
    screen.getByRole("button", { name: "Archivar solo referencia local" }),
  ).toBeDisabled();
  await click("Preparar archivo privado de referencia");
  expect(downloadLocalEvidence).toHaveBeenCalledTimes(1);
  fireEvent.click(
    screen.getByRole("checkbox", {
      name: "He guardado el archivo y revisado el resultado con un responsable.",
    }),
  );
  await click("Archivar solo referencia local");
  expect(sessionStorage.getItem(changeKeyStorage(actor, vehicle))).toBeNull();
  expect(apply).not.toHaveBeenCalled();
  expect(lookup).not.toHaveBeenCalled();
});
it("does not enable archive on a failed download", async () => {
  reserveVehicleChange(actor, vehicle, "a".repeat(64));
  jest.mocked(downloadLocalEvidence).mockImplementationOnce(() => {
    throw Error("private");
  });
  mount();
  await click("Revisar archivo de referencia local");
  await click("Preparar archivo privado de referencia");
  await click("Entendido");
  expect(
    screen.getByRole("button", { name: "Archivar solo referencia local" }),
  ).toBeDisabled();
  expect(
    sessionStorage.getItem(changeKeyStorage(actor, vehicle)),
  ).not.toBeNull();
});
