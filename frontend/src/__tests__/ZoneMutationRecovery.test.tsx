import { importZoneDeletionRecovery, ZONE_DELETION_IMPORTED } from "@/lib/zone-deletion-journal";
import { useState } from "react";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import {
  useZoneMutation,
  ZoneMutationDialog,
} from "@/components/zones/ZoneMutationDialog";
import { zoneService } from "@/services/zone.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { toast } from "@/lib/feedback";
let mockRole = "GERENTE",
  mockAuthenticated = true,
  mockUser = "11111111-1111-4111-8111-111111111111";
const mockRouter = { push: jest.fn() };
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter }));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({
    isAuthenticated: mockAuthenticated,
    user: { id: mockUser, role: mockRole },
  }),
}));
jest.mock("@/services/zone.service", () => ({
  zoneService: {
    update: jest.fn(),
    delete: jest.fn(),
    deleteWithReceipt: jest.fn(),
    getDeletionReceipt: jest.fn(),
    getById: jest.fn(),
  },
}));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn() } }));
const id = "123e4567-e89b-42d3-a456-426614174000",
  other = "123e4567-e89b-42d3-a456-426614174001";
const requestKey = "11111111-1111-4111-8111-111111111120";
function deletion(
  result = {
    id,
    message: "Zona eliminada exitosamente" as const,
    metadata_revision: "a".repeat(64),
  },
) {
  return {
    version: 1 as const,
    actor_id: mockUser,
    request_key: requestKey,
    zone_id: id,
    metadata_revision: result.metadata_revision,
    created_at: "2026-12-21T00:00:00Z",
    result,
  };
}
const payload = {
  name: "Centro nuevo",
  code: "AB CD",
  description: null,
  estimated_time_min: 30,
  is_active: true,
  is_priority: false,
  color_hex: "#a855f7",
  center_lat: 0,
  center_lng: null,
};
const row = { metadata_revision: "a".repeat(64), id, ...payload };
const target = {
  metadata_revision: "a".repeat(64),
  id,
  name: "Centro cargado",
};
const service = jest.mocked(zoneService),
  onRecord = jest.fn(),
  onRetire = jest.fn(),
  onRefresh = jest.fn();
