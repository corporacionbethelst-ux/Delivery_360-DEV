import { act, fireEvent, render, screen } from "@testing-library/react";
import { VehicleCreationLocalCopy } from "@/components/vehicles/VehicleCreationLocalCopy";
import {
  loadVehicleLookupCopy as load,
  saveVehicleLookupCopy as save,
  removeVerifiedVehicleLookupCopy as remove,
} from "@/lib/vehicle-local-copy";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { api } from "@/lib/api";
import { toast } from "@/lib/feedback";
const owner = "11111111-1111-4111-8111-111111111111",
  key = "abcdefab-cdef-4abc-8abc-abcdefabcdef",
  other = "22222222-2222-4222-8222-222222222222";
const slot = "delivery360.vehicle-creation.v1:" + owner,
  raw = JSON.stringify({
    schema: "delivery360.vehicle-creation-key",
    version: 1,
    actor_id: owner,
    request_key: key,
  });
const receipt = {
  version: 1 as const,
  actor_id: owner,
  request_key: key,
  vehicle_id: other,
  created_at: "2026-12-24T00:00:00Z",
  original: {
    plate: "V251",
    type: "MOTO" as const,
    model: "Model",
    color: "Blue",
    year: 2026,
    insurance_expiry: null,
    notes: null,
  },
  current_state_verified: false as const,
};
let mockAuth = {
  isAuthenticated: true,
  user: { id: owner, role: "SUPERADMIN" },
};
jest.mock("@/stores/authStore", () => ({
  useAuthStore: Object.assign(
    (selector?: (s: typeof mockAuth) => unknown) =>
      selector ? selector(mockAuth) : mockAuth,
    { getState: () => mockAuth },
  ),
}));
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn() }),
}));
jest.mock("@/lib/vehicle-local-copy");
jest.mock("@/lib/api", () => ({ api: { get: jest.fn(), post: jest.fn() } }));
jest.mock("@/lib/feedback", () => ({
  toast: { success: jest.fn(), info: jest.fn() },
}));
const onKey = jest.fn(() => true),
  loadMock = jest.mocked(load),
  saveMock = jest.mocked(save),
  removeMock = jest.mocked(remove);
const click = async (name: string) => {
  await act(async () => fireEvent.click(screen.getByRole("button", { name })));
};
const show = (mode: "save" | "load" | "remove" = "load", disabled = false) =>
  render(
    mode === "save" ? (
      <VehicleCreationLocalCopy
        mode="save"
        owner={owner}
        requestKey={key}
        disabled={disabled}
      />
    ) : mode === "load" ? (
      <VehicleCreationLocalCopy
        mode="load"
        owner={owner}
        scope="initial"
        onKey={onKey}
        disabled={disabled}
      />
    ) : (
      <VehicleCreationLocalCopy
        mode="remove"
        owner={owner}
        receipt={receipt}
        disabled={disabled}
      />
    ),
  );
