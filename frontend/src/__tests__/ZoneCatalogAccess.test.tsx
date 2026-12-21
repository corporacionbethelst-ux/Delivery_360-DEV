import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import Catalog from "@/app/(dashboard)/manager/fleet/zones/page";
import Detail from "@/app/(dashboard)/manager/fleet/zones/[id]/page";
import { zoneService } from "@/services/zone.service";
import { zoneTariffService } from "@/services/zone-tariff.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { toast } from "@/lib/feedback";
const id = "123e4567-e89b-42d3-a456-426614174000";
const mockRouter = { push: jest.fn(), replace: jest.fn(), back: jest.fn() },
  mockReadTariff = jest.fn(),
  mockReadFactor = jest.fn();
let mockRole = "GERENTE",
  mockAuthenticated = true;
jest.mock("next/navigation", () => ({
  useRouter: () => mockRouter,
  useParams: () => ({ id: "123e4567-e89b-42d3-a456-426614174000" }),
}));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({
    isAuthenticated: mockAuthenticated,
    user: { id: "11111111-1111-4111-8111-111111111111", role: mockRole },
  }),
}));
jest.mock("@/services/zone.service", () => ({
  zoneService: {
    getAll: jest.fn(),
    getById: jest.fn(),
    create: jest.fn(),
    update: jest.fn(),
    delete: jest.fn(), deleteWithReceipt: jest.fn(), getDeletionReceipt: jest.fn(),
  },
}));
jest.mock("@/services/zone-tariff.service", () => ({
  zoneTariffService: { getMany: jest.fn() },
}));
jest.mock("@/components/zones/ZoneTariffEditor", () => ({
  ZoneTariffEditor: () => (
    <button onClick={() => mockReadTariff()}>
      Consultar tarifa independiente
    </button>
  ),
}));
jest.mock("@/components/zones/ZoneBonusFactorEditor", () => ({
  ZoneBonusFactorEditor: () => (
    <button onClick={() => mockReadFactor()}>
      Consultar factor independiente
    </button>
  ),
}));
jest.mock("@/lib/feedback", () => ({
  toast: { success: jest.fn() },
  showAlert: jest.fn(),
}));
const service = jest.mocked(zoneService),
  tariffs = jest.mocked(zoneTariffService);