function Shell({
  catalog = false,
  missingRevision = false,
}: {
  catalog?: boolean;
  missingRevision?: boolean;
}) {
  const [selected, setSelected] = useState({
    ...target,
    metadata_revision: missingRevision ? undefined : target.metadata_revision,
  });
  const c = useZoneMutation({
    onRecord: (record) => {
      onRecord(record);
      setSelected({
        id: record.id,
        name: record.name,
        metadata_revision: record.metadata_revision,
      });
    },
    onRetire,
    ...(catalog ? { onRefresh } : {}),
  });
  return (
    <>
      <button disabled={c.busy} onClick={() => c.save(selected, payload)}>
        Guardar prueba
      </button>
      <button disabled={c.busy} onClick={() => c.beginDelete(selected)}>
        Eliminar prueba
      </button>
      <button onClick={() => c.changeOpen(true)}>Reabrir prueba</button>
      <output data-testid="phase">{c.operation?.phase ?? "idle"}</output>
      <ZoneMutationDialog control={c} />
    </>
  );
}
function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}
function start(kind: "update" | "delete") {
  fireEvent.click(
    screen.getByRole("button", {
      name: kind === "update" ? "Guardar prueba" : "Eliminar prueba",
    }),
  );
  if (kind === "delete")
    fireEvent.click(screen.getByRole("button", { name: "Sí, eliminar zona" }));
}
beforeEach(() => {
  sessionStorage.clear();
  jest.clearAllMocks();
  Object.defineProperty(globalThis.crypto, "randomUUID", {
    configurable: true,
    writable: true,
    value: jest.fn(() => requestKey),
  });
  clearStoredTokens();
  storeTokens({ access_token: "synthetic198", refresh_token: "refresh198" });
  mockRole = "GERENTE";
  mockUser = "11111111-1111-4111-8111-111111111111";
  mockAuthenticated = true;
  service.update.mockResolvedValue(row as never);
  service.deleteWithReceipt.mockResolvedValue(deletion());
  service.getDeletionReceipt.mockResolvedValue(deletion());
  service.getById.mockResolvedValue(row as never);
  onRefresh.mockResolvedValue(true);
});
afterEach(() => clearStoredTokens());
it.each(["update", "delete"] as const)(
  "reserves a single same-tick %s and does not read or navigate automatically",
  async (kind) => {
    const pending = deferred<never>();
    (kind === "update"
      ? service.update
      : service.deleteWithReceipt
    ).mockReturnValueOnce(pending.promise);
    render(<Shell />);
    if (kind === "delete")
      fireEvent.click(screen.getByRole("button", { name: "Eliminar prueba" }));
    const button = screen.getByRole("button", {
      name: kind === "update" ? "Guardar prueba" : "Sí, eliminar zona",
    });
    act(() => {
      button.click();
      button.click();
    });
    expect(
      kind === "update" ? service.update : service.deleteWithReceipt,
    ).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("button", {
        name: kind === "update" ? "Guardando..." : "Eliminando...",
      }),
    ).toBeDisabled();
    await act(async () =>
      pending.resolve((kind === "update" ? row : deletion()) as never),
    );
    await screen.findByRole("heading", { name: "Resultado confirmado" });
    expect(service.getById).not.toHaveBeenCalled();
    expect(mockRouter.push).not.toHaveBeenCalled();
    expect(toast.success).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Volver al catálogo" }));
    expect(mockRouter.push).toHaveBeenCalledWith("/manager/fleet/zones");
  },
);
it.each(["update", "delete"] as const)(
  "keeps an ambiguous %s blocked across close/reopen and a valid GET without attribution",
  async (kind) => {
    (kind === "update"
      ? service.update
      : service.deleteWithReceipt
    ).mockRejectedValueOnce(new Error("private transport diagnostic"));
    render(<Shell />);
    start(kind);
    await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
    expect(screen.queryByText(/private transport/)).not.toBeInTheDocument();
    expect(toast.success).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(
      screen.getByRole("button", { name: "Guardar prueba" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Eliminar prueba" }),
    ).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Reabrir prueba" }));
    fireEvent.click(
      screen.getByRole("button", { name: "Consultar ficha actual" }),
    );
    await screen.findByText(/Ficha consultada. Lo observado no demuestra/);
    expect(service.getById).toHaveBeenCalledWith(id);
    expect(onRecord).toHaveBeenCalledWith(row);
    expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
    expect(
      kind === "update" ? service.update : service.deleteWithReceipt,
    ).toHaveBeenCalledTimes(1);
    expect(toast.success).not.toHaveBeenCalled();
  },
);
it.each(["update", "delete"] as const)(
  "does not accept a contradictory %s receipt",
  async (kind) => {
    (kind === "update"
      ? service.update
      : service.deleteWithReceipt
    ).mockResolvedValueOnce(
      (kind === "update"
        ? { ...row, code: "OTHER" }
        : deletion({
            id: other,
            message: "Zona eliminada exitosamente",
            metadata_revision: "a".repeat(64),
          })) as never,
    );
    render(<Shell />);
    start(kind);
    await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
    expect(toast.success).not.toHaveBeenCalled();
    expect(service.getById).not.toHaveBeenCalled();
  },
);
it.each([400, 422])(
  "permits an explicit correction after a known precommit rejection %s",
  async (status) => {
    service.update.mockRejectedValueOnce(
      Object.assign(new Error("private rejection"), { status }),
    );
    render(<Shell />);
    start("update");
    await screen.findByText(/Revisa los datos de la zona; el código/);
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(
      screen.getByRole("button", { name: "Guardar prueba" }),
    ).toBeEnabled();
    start("update");
    await screen.findByRole("heading", { name: "Resultado confirmado" });
    expect(service.update).toHaveBeenCalledTimes(2);
  },
);
it.each([401, 403])(
  "retires the draft and blocks further writes after access rejection %s",
  async (status) => {
    service.update.mockRejectedValueOnce(
      Object.assign(new Error("private access"), { status }),
    );
    render(<Shell />);
    start("update");
    await screen.findByRole("heading", { name: "Revisar acceso" });
    expect(onRetire).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(/private access/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(
      screen.getByRole("button", { name: "Guardar prueba" }),
    ).toBeDisabled();
  },
);
it.each([409, 404, 500])(
  "keeps an unrecognized mutation result %s uncertain",
  async (status) => {
    service.deleteWithReceipt.mockRejectedValueOnce(
      Object.assign(new Error("private"), { status }),
    );
    render(<Shell />);
    start("delete");
    await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
    expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
    expect(toast.success).not.toHaveBeenCalled();
  },
);
it.each([404, 500])(
  "does not turn a recovery GET %s into a deletion receipt",
  async (status) => {
    service.deleteWithReceipt.mockRejectedValueOnce(new Error("lost"));
    service.getById.mockRejectedValueOnce(
      Object.assign(new Error("private read"), { status }),
    );
    render(<Shell />);
    start("delete");
    await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
    fireEvent.click(
      screen.getByRole("button", { name: "Consultar ficha actual" }),
    );
    await screen.findByText(
      status === 404
        ? /La ficha no está disponible en esta consulta/
        : /No se pudo confirmar la ficha/,
    );
    expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
    expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
    expect(toast.success).not.toHaveBeenCalled();
  },
);
it("rejects another identity during recovery and keeps the original command", async () => {
  service.update.mockRejectedValueOnce(new Error("lost"));
  service.getById.mockResolvedValueOnce({ ...row, id: other } as never);
  render(<Shell />);
  start("update");
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar ficha actual" }),
  );
  await screen.findByText(/No se pudo confirmar la ficha/);
  expect(onRecord).not.toHaveBeenCalled();
  expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
});
it("starts another edit only after explicit validated reading of a confirmed update", async () => {
  render(<Shell />);
  start("update");
  await screen.findByRole("heading", { name: "Resultado confirmado" });
  expect(service.getById).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole("button", { name: "Cargar ficha para otra edición" }),
  );
  await waitFor(() =>
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
  );
  expect(onRecord).toHaveBeenCalledWith(row);
  expect(screen.getByRole("button", { name: "Guardar prueba" })).toBeEnabled();
  expect(service.update).toHaveBeenCalledTimes(1);
});
it("keeps a confirmed update on a failed subsequent read without replay", async () => {
  service.getById.mockRejectedValueOnce(new Error("private"));
  render(<Shell />);
  start("update");
  await screen.findByRole("heading", { name: "Resultado confirmado" });
  fireEvent.click(
    screen.getByRole("button", { name: "Cargar ficha para otra edición" }),
  );
  await screen.findByText(/El resultado anterior sigue confirmado/);
  expect(screen.getByTestId("phase")).toHaveTextContent("confirmed");
  expect(service.update).toHaveBeenCalledTimes(1);
});
it.each([false, "throw"])(
  "keeps a confirmed deletion if catalog refresh fails %s and never repeats DELETE",
  async (outcome) => {
    if (outcome === "throw")
      onRefresh.mockRejectedValueOnce(new Error("private"));
    else onRefresh.mockResolvedValueOnce(false);
    render(<Shell catalog />);
    start("delete");
    await screen.findByRole("heading", { name: "Resultado confirmado" });
    expect(onRefresh).not.toHaveBeenCalled();
    fireEvent.click(
      screen.getByRole("button", { name: "Actualizar catálogo" }),
    );
    await screen.findByText(
      outcome === "throw"
        ? /El resultado anterior sigue confirmado/
        : /La eliminación sigue confirmada/,
    );
    expect(screen.getByTestId("phase")).toHaveTextContent("confirmed");
    expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
    expect(
      screen.queryByRole("button", { name: "Sí, eliminar zona" }),
    ).not.toBeInTheDocument();
  },
);
it("releases a confirmed catalog deletion only after its explicit successful refresh", async () => {
  render(<Shell catalog />);
  start("delete");
  await screen.findByRole("heading", { name: "Resultado confirmado" });
  fireEvent.click(screen.getByRole("button", { name: "Actualizar catálogo" }));
  await waitFor(() =>
    expect(screen.getByTestId("phase")).toHaveTextContent("idle"),
  );
  expect(screen.getByRole("button", { name: "Eliminar prueba" })).toBeEnabled();
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
});
it.each(["credentials", "role", "account", "unmount"])(
  "discards a late result after %s",
  async (change) => {
    const pending = deferred<never>();
    service.update.mockReturnValueOnce(pending.promise);
    const view = render(<Shell />);
    start("update");
    if (change === "credentials")
      act(() =>
        storeTokens({ access_token: "new198", refresh_token: "newrefresh198" }),
      );
    else if (change === "role") {
      mockRole = "OPERADOR";
      view.rerender(<Shell />);
    } else if (change === "account") {
      mockUser = "22222222-2222-4222-8222-222222222222";
      view.rerender(<Shell />);
    } else view.unmount();
    await act(async () => pending.resolve(row as never));
    expect(toast.success).not.toHaveBeenCalled();
    expect(onRecord).not.toHaveBeenCalled();
  },
);
it.each(["OPERADOR", "RIDER", "CLIENTE"])(
  "does not send any operation for forbidden role %s",
  (role) => {
    mockRole = role;
    render(<Shell />);
    fireEvent.click(screen.getByRole("button", { name: "Guardar prueba" }));
    fireEvent.click(screen.getByRole("button", { name: "Eliminar prueba" }));
    expect(service.update).not.toHaveBeenCalled();
    expect(service.deleteWithReceipt).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  },
);
it("does not send operations without an authenticated session", () => {
  mockAuthenticated = false;
  render(<Shell />);
  fireEvent.click(screen.getByRole("button", { name: "Guardar prueba" }));
  fireEvent.click(screen.getByRole("button", { name: "Eliminar prueba" }));
  expect(service.update).not.toHaveBeenCalled();
  expect(service.deleteWithReceipt).not.toHaveBeenCalled();
});
it("reserves a single recovery GET and discards its late private response after credentials change", async () => {
  service.update.mockRejectedValueOnce(new Error("lost"));
  const pending = deferred<never>();
  service.getById.mockReturnValueOnce(pending.promise);
  render(<Shell />);
  start("update");
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  const read = screen.getByRole("button", { name: "Consultar ficha actual" });
  act(() => {
    read.click();
    read.click();
  });
  expect(service.getById).toHaveBeenCalledTimes(1);
  act(() =>
    storeTokens({
      access_token: "swapped198",
      refresh_token: "swappedrefresh198",
    }),
  );
  await act(async () => pending.resolve(row as never));
  expect(onRecord).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
  expect(service.update).toHaveBeenCalledTimes(1);
});

it.each(["update", "delete"] as const)(
  "requires an explicit current read and a new action after a typed %s conflict",
  async (kind) => {
    (kind === "update"
      ? service.update
      : service.deleteWithReceipt
    ).mockRejectedValueOnce({ status: 409, code: "ZONE_METADATA_CONFLICT" });
    service.getById.mockResolvedValueOnce({
      ...row,
      metadata_revision: "b".repeat(64),
    } as never);
    render(<Shell />);
    start(kind);
    await screen.findByRole("heading", { name: "La zona cambió" });
    expect(
      kind === "update" ? service.update : service.deleteWithReceipt,
    ).toHaveBeenCalledTimes(1);
    expect(service.getById).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Guardar prueba", hidden: true }),
    ).toBeDisabled();
    fireEvent.click(
      screen.getByRole("button", { name: "Consultar ficha actual" }),
    );
    await waitFor(() =>
      expect(screen.getByTestId("phase")).toHaveTextContent("idle"),
    );
    expect(onRecord).toHaveBeenCalledWith(
      expect.objectContaining({ metadata_revision: "b".repeat(64) }),
    );
    expect(
      kind === "update" ? service.update : service.deleteWithReceipt,
    ).toHaveBeenCalledTimes(1);
    expect(toast.success).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Guardar prueba", hidden: true }),
    ).toBeEnabled();
    if (kind === "delete")
      service.deleteWithReceipt.mockResolvedValueOnce(
        deletion({
          id,
          message: "Zona eliminada exitosamente",
          metadata_revision: "b".repeat(64),
        }),
      );
    start(kind);
    await screen.findByRole("heading", { name: "Resultado confirmado" });
    expect(
      kind === "update" ? service.update : service.deleteWithReceipt,
    ).toHaveBeenCalledTimes(2);
    if (kind === "update")
      expect(service.update).toHaveBeenLastCalledWith(
        id,
        payload,
        "b".repeat(64),
      );
    else
      expect(service.deleteWithReceipt).toHaveBeenLastCalledWith(
        id,
        "b".repeat(64),
        requestKey,
        mockUser,
      );
  },
);
it.each(["update", "delete"] as const)(
  "keeps an untyped %s 409 uncertain even after a valid read",
  async (kind) => {
    (kind === "update"
      ? service.update
      : service.deleteWithReceipt
    ).mockRejectedValueOnce({ status: 409, code: "OTHER_CONFLICT" });
    render(<Shell />);
    start(kind);
    await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
    fireEvent.click(
      screen.getByRole("button", { name: "Consultar ficha actual" }),
    );
    await waitFor(() => expect(onRecord).toHaveBeenCalledTimes(1));
    expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
    expect(
      kind === "update" ? service.update : service.deleteWithReceipt,
    ).toHaveBeenCalledTimes(1);
  },
);
it.each(["update", "delete"] as const)(
  "does not unblock a %s conflict when the refreshed revision is missing",
  async (kind) => {
    (kind === "update"
      ? service.update
      : service.deleteWithReceipt
    ).mockRejectedValueOnce({ status: 409, code: "ZONE_METADATA_CONFLICT" });
    const { metadata_revision: _revision, ...legacy } = row;
    service.getById.mockResolvedValueOnce(legacy as never);
    render(<Shell />);
    start(kind);
    await screen.findByRole("heading", { name: "La zona cambió" });
    fireEvent.click(
      screen.getByRole("button", { name: "Consultar ficha actual" }),
    );
    await waitFor(() => expect(service.getById).toHaveBeenCalledTimes(1));
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Consultar ficha actual" }),
      ).toBeEnabled(),
    );
    expect(screen.getByTestId("phase")).toHaveTextContent("conflict");
    expect(onRecord).not.toHaveBeenCalled();
    expect(
      kind === "update" ? service.update : service.deleteWithReceipt,
    ).toHaveBeenCalledTimes(1);
  },
);
it("rejects a deletion receipt for another revision", async () => {
  service.deleteWithReceipt.mockResolvedValueOnce(
    deletion({
      id,
      message: "Zona eliminada exitosamente",
      metadata_revision: "b".repeat(64),
    }),
  );
  render(<Shell />);
  start("delete");
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  expect(toast.success).not.toHaveBeenCalled();
});
it("rejects an update acknowledgement without a revision", async () => {
  const { metadata_revision: _revision, ...legacy } = row;
  service.update.mockResolvedValueOnce(legacy as never);
  render(<Shell />);
  start("update");
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  expect(toast.success).not.toHaveBeenCalled();
});