const open = () => click("Recuperar clave del vehículo de este navegador");
beforeEach(() => {
  jest.resetAllMocks();
  clearStoredTokens();
  storeTokens({ access_token: "local211", refresh_token: "refresh211" });
  mockAuth = { isAuthenticated: true, user: { id: owner, role: "SUPERADMIN" } };
  sessionStorage.clear();
  sessionStorage.setItem(slot, raw);
  onKey.mockReturnValue(true);
  loadMock.mockImplementation(async (_, guard) => {
    guard();
    return key;
  });
  saveMock.mockImplementation(async (_, __, guard) => {
    guard();
  });
  removeMock.mockImplementation(async (_, __, ___, guard) => {
    guard();
    return true;
  });
});
afterEach(() => {
  clearStoredTokens();
  sessionStorage.clear();
});
it.each(["SUPERADMIN", "GERENTE"])(
  "%s reads and applies explicitly without HTTP or replacing a reminder",
  async (role) => {
    mockAuth.user.role = role;
    show();
    expect(load).not.toHaveBeenCalled();
    await open();
    expect(load).not.toHaveBeenCalled();
    await click("Leer clave local del vehículo");
    expect(
      screen.getByRole("status", { name: "Clave local de vehículo leída" }),
    ).toHaveTextContent(key);
    expect(onKey).not.toHaveBeenCalled();
    await click("Aplicar clave local del vehículo");
    expect(onKey).toHaveBeenCalledWith(key);
    expect(load).toHaveBeenCalledTimes(2);
    expect(api.get).not.toHaveBeenCalled();
    expect(api.post).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(slot)).toBe(raw);
  },
);
it.each(["CLIENTE", "AUDITOR", "REPARTIDOR", "OPERADOR"])(
  "hides local references for %s",
  (role) => {
    mockAuth.user.role = role;
    show();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  },
);
it("saves only the exact pending v2 reminder after an explicit confirmation", async () => {
  show("save");
  expect(save).not.toHaveBeenCalled();
  await click("Conservar clave del vehículo en este navegador");
  expect(save).not.toHaveBeenCalled();
  await click("Conservar clave local del vehículo");
  expect(save).toHaveBeenCalledWith(owner, key, expect.any(Function));
  expect(sessionStorage.getItem(slot)).toBe(raw);
  expect(toast.success).toHaveBeenCalledTimes(1);
  expect(api.post).not.toHaveBeenCalled();
});
it.each(["changed", "removed", "legacy", "damaged"])(
  "does not save a %s reminder",
  async (change) => {
    show("save");
    await click("Conservar clave del vehículo en este navegador");
    if (change === "removed") sessionStorage.removeItem(slot);
    else
      sessionStorage.setItem(
        slot,
        change === "changed"
          ? raw.replace(key, other)
          : change === "legacy"
            ? JSON.stringify({ version: 1, owner, nonce: key })
            : "private-token",
      );
    const before = sessionStorage.getItem(slot);
    await click("Conservar clave local del vehículo");
    expect(save).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).not.toHaveTextContent("private-token");
    expect(sessionStorage.getItem(slot)).toBe(before);
  },
);
it("revalidates the reminder at the storage guard", async () => {
  show("save");
  await click("Conservar clave del vehículo en este navegador");
  await click("Conservar clave local del vehículo");
  sessionStorage.setItem(slot, raw.replace(key, other));
  expect(() => saveMock.mock.calls[0][2]()).toThrow();
});
it.each(["actor", "role", "logout", "credentials"])(
  "retires a stale control after %s",
  async (change) => {
    show();
    const b = screen.getByRole("button");
    if (change === "actor")
      mockAuth = { ...mockAuth, user: { ...mockAuth.user, id: other } };
    if (change === "role")
      mockAuth = { ...mockAuth, user: { ...mockAuth.user, role: "OPERADOR" } };
    if (change === "logout") mockAuth = { ...mockAuth, isAuthenticated: false };
    if (change === "credentials")
      act(() =>
        storeTokens({
          access_token: "rotated211",
          refresh_token: "rotated211r",
        }),
      );
    await act(async () => fireEvent.click(b));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(load).not.toHaveBeenCalled();
  },
);
it.each(["close", "unmount", "scope", "credentials", "disabled"])(
  "discards a delayed local read after %s",
  async (change) => {
    let resolve!: (v: string) => void;
    loadMock.mockImplementationOnce(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    );
    const view = show();
    await open();
    await click("Leer clave local del vehículo");
    if (change === "close") await click("Cerrar copia del vehículo");
    if (change === "unmount") view.unmount();
    if (change === "scope")
      view.rerender(
        <VehicleCreationLocalCopy
          mode="load"
          owner={owner}
          scope="edited"
          onKey={onKey}
        />,
      );
    if (change === "disabled")
      view.rerender(
        <VehicleCreationLocalCopy
          mode="load"
          owner={owner}
          scope="initial"
          onKey={onKey}
          disabled
        />,
      );
    if (change === "credentials")
      act(() =>
        storeTokens({ access_token: "late211", refresh_token: "late211r" }),
      );
    await act(async () => resolve(key));
    expect(
      screen.queryByRole("status", { name: "Clave local de vehículo leída" }),
    ).not.toBeInTheDocument();
    expect(onKey).not.toHaveBeenCalled();
  },
);
it("reports absence without manufacturing a new key", async () => {
  loadMock.mockResolvedValueOnce(null);
  show();
  await open();
  await click("Leer clave local del vehículo");
  expect(screen.getByText(/No hay una clave conservada/)).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Aplicar clave local del vehículo" }),
  ).not.toBeInTheDocument();
});
it.each(["save", "load", "remove"] as const)(
  "keeps %s storage failures private and retryable",
  async (mode) => {
    show(mode);
    await click(
      mode === "save"
        ? "Conservar clave del vehículo en este navegador"
        : mode === "load"
          ? "Recuperar clave del vehículo de este navegador"
          : "Revisar copia local del vehículo",
    );
    if (mode === "save") {
      saveMock.mockRejectedValueOnce(Error("private-token"));
      await click("Conservar clave local del vehículo");
    } else {
      loadMock.mockRejectedValueOnce(Error("private-token"));
      await click("Leer clave local del vehículo");
    }
    expect(screen.getByRole("alert")).not.toHaveTextContent("private-token");
    expect(toast.success).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(slot)).toBe(raw);
  },
);
it.each([null, other])(
  "does not apply a copy replaced or removed in another tab",
  async (changed) => {
    show();
    await open();
    await click("Leer clave local del vehículo");
    loadMock.mockResolvedValueOnce(changed);
    await click("Aplicar clave local del vehículo");
    expect(onKey).not.toHaveBeenCalled();
    expect(toast.info).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  },
);
it("honors rejection by the parent query", async () => {
  onKey.mockReturnValue(false);
  show();
  await open();
  await click("Leer clave local del vehículo");
  await click("Aplicar clave local del vehículo");
  expect(toast.info).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toBeInTheDocument();
});
it("suppresses a repeated read while storage is pending", async () => {
  let resolve!: (v: string) => void;
  loadMock.mockImplementationOnce(
    () =>
      new Promise((r) => {
        resolve = r;
      }),
  );
  show();
  await open();
  await click("Leer clave local del vehículo");
  await click("Leer clave local del vehículo");
  expect(load).toHaveBeenCalledTimes(1);
  await act(async () => resolve(key));
});
it("removes only after reading the key matching the already verified receipt", async () => {
  show("remove");
  await click("Revisar copia local del vehículo");
  expect(remove).not.toHaveBeenCalled();
  await click("Leer clave local del vehículo");
  expect(remove).not.toHaveBeenCalled();
  await click("Retirar copia local verificada del vehículo");
  expect(remove).toHaveBeenCalledWith(
    owner,
    key,
    receipt,
    expect.any(Function),
  );
  expect(sessionStorage.getItem(slot)).toBe(raw);
  expect(api.get).not.toHaveBeenCalled();
  expect(api.post).not.toHaveBeenCalled();
});
it("preserves a local copy belonging to a different creation", async () => {
  loadMock.mockResolvedValueOnce(other);
  show("remove");
  await click("Revisar copia local del vehículo");
  await click("Leer clave local del vehículo");
  expect(
    screen.getByRole("button", {
      name: "Retirar copia local verificada del vehículo",
    }),
  ).toBeDisabled();
  expect(remove).not.toHaveBeenCalled();
});
it.each(["save", "load", "remove"] as const)(
  "disables %s entry during a parent operation",
  (mode) => {
    show(mode, true);
    expect(screen.getByRole("button")).toBeDisabled();
  },
);
