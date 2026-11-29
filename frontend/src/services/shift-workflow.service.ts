import { api } from "@/lib/api";
import { capturePrivateTask } from "@/lib/private-task";
import {
  checkedShift,
  SHIFT_STATES,
  shiftActions,
  verifyScheduled,
  verifyTransition,
  type ShiftPlan,
  type ShiftRecord,
  type ShiftAction,
  type ShiftState,
} from "@/lib/shift-workflow";

export const shiftWorkflow = {
  async page({
    offset = 0,
    status,
    rider_id,
  }: { offset?: number; status?: ShiftState; rider_id?: string } = {}): Promise<
    ShiftRecord[]
  > {
    if (!Number.isSafeInteger(offset) || offset < 0)
      throw Error("Página inválida");
    const task = capturePrivateTask(),
      query = new URLSearchParams({ limit: "50", offset: String(offset) });
    if (status && !SHIFT_STATES.includes(status))
      throw Error("Estado inválido");
    if (status) query.set("status", status);
    if (rider_id) query.set("rider_id", rider_id);
    const response = await api.get<unknown>(`/shifts?${query}`);
    task.assertCurrent();
    if (!Array.isArray(response) || response.length > 50)
      throw Error("Página de turnos no verificable");
    const rows = response.map((v) => checkedShift(v));
    if (
      new Set(rows.map((r) => r.id)).size !== rows.length ||
      rows.some(
        (r) =>
          (status && r.status !== status) ||
          (rider_id && r.rider_id !== rider_id),
      )
    )
      throw Error("Página de turnos contradictoria");
    return rows;
  },
  async one(id: string): Promise<ShiftRecord> {
    if (typeof id !== "string" || !id.trim()) throw Error("Turno requerido");
    const task = capturePrivateTask();
    const result = await api.get<unknown>(`/shifts/${encodeURIComponent(id)}`);
    task.assertCurrent();
    return checkedShift(result, id);
  },
  async receipt(requestKey: string, ownerId: string): Promise<ShiftRecord> {
    const uuid =
      /^(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$/i;
    if (
      typeof requestKey !== "string" ||
      !uuid.test(requestKey) ||
      typeof ownerId !== "string" ||
      !ownerId.trim()
    )
      throw Error("Solicitud no verificable");
    const task = capturePrivateTask();
    const response = await api.get<unknown>(
      `/shifts/creation-requests/${encodeURIComponent(requestKey)}`,
    );
    task.assertCurrent();
    if (!response || typeof response !== "object" || Array.isArray(response))
      throw Error("Comprobante no verificable");
    const value = response as Record<string, unknown>;
    if (
      value.actor_id !== ownerId ||
      typeof value.request_key !== "string" ||
      !uuid.test(value.request_key) ||
      value.request_key.replace(/-/g, "").toLowerCase() !==
        requestKey.replace(/-/g, "").toLowerCase() ||
      typeof value.shift_id !== "string" ||
      !value.shift_id.trim()
    )
      throw Error("Comprobante de otra solicitud o cuenta");
    // The current state/schedule may have changed after the original creation.
    // The receipt proves identity, not that the original form is still current.
    return checkedShift(value.shift, value.shift_id);
  },
  async schedule(plan: ShiftPlan, requestKey?: string): Promise<ShiftRecord> {
    if (
      requestKey !== undefined &&
      !/^(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$/i.test(
        requestKey,
      )
    )
      throw Error("Clave de programación inválida");
    if (
      typeof plan.rider_id !== "string" ||
      !plan.rider_id.trim() ||
      !Number.isFinite(Date.parse(plan.start_time)) ||
      !Number.isFinite(Date.parse(plan.end_time)) ||
      Date.parse(plan.end_time) <= Date.parse(plan.start_time) ||
      Date.parse(plan.end_time) - Date.parse(plan.start_time) > 86400000 ||
      (plan.notes !== undefined &&
        (typeof plan.notes !== "string" || Array.from(plan.notes).length > 500))
    )
      throw Error("Programación inválida");
    const task = capturePrivateTask();
    const payload = {
      rider_id: plan.rider_id,
      start_time: plan.start_time,
      end_time: plan.end_time,
      ...(plan.notes === undefined ? {} : { notes: plan.notes }),
    };
    const result =
      requestKey === undefined
        ? await api.post<unknown>("/shifts", payload)
        : await api.post<unknown>("/shifts", payload, {
            headers: { "Idempotency-Key": requestKey },
          });
    task.assertCurrent();
    const row = checkedShift(result);
    verifyScheduled(row, plan);
    return row;
  },
  async change(
    original: ShiftRecord,
    action: ShiftAction,
  ): Promise<ShiftRecord> {
    if (!shiftActions(original).includes(action))
      throw Error("Transición no disponible");
    const task = capturePrivateTask();
    const result = await api.patch<unknown>(
      `/shifts/${encodeURIComponent(original.id)}/${action}`,
    );
    task.assertCurrent();
    const row = checkedShift(result, original.id);
    verifyTransition(row, original, action);
    return row;
  },
};