it.each(["update", "delete"] as const)(
  "does not send %s without a loaded revision",
  async (kind) => {
    render(<Shell missingRevision />);
    start(kind);
    await screen.findByRole("heading", { name: "Consultar ficha compatible" });
    expect(service.update).not.toHaveBeenCalled();
    expect(service.deleteWithReceipt).not.toHaveBeenCalled();
    expect(toast.success).not.toHaveBeenCalled();
  },
);
it("requires a fresh explicit action after a 428 compatibility rejection", async () => {
  service.update.mockRejectedValueOnce({ status: 428 });
  render(<Shell />);
  start("update");
  await screen.findByRole("heading", { name: "Consultar ficha compatible" });
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar ficha actual" }),
  );
  await waitFor(() =>
    expect(screen.getByTestId("phase")).toHaveTextContent("idle"),
  );
  expect(service.update).toHaveBeenCalledTimes(1);
  expect(toast.success).not.toHaveBeenCalled();
});

it("prepares a visible key before submission and binds the new protocol to the actor", async () => {
  render(<Shell />);
  fireEvent.click(screen.getByRole("button", { name: "Eliminar prueba" }));
  expect(screen.getByLabelText("Clave del comprobante")).toHaveValue(
    requestKey,
  );
  expect(service.deleteWithReceipt).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Sí, eliminar zona" }));
  await screen.findByRole("heading", { name: "Resultado confirmado" });
  expect(service.deleteWithReceipt).toHaveBeenCalledWith(
    id,
    target.metadata_revision,
    requestKey,
    mockUser,
  );
  expect(zoneService.delete).not.toHaveBeenCalled();
});
it("confirms a lost acknowledgement only through an explicit bound receipt GET", async () => {
  service.deleteWithReceipt.mockRejectedValueOnce(new Error("lost"));
  render(<Shell catalog />);
  start("delete");
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  expect(service.getDeletionReceipt).not.toHaveBeenCalled();
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar comprobante" }),
  );
  await screen.findByText(
    "El comprobante confirma la eliminación de esta zona.",
  );
  expect(service.getDeletionReceipt).toHaveBeenCalledWith(requestKey, mockUser);
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
  expect(onRefresh).not.toHaveBeenCalled();
  expect(service.getById).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Actualizar catálogo" }));
  await waitFor(() => expect(onRefresh).toHaveBeenCalledTimes(1));
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
});
it.each([404, 500])(
  "keeps a receipt lookup %s uncertain without replay or release",
  async (status) => {
    service.deleteWithReceipt.mockRejectedValueOnce(new Error("lost"));
    service.getDeletionReceipt.mockRejectedValueOnce({ status });
    render(<Shell />);
    start("delete");
    await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
    fireEvent.click(
      screen.getByRole("button", { name: "Consultar comprobante" }),
    );
    await screen.findByText(
      status === 404
        ? /La solicitud podría seguir en curso/
        : /No se pudo confirmar el comprobante/,
    );
    expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
    expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
    expect(
      screen.getByRole("button", { name: "Eliminar prueba" }),
    ).toBeDisabled();
  },
);
it.each([
  { actor_id: other },
  { request_key: other },
  { zone_id: other },
  { metadata_revision: "b".repeat(64) },
  { version: 2 },
  { created_at: "not-a-date" },
  { result: { ...deletion().result, id: other } },
])("rejects contradictory recovered receipt %j", async (change) => {
  service.deleteWithReceipt.mockRejectedValueOnce(new Error("lost"));
  service.getDeletionReceipt.mockResolvedValueOnce({
    ...deletion(),
    ...change,
  } as never);
  render(<Shell />);
  start("delete");
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar comprobante" }),
  );
  await screen.findByText(/No se pudo confirmar el comprobante/);
  expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
});
it.each([401, 403])(
  "retires the private receipt key after lookup access denial %s",
  async (status) => {
    service.deleteWithReceipt.mockRejectedValueOnce(new Error("lost"));
    service.getDeletionReceipt.mockRejectedValueOnce({ status });
    render(<Shell />);
    start("delete");
    await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
    fireEvent.click(
      screen.getByRole("button", { name: "Consultar comprobante" }),
    );
    await screen.findByRole("heading", { name: "Revisar acceso" });
    expect(
      screen.queryByLabelText("Clave del comprobante"),
    ).not.toBeInTheDocument();
    expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
  },
);
it("reserves a single receipt read and drops a late result after account change", async () => {
  service.deleteWithReceipt.mockRejectedValueOnce(new Error("lost"));
  const pending = deferred<never>();
  service.getDeletionReceipt.mockReturnValueOnce(pending.promise);
  const view = render(<Shell />);
  start("delete");
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  const button = screen.getByRole("button", { name: "Consultar comprobante" });
  act(() => {
    button.click();
    button.click();
  });
  expect(service.getDeletionReceipt).toHaveBeenCalledTimes(1);
  mockUser = other;
  view.rerender(<Shell />);
  await act(async () => pending.resolve(deletion() as never));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(onRefresh).not.toHaveBeenCalled();
});
it.each([undefined, () => "not-a-uuid"])(
  "fails before any write when secure UUID generation is unavailable",
  (value) => {
    Object.defineProperty(globalThis.crypto, "randomUUID", {
      configurable: true,
      writable: true,
      value,
    });
    render(<Shell />);
    fireEvent.click(screen.getByRole("button", { name: "Eliminar prueba" }));
    expect(
      screen.getByText(/No se pudo preparar una clave segura/),
    ).toBeInTheDocument();
    expect(service.deleteWithReceipt).not.toHaveBeenCalled();
    expect(zoneService.delete).not.toHaveBeenCalled();
  },
);
it("preserves the same request identity across an explicit retry of a known rejection", async () => {
  service.deleteWithReceipt.mockRejectedValueOnce({ status: 422 });
  render(<Shell />);
  start("delete");
  await screen.findByRole("heading", { name: "Revisa los datos de la zona" });
  fireEvent.click(screen.getByRole("button", { name: "Sí, eliminar zona" }));
  await screen.findByRole("heading", { name: "Resultado confirmado" });
  expect(service.deleteWithReceipt.mock.calls).toEqual([
    [id, target.metadata_revision, requestKey, mockUser],
    [id, target.metadata_revision, requestKey, mockUser],
  ]);
});

