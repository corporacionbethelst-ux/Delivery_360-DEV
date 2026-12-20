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
  zoneService: { update: jest.fn(), delete: jest.fn(), getById: jest.fn() },
}));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn() } }));
const id = "123e4567-e89b-42d3-a456-426614174000",
  other = "123e4567-e89b-42d3-a456-426614174001";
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
function Shell({ catalog = false, missingRevision = false }: { catalog?: boolean; missingRevision?: boolean }) {
  const [selected, setSelected] = useState({ ...target, metadata_revision: missingRevision ? undefined : target.metadata_revision });
  const c = useZoneMutation({
    onRecord: (record) => { onRecord(record); setSelected({id:record.id, name:record.name, metadata_revision:record.metadata_revision}); },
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
  jest.clearAllMocks();
  clearStoredTokens();
  storeTokens({ access_token: "synthetic198", refresh_token: "refresh198" });
  mockRole = "GERENTE";
  mockUser = "11111111-1111-4111-8111-111111111111";
  mockAuthenticated = true;
  service.update.mockResolvedValue(row as never);
  service.delete.mockResolvedValue({
    id,
    message: "Zona eliminada exitosamente",
    metadata_revision: "a".repeat(64),
  });
  service.getById.mockResolvedValue(row as never);
  onRefresh.mockResolvedValue(true);
});
afterEach(() => clearStoredTokens());
it.each(["update", "delete"] as const)(
  "reserves a single same-tick %s and does not read or navigate automatically",
  async (kind) => {
    const pending = deferred<never>();
    service[kind].mockReturnValueOnce(pending.promise);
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
    expect(service[kind]).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("button", {
        name: kind === "update" ? "Guardando..." : "Eliminando...",
      }),
    ).toBeDisabled();
    await act(async () =>
      pending.resolve(
        (kind === "update"
          ? row
          : {
              id,
              message: "Zona eliminada exitosamente",
              metadata_revision: "a".repeat(64),
            }) as never,
      ),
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
    service[kind].mockRejectedValueOnce(
      new Error("private transport diagnostic"),
    );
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
    expect(service[kind]).toHaveBeenCalledTimes(1);
    expect(toast.success).not.toHaveBeenCalled();
  },
);
it.each(["update", "delete"] as const)(
  "does not accept a contradictory %s receipt",
  async (kind) => {
    service[kind].mockResolvedValueOnce(
      (kind === "update"
        ? { ...row, code: "OTHER" }
        : {
            id: other,
            message: "Zona eliminada exitosamente",
            metadata_revision: "a".repeat(64),
          }) as never,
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
    service.delete.mockRejectedValueOnce(
      Object.assign(new Error("private"), { status }),
    );
    render(<Shell />);
    start("delete");
    await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
    expect(service.delete).toHaveBeenCalledTimes(1);
    expect(toast.success).not.toHaveBeenCalled();
  },
);
it.each([404, 500])(
  "does not turn a recovery GET %s into a deletion receipt",
  async (status) => {
    service.delete.mockRejectedValueOnce(new Error("lost"));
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
    expect(service.delete).toHaveBeenCalledTimes(1);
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
    expect(service.delete).toHaveBeenCalledTimes(1);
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
  expect(service.delete).toHaveBeenCalledTimes(1);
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
    expect(service.delete).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  },
);
it("does not send operations without an authenticated session", () => {
  mockAuthenticated = false;
  render(<Shell />);
  fireEvent.click(screen.getByRole("button", { name: "Guardar prueba" }));
  fireEvent.click(screen.getByRole("button", { name: "Eliminar prueba" }));
  expect(service.update).not.toHaveBeenCalled();
  expect(service.delete).not.toHaveBeenCalled();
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
    service[kind].mockRejectedValueOnce({ status: 409, code: "ZONE_METADATA_CONFLICT" });
    service.getById.mockResolvedValueOnce({ ...row, metadata_revision: "b".repeat(64) } as never);
    render(<Shell />);
    start(kind);
    await screen.findByRole("heading", { name: "La zona cambió" });
    expect(service[kind]).toHaveBeenCalledTimes(1);
    expect(service.getById).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Guardar prueba", hidden: true })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Consultar ficha actual" }));
    await waitFor(() => expect(screen.getByTestId("phase")).toHaveTextContent("idle"));
    expect(onRecord).toHaveBeenCalledWith(expect.objectContaining({ metadata_revision: "b".repeat(64) }));
    expect(service[kind]).toHaveBeenCalledTimes(1);
    expect(toast.success).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Guardar prueba", hidden: true })).toBeEnabled();
    if(kind === "delete") service.delete.mockResolvedValueOnce({id, message:"Zona eliminada exitosamente", metadata_revision:"b".repeat(64)});
    start(kind);
    await screen.findByRole("heading", {name:"Resultado confirmado"});
    expect(service[kind]).toHaveBeenCalledTimes(2);
    if(kind === "update") expect(service.update).toHaveBeenLastCalledWith(id, payload, "b".repeat(64));
    else expect(service.delete).toHaveBeenLastCalledWith(id, "b".repeat(64));
  },
);
it.each(["update", "delete"] as const)(
  "keeps an untyped %s 409 uncertain even after a valid read",
  async (kind) => {
    service[kind].mockRejectedValueOnce({ status: 409, code: "OTHER_CONFLICT" });
    render(<Shell />); start(kind);
    await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
    fireEvent.click(screen.getByRole("button", { name: "Consultar ficha actual" }));
    await waitFor(() => expect(onRecord).toHaveBeenCalledTimes(1));
    expect(screen.getByTestId("phase")).toHaveTextContent("uncertain");
    expect(service[kind]).toHaveBeenCalledTimes(1);
  },
);
it.each(["update", "delete"] as const)(
  "does not unblock a %s conflict when the refreshed revision is missing",
  async (kind) => {
    service[kind].mockRejectedValueOnce({ status: 409, code: "ZONE_METADATA_CONFLICT" });
    const { metadata_revision: _revision, ...legacy } = row;
    service.getById.mockResolvedValueOnce(legacy as never);
    render(<Shell />); start(kind);
    await screen.findByRole("heading", { name: "La zona cambió" });
    fireEvent.click(screen.getByRole("button", { name: "Consultar ficha actual" }));
    await waitFor(() => expect(service.getById).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getByRole("button", { name: "Consultar ficha actual" })).toBeEnabled());
    expect(screen.getByTestId("phase")).toHaveTextContent("conflict");
    expect(onRecord).not.toHaveBeenCalled();
    expect(service[kind]).toHaveBeenCalledTimes(1);
  },
);
it("rejects a deletion receipt for another revision", async () => {
  service.delete.mockResolvedValueOnce({ id, message: "Zona eliminada exitosamente", metadata_revision: "b".repeat(64) });
  render(<Shell />); start("delete");
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  expect(toast.success).not.toHaveBeenCalled();
});
it("rejects an update acknowledgement without a revision", async () => {
  const { metadata_revision: _revision, ...legacy } = row;
  service.update.mockResolvedValueOnce(legacy as never);
  render(<Shell />); start("update");
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  expect(toast.success).not.toHaveBeenCalled();
});

it.each(["update", "delete"] as const)("does not send %s without a loaded revision", async kind => {
  render(<Shell missingRevision />); start(kind);
  await screen.findByRole("heading", {name:"Consultar ficha compatible"});
  expect(service.update).not.toHaveBeenCalled(); expect(service.delete).not.toHaveBeenCalled();
  expect(toast.success).not.toHaveBeenCalled();
});
it("requires a fresh explicit action after a 428 compatibility rejection", async () => {
  service.update.mockRejectedValueOnce({status:428});
  render(<Shell />); start("update");
  await screen.findByRole("heading", {name:"Consultar ficha compatible"});
  fireEvent.click(screen.getByRole("button", {name:"Consultar ficha actual"}));
  await waitFor(() => expect(screen.getByTestId("phase")).toHaveTextContent("idle"));
  expect(service.update).toHaveBeenCalledTimes(1);
  expect(toast.success).not.toHaveBeenCalled();
});
