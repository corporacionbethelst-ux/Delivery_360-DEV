import React from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import ScopedShifts from "@/components/shifts/ShiftWorkspace";
import { useAuthStore } from "@/stores/authStore";
import { storeTokens, clearStoredTokens } from "@/lib/auth-session";
import { shiftWorkflow } from "@/services/shift-workflow.service";
import { riderService } from "@/services/rider.service";
import { checkedShift, readShiftIntent } from "@/lib/shift-workflow";
import { credentials, profile, deferred } from "../../test-utils/realtime";
jest.mock("@/services/shift-workflow.service", () => ({
  shiftWorkflow: {
    page: jest.fn(),
    one: jest.fn(),
    schedule: jest.fn(),
    change: jest.fn(),
  },
}));
jest.mock("@/services/rider.service", () => ({
  riderService: { getAll: jest.fn() },
}));
jest.mock("@/lib/feedback", () => ({
  toast: { success: jest.fn(), info: jest.fn() },
}));
const row = checkedShift({
  id: "s",
  rider_id: "r",
  rider_name: "Rider confirmado",
  status: "PLANIFICADO",
  start_time: "2026-11-28T12:00:00Z",
  end_time: "2026-11-28T20:00:00Z",
});
const page = jest.mocked(shiftWorkflow.page),
  one = jest.mocked(shiftWorkflow.one),
  schedule = jest.mocked(shiftWorkflow.schedule),
  change = jest.mocked(shiftWorkflow.change),
  riders = jest.mocked(riderService.getAll);
beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  storeTokens(credentials);
  useAuthStore.setState({
    user: profile,
    isAuthenticated: true,
    sessionRevision: 1,
  });
  jest.resetAllMocks();
  page.mockResolvedValue([row]);
  one.mockResolvedValue(row);
  schedule.mockResolvedValue(row);
  riders.mockResolvedValue([
    { id: "r", first_name: "Rider", last_name: "confirmado", status: "ACTIVO" },
  ] as never);
});
afterEach(async () => {
  await act(async () => {});
  cleanup();
  clearStoredTokens();
});
async function fill() {
  await waitFor(() =>
    expect(
      screen.getByRole("combobox", { name: "Repartidor del turno" }),
    ).toBeEnabled(),
  );
  fireEvent.change(
    screen.getByRole("combobox", { name: "Repartidor del turno" }),
    { target: { value: "r" } },
  );
  fireEvent.change(screen.getByLabelText("Inicio en Venezuela"), {
    target: { value: "2026-11-28T08:00" },
  });
  fireEvent.change(screen.getByLabelText("Fin en Venezuela"), {
    target: { value: "2026-11-28T16:00" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Revisar programación" }));
  return await screen.findByRole("dialog", { name: "Confirmar programación" });
}
it.each(["SUPERADMIN", "GERENTE", "OPERADOR"] as const)(
  "loads the real catalog for verified %s",
  async (role) => {
    useAuthStore.setState({ user: { ...profile, role } });
    render(<ScopedShifts mode="list" />);
    expect(
      await screen.findByRole("article", { name: "Turno s" }),
    ).toHaveTextContent("Rider confirmado");
    expect(screen.getByRole("link", { name: "Nuevo turno" })).toHaveAttribute(
      "href",
      "/operator/shifts/new",
    );
    expect(screen.getByRole("article")).toHaveTextContent("28/11/2026, 08:00");
  },
);
it.each(["CLIENTE", "AUDITOR", "REPARTIDOR"] as const)(
  "does not mount private reads for %s",
  (role) => {
    useAuthStore.setState({ user: { ...profile, role } });
    render(<ScopedShifts mode="new" />);
    expect(riders).not.toHaveBeenCalled();
    expect(page).not.toHaveBeenCalled();
  },
);
it.each([
  { user: null, isAuthenticated: false },
  { user: { ...profile, is_active: false }, isAuthenticated: true },
])("does not load unverified/disabled accounts %#", (auth) => {
  useAuthStore.setState(auth);
  render(<ScopedShifts mode="list" />);
  expect(page).not.toHaveBeenCalled();
});
it("does not turn initial failure into a fake empty catalog and does not leak raw exceptions", async () => {
  page.mockRejectedValueOnce(Error("PRIVATE_DETAILS"));
  render(<ScopedShifts mode="list" />);
  const modal = await screen.findByRole("dialog");
  expect(modal).not.toHaveTextContent("PRIVATE_DETAILS");
  fireEvent.click(within(modal).getByRole("button", { name: "Cerrar" }));
  expect(
    screen.queryByText("Esta página no contiene turnos."),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
  expect(await screen.findByRole("article")).toHaveTextContent(
    "Rider confirmado",
  );
});
it("retains a successful page on transient failure, clears it on 403 and recovers only by authorized GET", async () => {
  render(<ScopedShifts mode="list" />);
  await screen.findByRole("article");
  page.mockRejectedValueOnce(Error("offline"));
  fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Cerrar",
    }),
  );
  expect(screen.getByRole("article")).toBeInTheDocument();
  page.mockRejectedValueOnce(Object.assign(Error("secret"), { status: 403 }));
  fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
  const modal = await screen.findByRole("dialog");
  expect(
    screen.queryByRole("article", { hidden: true }),
  ).not.toBeInTheDocument();
  fireEvent.click(
    within(modal).getByRole("button", { name: "Consultar de nuevo" }),
  );
  expect(await screen.findByRole("article")).toBeInTheDocument();
});
it("uses server status and page offsets and explicitly searches only the current page", async () => {
  page.mockResolvedValueOnce(
    Array.from({ length: 50 }, (_, i) => ({ ...row, id: "s" + i })),
  );
  render(<ScopedShifts mode="list" />);
  await screen.findByRole("article", { name: "Turno s0" });
  fireEvent.change(
    screen.getByRole("textbox", { name: "Buscar en esta página" }),
    { target: { value: "no-match" } },
  );
  expect(page).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole("article")).not.toBeInTheDocument();
  fireEvent.change(
    screen.getByRole("textbox", { name: "Buscar en esta página" }),
    { target: { value: "" } },
  );
  fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
  await waitFor(() => expect(page).toHaveBeenLastCalledWith({ offset: 50 }));
  await screen.findByRole("article", { name: "Turno s" });
  fireEvent.change(screen.getByRole("combobox", { name: "Estado del turno" }), {
    target: { value: "INCOMPLETO" },
  });
  await waitFor(() =>
    expect(page).toHaveBeenLastCalledWith({ offset: 0, status: "INCOMPLETO" }),
  );
});
it("retires older responses when a server filter changes", async () => {
  const old = deferred<(typeof row)[]>();
  page.mockReturnValueOnce(old.promise);
  render(<ScopedShifts mode="list" />);
  page.mockResolvedValueOnce([{ ...row, id: "new", status: "ACTIVO" }]);
  fireEvent.change(screen.getByRole("combobox", { name: "Estado del turno" }), {
    target: { value: "ACTIVO" },
  });
  await screen.findByRole("article", { name: "Turno new" });
  await act(async () => old.resolve([row]));
  expect(
    screen.queryByRole("article", { name: "Turno s" }),
  ).not.toBeInTheDocument();
});
it("preserves a draft on metadata refresh and clears it on a verified account change", async () => {
  render(<ScopedShifts mode="new" />);
  await waitFor(() => expect(riders).toHaveBeenCalledTimes(1));
  fireEvent.change(screen.getByLabelText("Notas del turno"), {
    target: { value: "draft" },
  });
  await act(async () => {
    useAuthStore.setState({ user: { ...profile, first_name: "metadata" } });
  });
  expect(screen.getByLabelText("Notas del turno")).toHaveValue("draft");
  expect(riders).toHaveBeenCalledTimes(1);
  await act(async () => {
    useAuthStore.setState({
      user: { ...profile, id: "next" },
      sessionRevision: 2,
    });
  });
  expect(screen.getByLabelText("Notas del turno")).toHaveValue("");
  expect(riders).toHaveBeenCalledTimes(2);
});
it("requires a central reviewed schedule and submits its Caracas interpretation once", async () => {
  render(<ScopedShifts mode="new" />);
  const modal = await fill();
  expect(schedule).not.toHaveBeenCalled();
  expect(modal).toHaveTextContent("28/11/2026, 08:00");
  fireEvent.click(
    within(modal).getByRole("button", { name: "Enviar programación" }),
  );
  expect(
    await screen.findByRole("region", { name: "Turno confirmado" }),
  ).toHaveTextContent("Turno confirmado por el servidor");
  expect(schedule).toHaveBeenCalledTimes(1);
  expect(schedule).toHaveBeenCalledWith(
    {
      rider_id: "r",
      start_time: "2026-11-28T12:00:00.000Z",
      end_time: "2026-11-28T20:00:00.000Z",
    },
    expect.stringMatching(/^[a-f0-9]{32}$/),
  );
  expect(readShiftIntent(profile.id).intent).toBeNull();
});
it("keeps an uncertain creation blocked across reload, consults candidates without replay and requires explicit reminder closure", async () => {
  schedule.mockRejectedValueOnce(Error("lost reply"));
  const first = render(<ScopedShifts mode="new" />);
  const review = await fill();
  fireEvent.click(
    within(review).getByRole("button", { name: "Enviar programación" }),
  );
  const error = await screen.findByRole("dialog", {
    name: "Revisa la programación",
  });
  expect(error).not.toHaveTextContent("lost reply");
  fireEvent.click(within(error).getByRole("button", { name: "Cerrar" }));
  expect(
    await screen.findByRole("region", {
      name: "Solicitud pendiente de revisión",
    }),
  ).toBeInTheDocument();
  expect(schedule.mock.calls[0][1]).toBe(
    readShiftIntent(profile.id).intent?.key,
  );
  first.unmount();
  render(<ScopedShifts mode="new" />);
  await screen.findByRole("region", {
    name: "Solicitud pendiente de revisión",
  });
  expect(schedule).toHaveBeenCalledTimes(1);
  expect(screen.queryByRole("form")).not.toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar posibles coincidencias" }),
  );
  expect(
    await screen.findByRole("link", { name: "Revisar coincidencia s" }),
  ).toHaveAttribute("href", "/operator/shifts/s");
  expect(schedule).toHaveBeenCalledTimes(1);
  fireEvent.click(
    screen.getByRole("button", { name: "Cerrar recordatorio tras revisar" }),
  );
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Ya revisé; cerrar recordatorio",
    }),
  );
  expect(
    await screen.findByRole("form", { name: "Programación de turno" }),
  ).toBeInTheDocument();
  expect(schedule).toHaveBeenCalledTimes(1);
});
it("does not send a confirmed old draft after raw credentials change", async () => {
  render(<ScopedShifts mode="new" />);
  const modal = await fill();
  localStorage.setItem("access_token", "new-owner");
  localStorage.setItem("refresh_token", "new-refresh");
  fireEvent.click(
    within(modal).getByRole("button", { name: "Enviar programación" }),
  );
  expect(schedule).not.toHaveBeenCalled();
});
it("does not duplicate a creation when its confirmation is clicked twice", async () => {
  const gate = deferred<typeof row>();
  schedule.mockReturnValueOnce(gate.promise);
  render(<ScopedShifts mode="new" />);
  const modal = await fill(),
    send = within(modal).getByRole("button", { name: "Enviar programación" });
  fireEvent.click(send);
  fireEvent.click(send);
  expect(schedule).toHaveBeenCalledTimes(1);
  await act(async () => gate.resolve(row));
});
it("does not offer active cancellation and treats missing attendance as unknown", async () => {
  one.mockResolvedValue({
    ...row,
    status: "ACTIVO",
    check_in_at: "2026-11-28T12:10:00Z",
  });
  render(<ScopedShifts mode="detail" id="s" />);
  await screen.findByRole("region", { name: "Turno consultado" });
  expect(
    screen.queryByRole("button", { name: "Cancelar turno" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Finalizar turno" }),
  ).toBeInTheDocument();
  expect(screen.getByText("No informado")).toBeInTheDocument();
});
it("rechecks changed state before a write and refuses the stale confirmation", async () => {
  render(<ScopedShifts mode="detail" id="s" />);
  fireEvent.click(await screen.findByRole("button", { name: "Iniciar turno" }));
  one.mockResolvedValueOnce({ ...row, status: "CANCELADO" });
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Confirmar cambio",
    }),
  );
  expect(await screen.findByRole("dialog")).toHaveTextContent(
    "El turno cambió",
  );
  expect(change).not.toHaveBeenCalled();
});
it("recovers a lost transition response by GET and never repeats PATCH", async () => {
  render(<ScopedShifts mode="detail" id="s" />);
  fireEvent.click(await screen.findByRole("button", { name: "Iniciar turno" }));
  change.mockRejectedValueOnce(Error("PRIVATE"));
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Confirmar cambio",
    }),
  );
  const error = await screen.findByRole("dialog");
  expect(error).not.toHaveTextContent("PRIVATE");
  fireEvent.click(within(error).getByRole("button", { name: "Cerrar" }));
  expect(screen.getByRole("button", { name: "Iniciar turno" })).toBeDisabled();
  one.mockResolvedValueOnce({
    ...row,
    status: "ACTIVO",
    check_in_at: "2026-11-28T12:10:00Z",
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Consultar estado actual" }),
  );
  expect(
    await screen.findByRole("button", { name: "Finalizar turno" }),
  ).toBeEnabled();
  expect(change).toHaveBeenCalledTimes(1);
});
it("hides the prior detail after a denied transition", async () => {
  render(<ScopedShifts mode="detail" id="s" />);
  fireEvent.click(await screen.findByRole("button", { name: "Iniciar turno" }));
  change.mockRejectedValueOnce(Object.assign(Error("denied"), { status: 403 }));
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Confirmar cambio",
    }),
  );
  await screen.findByRole("dialog");
  expect(
    screen.queryByRole("region", { name: "Turno consultado", hidden: true }),
  ).not.toBeInTheDocument();
});
it("blocks creation when the recovery reminder cannot be preserved", async () => {
  render(<ScopedShifts mode="new" />);
  const modal = await fill();
  const save = jest
    .spyOn(Storage.prototype, "setItem")
    .mockImplementationOnce(() => {
      throw Error("PRIVATE_STORAGE_FAILURE");
    });
  try {
    fireEvent.click(
      within(modal).getByRole("button", { name: "Enviar programación" }),
    );
    const error = await screen.findByRole("dialog", {
      name: "Revisa la programación",
    });
    expect(error).not.toHaveTextContent("PRIVATE_STORAGE_FAILURE");
    expect(schedule).not.toHaveBeenCalled();
  } finally {
    save.mockRestore();
  }
});
it("retains a malformed reminder for explicit review instead of treating it as no pending request", async () => {
  sessionStorage.setItem(
    "delivery360-shift-create-v1:" + profile.id,
    "bad-json",
  );
  render(<ScopedShifts mode="new" />);
  expect(
    await screen.findByRole("region", {
      name: "Solicitud pendiente de revisión",
    }),
  ).toBeInTheDocument();
  expect(screen.queryByRole("form")).not.toBeInTheDocument();
  expect(schedule).not.toHaveBeenCalled();
});
it("never reads or removes a different owner reminder", async () => {
  const foreign = "foreign-private-marker";
  sessionStorage.setItem("delivery360-shift-create-v1:other", foreign);
  render(<ScopedShifts mode="new" />);
  const modal = await fill();
  fireEvent.click(
    within(modal).getByRole("button", { name: "Enviar programación" }),
  );
  await screen.findByRole("region", { name: "Turno confirmado" });
  expect(sessionStorage.getItem("delivery360-shift-create-v1:other")).toBe(
    foreign,
  );
});