const journalKey = 'delivery360:pending-zone-deletion:v1:11111111-1111-4111-8111-111111111111';
const savedDeletion = {version: 1, actorId: '11111111-1111-4111-8111-111111111111',
  zoneId: id, metadataRevision: target.metadata_revision, requestKey};
it('persists identity before POST and clears only after its valid receipt', async () => {
  service.deleteWithReceipt.mockImplementationOnce(async () => {
    expect(JSON.parse(sessionStorage.getItem(journalKey)!)).toEqual(savedDeletion);
    return deletion();
  });
  render(<Shell />); start('delete'); await screen.findByText('Zona eliminada correctamente.');
  expect(sessionStorage.getItem(journalKey)).toBeNull();
});
it('recovers a lost response after remount without a second POST or automatic GET', async () => {
  service.deleteWithReceipt.mockRejectedValueOnce(new Error('lost'));
  const first = render(<Shell />); start('delete'); await screen.findByText(/No se pudo confirmar el resultado/);
  first.unmount(); render(<Shell />);
  expect(screen.getByText(/Se recuperó una solicitud pendiente/)).toBeInTheDocument();
  expect(screen.getByLabelText('Clave del comprobante')).toHaveValue(requestKey);
  expect(screen.getByRole('button', {name: 'Eliminar prueba', hidden: true})).toBeDisabled();
  expect(service.getDeletionReceipt).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', {name: 'Consultar comprobante'}));
  await screen.findByText(/El comprobante confirma/);
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1); expect(sessionStorage.getItem(journalKey)).toBeNull();
});
it.each([404, 500])('retains a recovered barrier on receipt HTTP %s', async status => {
  sessionStorage.setItem(journalKey, JSON.stringify(savedDeletion));
  service.getDeletionReceipt.mockRejectedValueOnce({status}); render(<Shell />);
  fireEvent.click(screen.getByRole('button', {name: 'Consultar comprobante'}));
  await waitFor(() => expect(service.getDeletionReceipt).toHaveBeenCalledTimes(1));
  expect(sessionStorage.getItem(journalKey)).not.toBeNull(); expect(service.deleteWithReceipt).not.toHaveBeenCalled();
  expect(screen.getByRole('button', {name: 'Guardar prueba', hidden: true})).toBeDisabled();
});
it('does not clear a recovered key for a contradictory receipt', async () => {
  sessionStorage.setItem(journalKey, JSON.stringify(savedDeletion));
  service.getDeletionReceipt.mockResolvedValueOnce({...deletion(), zone_id: other}); render(<Shell />);
  fireEvent.click(screen.getByRole('button', {name: 'Consultar comprobante'}));
  await screen.findByText(/No se pudo confirmar el comprobante/);
  expect(sessionStorage.getItem(journalKey)).not.toBeNull(); expect(screen.getByTestId('phase')).toHaveTextContent('uncertain');
});
it('hides pending identity from another account and restores it for its owner', () => {
  sessionStorage.setItem(journalKey, JSON.stringify(savedDeletion));
  const view = render(<Shell />); mockUser = other; view.rerender(<Shell />);
  expect(screen.queryByLabelText('Clave del comprobante')).not.toBeInTheDocument();
  mockUser = savedDeletion.actorId; view.rerender(<Shell />);
  expect(screen.getByLabelText('Clave del comprobante')).toHaveValue(requestKey);
  expect(service.getDeletionReceipt).not.toHaveBeenCalled();
});
it('retains a denied pending request for its owner after a new mount', async () => {
  sessionStorage.setItem(journalKey, JSON.stringify(savedDeletion));
  service.getDeletionReceipt.mockRejectedValueOnce({status: 403}); const first = render(<Shell />);
  fireEvent.click(screen.getByRole('button', {name: 'Consultar comprobante'}));
  await screen.findByText(/El acceso no permite continuar/); first.unmount(); render(<Shell />);
  expect(screen.getByTestId('phase')).toHaveTextContent('uncertain'); expect(service.deleteWithReceipt).not.toHaveBeenCalled();
});
it.each(['broken', 'quota', 'silent'])('sends no POST when storage is %s', mode => {
  render(<Shell />); fireEvent.click(screen.getByRole('button', {name: 'Eliminar prueba', hidden: true}));
  if (mode === 'broken') sessionStorage.setItem(journalKey, 'bad');
  else jest.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {if (mode === 'quota') throw Error('private detail');});
  fireEvent.click(screen.getByRole('button', {name: 'Sí, eliminar zona'}));
  expect(service.deleteWithReceipt).not.toHaveBeenCalled(); expect(screen.getByTestId('phase')).toHaveTextContent('storage-blocked');
  expect(screen.queryByText('private detail')).not.toBeInTheDocument(); jest.restoreAllMocks();
});
it('restores an in-flight reservation and ignores the old mounted response', async () => {
  const pending = deferred<ReturnType<typeof deletion>>(); service.deleteWithReceipt.mockReturnValueOnce(pending.promise);
  const first = render(<Shell />); start('delete'); first.unmount(); render(<Shell />);
  await act(async () => pending.resolve(deletion()));
  expect(screen.getByTestId('phase')).toHaveTextContent('uncertain'); expect(sessionStorage.getItem(journalKey)).not.toBeNull();
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
});
it('does not retain a definitively rejected deletion after remount', async () => {
  service.deleteWithReceipt.mockRejectedValueOnce({status: 422}); const first = render(<Shell />); start('delete');
  await screen.findByText(/La eliminación fue rechazada/); expect(sessionStorage.getItem(journalKey)).toBeNull();
  first.unmount(); render(<Shell />); expect(screen.getByTestId('phase')).toHaveTextContent('idle');
});