const row = {
  metadata_revision: "a".repeat(64),
  id,
  name: "Centro",
  code: "CTR",
  description: null,
  estimated_time_min: 30,
  is_priority: false,
  is_active: true,
  color_hex: "#6b7280",
  center_lat: null,
  center_lng: null,
  riders_count: 0,
  active_orders_count: 0,
  created_at: "2026-01-01",
};
beforeEach(() => {
  sessionStorage.clear();
  let keyCounter = 0;
  Object.defineProperty(globalThis.crypto, "randomUUID", { configurable:true, writable:true, value:jest.fn(() => "00000000-0000-4000-8000-"+String(++keyCounter).padStart(12,"0")) });
  jest.clearAllMocks();
  mockRole = "GERENTE";
  mockAuthenticated = true;
  clearStoredTokens();
  storeTokens({
    access_token: "catalog197",
    refresh_token: "catalog-refresh197",
  });
  service.getAll.mockResolvedValue([row] as never);
  service.getById.mockResolvedValue(row as never);
  tariffs.getMany.mockResolvedValue({});
});
afterEach(() => clearStoredTokens());
it("allows Operator to consult the catalog while hiding unsupported creation and deletion", async () => {
  mockRole = "OPERADOR";
  render(<Catalog />);
  await screen.findByRole("article", { name: "Zona Centro" });
  expect(
    screen.queryByRole("button", { name: "Nueva Zona" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: /Eliminar zona/ }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Consultar" }));
  expect(mockRouter.push).toHaveBeenCalledWith("/manager/fleet/zones/" + id);
  expect(service.create).not.toHaveBeenCalled();
  expect(service.deleteWithReceipt).not.toHaveBeenCalled();
});
it("keeps Operator metadata read-only without disabling the independent tariff and factor read controls", async () => {
  mockRole = "OPERADOR";
  render(<Detail />);
  await screen.findByRole("heading", { name: "Consultar Zona: Centro" });
  expect(
    screen.queryByRole("button", { name: "Guardar Cambios" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Eliminar Zona" }),
  ).not.toBeInTheDocument();
  for (const input of screen.getAllByRole("textbox"))
    expect(input).toBeDisabled();
  for (const input of screen.getAllByRole("spinbutton"))
    expect(input).toBeDisabled();
  for (const input of screen.getAllByRole("switch"))
    expect(input).toBeDisabled();
  const tariff = screen.getByRole("button", {
      name: "Consultar tarifa independiente",
    }),
    factor = screen.getByRole("button", {
      name: "Consultar factor independiente",
    });
  expect(tariff).toBeEnabled();
  expect(factor).toBeEnabled();
  fireEvent.click(tariff);
  fireEvent.click(factor);
  expect(mockReadTariff).toHaveBeenCalledTimes(1);
  expect(mockReadFactor).toHaveBeenCalledTimes(1);
  expect(service.update).not.toHaveBeenCalled();
  expect(service.deleteWithReceipt).not.toHaveBeenCalled();
});
it.each(["GERENTE", "SUPERADMIN"])(
  "retains the existing metadata writer controls for %s",
  async (role) => {
    mockRole = role;
    render(<Detail />);
    await screen.findByRole("heading", { name: "Editar Zona: Centro" });
    expect(
      screen.getByRole("button", { name: "Guardar Cambios" }),
    ).toBeEnabled();
    expect(screen.getByRole("button", { name: "Eliminar Zona" })).toBeEnabled();
  },
);
it.each([null, {}, [{ ...row, name: null }], [row, row]])(
  "keeps the last valid catalog and private read errors after a malformed refresh %#",
  async (malformed) => {
    render(<Catalog />);
    await screen.findByRole("article", { name: "Zona Centro" });
    service.getAll.mockResolvedValueOnce(malformed as never);
    fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
    await screen.findByText(/No se pudo confirmar el catálogo/);
    expect(
      screen.getByRole("article", { name: "Zona Centro" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("No se encontraron zonas"),
    ).not.toBeInTheDocument();
  },
);
it("distinguishes a confirmed empty catalog from a failed read without exposing remote diagnostics", async () => {
  service.getAll.mockRejectedValueOnce(
    new Error("private-database-diagnostic"),
  );
  render(<Catalog />);
  await screen.findByText("Consulta no confirmada");
  expect(
    screen.queryByText(/private-database-diagnostic/),
  ).not.toBeInTheDocument();
  service.getAll.mockResolvedValueOnce([]);
  fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
  await screen.findByText("No se encontraron zonas");
  expect(screen.queryByText("Consulta no confirmada")).not.toBeInTheDocument();
});
it("keeps creation uncertain even when a manual catalog read later shows a matching code", async () => {
  service.create.mockRejectedValueOnce(new Error("private transport"));
  render(<Catalog />);
  await screen.findByRole("article", { name: "Zona Centro" });
  fireEvent.click(screen.getByRole("button", { name: "Nueva Zona" }));
  fireEvent.change(screen.getByLabelText("Nombre *"), {
    target: { value: "Nueva" },
  });
  fireEvent.change(screen.getByLabelText("Código *"), {
    target: { value: " nv " },
  });
  fireEvent.click(screen.getByRole("button", { name: "Crear Zona" }));
  await screen.findByRole("heading", {
    name: "Revisar resultado del registro",
  });
  expect(service.getAll).toHaveBeenCalledTimes(1);
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar catálogo manualmente" }),
  );
  service.getAll.mockResolvedValueOnce([
    ...[row],
    {
      ...row,
      id: "123e4567-e89b-42d3-a456-426614174001",
      name: "Nueva",
      code: "NV",
    },
  ] as never);
  fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
  await screen.findByRole("article", { name: "Zona Nueva" });
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar alta pendiente" }),
  );
  expect(screen.getByRole("dialog")).toHaveTextContent(
    "Encontrarlo no confirma quién lo creó",
  );
  expect(
    screen.queryByRole("button", { name: "Crear Zona" }),
  ).not.toBeInTheDocument();
  expect(service.create).toHaveBeenCalledTimes(1);
  expect(toast.success).not.toHaveBeenCalled();
});
it("never turns a confirmed POST into a retry when its catalog refresh fails", async () => {
  service.create.mockResolvedValueOnce({
    ...row,
    name: "Nueva",
    code: "NV",
  } as never);
  render(<Catalog />);
  await screen.findByRole("article");
  fireEvent.click(screen.getByRole("button", { name: "Nueva Zona" }));
  fireEvent.change(screen.getByLabelText("Nombre *"), {
    target: { value: "Nueva" },
  });
  fireEvent.change(screen.getByLabelText("Código *"), {
    target: { value: "NV" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Crear Zona" }));
  await screen.findByRole("heading", { name: "Zona registrada" });
  expect(service.getAll).toHaveBeenCalledTimes(1);
  service.getAll.mockRejectedValueOnce(new Error("private catalog"));
  fireEvent.click(screen.getByRole("button", { name: "Actualizar catálogo" }));
  await screen.findByText(/El registro continúa confirmado/);
  expect(
    screen.getByRole("heading", { name: "Zona registrada" }),
  ).toBeInTheDocument();
  expect(service.create).toHaveBeenCalledTimes(1);
  expect(
    screen.queryByRole("button", { name: "Crear Zona" }),
  ).not.toBeInTheDocument();
  expect(toast.success).toHaveBeenCalledTimes(1);
});
it("drops an old catalog response after credentials change", async () => {
  let finish!: (value: unknown) => void;
  service.getAll.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve as never;
    }),
  );
  render(<Catalog />);
  service.getAll.mockResolvedValueOnce([{ ...row, name: "Actual" }] as never);
  act(() =>
    storeTokens({
      access_token: "new-catalog197",
      refresh_token: "new-refresh197",
    }),
  );
  await screen.findByRole("article", { name: "Zona Actual" });
  await act(async () => finish([row]));
  expect(
    screen.queryByRole("article", { name: "Zona Centro" }),
  ).not.toBeInTheDocument();
});
it("retains a lost catalog deletion across filtering and reopening and keeps other writes blocked", async () => {
  service.deleteWithReceipt.mockRejectedValueOnce(new Error("private-delete"));
  render(<Catalog />);
  await screen.findByRole("article", { name: "Zona Centro" });
  fireEvent.click(screen.getByRole("button", { name: "Eliminar zona Centro" }));
  fireEvent.click(screen.getByRole("button", { name: "Sí, eliminar" }));
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  fireEvent.click(screen.getByRole("button", { name: "Entendido" }));
  expect(screen.getByRole("button", { name: "Nueva Zona" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Buscar zonas por nombre o código"), {
    target: { value: "no coincidence" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Revisar eliminación pendiente" }),
  );
  expect(screen.getByRole("dialog")).toHaveTextContent(id);
  expect(
    screen.queryByRole("button", { name: "Sí, eliminar" }),
  ).not.toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar ficha actual" }),
  );
  await screen.findByText(/Ficha consultada. Lo observado no demuestra/);
  expect(service.getById).toHaveBeenCalledWith(id);
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
  expect(toast.success).not.toHaveBeenCalled();
});
it("keeps a catalog deletion confirmed when a subsequent explicit catalog read fails", async () => {
  service.deleteWithReceipt.mockImplementationOnce(async (id, revision, requestKey, actorId) => ({version:1,request_key:requestKey,actor_id:actorId,zone_id:id,metadata_revision:revision,created_at:"2026-12-21T00:00:00Z",result:{id,message:"Zona eliminada exitosamente",metadata_revision:revision}}));
  render(<Catalog />);
  await screen.findByRole("article", { name: "Zona Centro" });
  fireEvent.click(screen.getByRole("button", { name: "Eliminar zona Centro" }));
  fireEvent.click(screen.getByRole("button", { name: "Sí, eliminar" }));
  await screen.findByText("Zona eliminada correctamente.");
  expect(service.getAll).toHaveBeenCalledTimes(1);
  service.getAll.mockRejectedValueOnce(new Error("private catalog"));
  fireEvent.click(screen.getByRole("button", { name: "Actualizar catálogo" }));
  await screen.findByText(/La eliminación sigue confirmada/);
  expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
  expect(
    screen.getByRole("heading", { name: "Resultado confirmado" }),
  ).toBeInTheDocument();
  expect(screen.queryByText("private catalog")).not.toBeInTheDocument();
});
it("freezes metadata after a lost save and keeps the barrier after a fresh explicit read", async () => {
  service.update.mockRejectedValueOnce(new Error("private save"));
  render(<Detail />);
  await screen.findByDisplayValue("Centro");
  fireEvent.change(screen.getByLabelText("Nombre de la Zona *"), {
    target: { value: "Cambios enviados" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Guardar Cambios" }));
  await screen.findByRole("heading", { name: "Revisar resultado pendiente" });
  service.getById.mockResolvedValueOnce({
    ...row,
    name: "Observado después",
  } as never);
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar ficha actual" }),
  );
  await screen.findByText(/Ficha consultada. Lo observado no demuestra/);
  expect(screen.getByDisplayValue("Observado después")).toBeDisabled();
  expect(service.update).toHaveBeenCalledTimes(1);
  expect(toast.success).not.toHaveBeenCalled();
});
it("retires an unconfirmed draft after write denial while retaining only its read-authorized source identity", async () => {
  service.update.mockRejectedValueOnce(
    Object.assign(new Error("private denial"), { status: 403 }),
  );
  render(<Detail />);
  await screen.findByDisplayValue("Centro");
  fireEvent.change(screen.getByLabelText("Nombre de la Zona *"), {
    target: { value: "Borrador privado" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Guardar Cambios" }));
  await screen.findByRole("heading", { name: "Revisar acceso" });
  expect(
    screen.queryByDisplayValue("Borrador privado"),
  ).not.toBeInTheDocument();
  expect(screen.getByLabelText("Nombre de la Zona *")).toBeDisabled();
  expect(service.update).toHaveBeenCalledTimes(1);
});