it("recovers an explicitly imported identity into the mounted controller without HTTP", async () => {
  render(<Shell />);
  act(() => importZoneDeletionRecovery(JSON.stringify(savedDeletion), mockUser));
  expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
  expect(screen.getByLabelText("Clave del comprobante")).toHaveValue(requestKey);
  expect(service.deleteWithReceipt).not.toHaveBeenCalled();
  expect(service.getDeletionReceipt).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", {name: "Consultar comprobante"}));
  await screen.findByText(/El comprobante confirma/);
  expect(service.getDeletionReceipt).toHaveBeenCalledWith(requestKey, mockUser);
  expect(sessionStorage.getItem(journalKey)).toBeNull();
});
it("ignores import notices for another account", () => {
  render(<Shell />);
  sessionStorage.setItem(journalKey, JSON.stringify(savedDeletion));
  act(() => window.dispatchEvent(new CustomEvent(ZONE_DELETION_IMPORTED, {detail: other})));
  expect(screen.getByTestId("phase")).toHaveTextContent("idle");
  expect(service.getDeletionReceipt).not.toHaveBeenCalled();
});
it("exports an uncertain request only on explicit action without another business call", async () => {
  Object.defineProperty(URL, "createObjectURL", {configurable: true, value: jest.fn(() => "blob:synthetic204")});
  Object.defineProperty(URL, "revokeObjectURL", {configurable: true, value: jest.fn()});
  const click = jest.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  service.deleteWithReceipt.mockRejectedValueOnce(Error("lost"));
  render(<Shell />); start("delete"); await screen.findByRole("heading", {name: "Revisar resultado pendiente"});
  const before = sessionStorage.getItem(journalKey);
  fireEvent.click(screen.getByRole("button", {name: "Guardar archivo de recuperación"}));
  expect(click).toHaveBeenCalledTimes(1);
  expect(sessionStorage.getItem(journalKey)).toBe(before);
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
  expect(service.getDeletionReceipt).not.toHaveBeenCalled();
  expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
  click.mockRestore();
});
it("keeps the request blocked and private when download preparation fails", async () => {
  Object.defineProperty(URL, "createObjectURL", {configurable: true, value: jest.fn(() => {throw Error("private path");})});
  service.deleteWithReceipt.mockRejectedValueOnce(Error("lost"));
  render(<Shell />); start("delete"); await screen.findByRole("heading", {name: "Revisar resultado pendiente"});
  fireEvent.click(screen.getByRole("button", {name: "Guardar archivo de recuperación"}));
  expect(await screen.findByText(/No se pudo preparar el archivo/)).not.toHaveTextContent("private path");
  expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
  expect(sessionStorage.getItem(journalKey)).not.toBeNull();
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
});

it("can query an imported actor UUID with equivalent casing using the current session identity", async () => {
  mockUser = "abcdef01-abcd-4abc-8abc-abcdef012345";
  service.getDeletionReceipt.mockResolvedValueOnce(deletion());
  render(<Shell />);
  act(() => importZoneDeletionRecovery(JSON.stringify({...savedDeletion,actorId:mockUser.toUpperCase()}),mockUser));
  fireEvent.click(screen.getByRole("button", {name: "Consultar comprobante"}));
  await screen.findByText(/El comprobante confirma/);
  expect(service.getDeletionReceipt).toHaveBeenCalledWith(requestKey,mockUser);
  expect(service.deleteWithReceipt).not.toHaveBeenCalled();
});
