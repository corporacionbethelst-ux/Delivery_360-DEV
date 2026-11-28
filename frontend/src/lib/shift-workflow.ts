import { normalizeTrackingTimestamp } from "@/lib/realtime-client";

export const SHIFT_STATES = [
  "PLANIFICADO",
  "ACTIVO",
  "FINALIZADO",
  "CANCELADO",
  "INCOMPLETO",
] as const;
export type ShiftState = (typeof SHIFT_STATES)[number];
export interface ShiftRecord {
  id: string;
  rider_id: string;
  status: ShiftState;
  start_time: string;
  end_time: string | null;
  check_in_at: string | null;
  check_out_at: string | null;
  rider_name: string | null;
  zone: string | null;
  notes: string | null;
}
export interface ShiftPlan {
  rider_id: string;
  start_time: string;
  end_time: string;
  notes?: string;
}
const object = (v: unknown): Record<string, unknown> => {
  if (!v || typeof v !== "object" || Array.isArray(v))
    throw Error("Respuesta de turno inválida");
  return v as Record<string, unknown>;
};
const id = (v: unknown): string => {
  if (typeof v !== "string" || !v.trim() || v.length > 200)
    throw Error("Identidad de turno inválida");
  return v;
};
const optionalText = (v: unknown): string | null => {
  if (v == null) return null;
  if (typeof v !== "string") throw Error("Texto de turno inválido");
  return v;
};
const stamp = (v: unknown): string | null => {
  if (v == null) return null;
  const normalized = normalizeTrackingTimestamp(v);
  if (!normalized) throw Error("Fecha de turno inválida");
  return new Date(normalized).toISOString();
};
export function checkedShift(value: unknown, expectedId?: string): ShiftRecord {
  const row = object(value),
    key = id(row.id),
    start = stamp(row.start_time);
  if (
    (expectedId !== undefined && key !== expectedId) ||
    !start ||
    !SHIFT_STATES.includes(row.status as ShiftState)
  )
    throw Error("Turno recibido no verificable");
  return {
    id: key,
    rider_id: id(row.rider_id),
    status: row.status as ShiftState,
    start_time: start,
    end_time: stamp(row.end_time),
    check_in_at: stamp(row.check_in_at),
    check_out_at: stamp(row.check_out_at),
    rider_name: optionalText(row.rider_name),
    zone: optionalText(row.zone),
    notes: optionalText(row.notes),
  };
}
export function shiftDate(value: string | null): string {
  return value
    ? new Date(value).toLocaleString("es-VE", {
        timeZone: "America/Caracas",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : "No informado";
}
/** datetime-local is explicitly interpreted as Venezuela, independently of the device timezone. */
export function caracasSchedule(value: string): string {
  if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(value) || value.startsWith("0000"))
    throw Error("Indica una fecha y hora válidas de Venezuela.");
  const date = new Date(value + "-04:00");
  if (
    !Number.isFinite(date.getTime()) ||
    new Date(date.getTime() - 14400000).toISOString().slice(0, 16) !== value
  )
    throw Error("Indica una fecha y hora válidas de Venezuela.");
  return date.toISOString();
}
export function shiftPlan(
  riderId: string,
  start: string,
  end: string,
  notes: string,
): ShiftPlan {
  if (!riderId) throw Error("Selecciona un repartidor del catálogo.");
  const from = caracasSchedule(start),
    to = caracasSchedule(end),
    duration = Date.parse(to) - Date.parse(from);
  if (duration <= 0 || duration > 86400000)
    throw Error("El turno debe durar más de cero y como máximo 24 horas.");
  const text = notes.trim();
  if (Array.from(text).length > 500)
    throw Error("Las notas admiten hasta 500 caracteres.");
  return {
    rider_id: riderId,
    start_time: from,
    end_time: to,
    ...(text ? { notes: text } : {}),
  };
}
export function verifyScheduled(row: ShiftRecord, plan: ShiftPlan): void {
  if (
    row.rider_id !== plan.rider_id ||
    row.status !== "PLANIFICADO" ||
    Date.parse(row.start_time) !== Date.parse(plan.start_time) ||
    !row.end_time ||
    Date.parse(row.end_time) !== Date.parse(plan.end_time) ||
    (row.notes || "") !== (plan.notes || "") ||
    row.check_in_at ||
    row.check_out_at
  )
    throw Error("No se pudo verificar el turno creado");
}
export type ShiftAction = "start" | "end" | "cancel";
export function shiftActions(row: ShiftRecord): ShiftAction[] {
  if (row.status === "ACTIVO") return ["end"];
  return row.status === "PLANIFICADO" || row.status === "INCOMPLETO"
    ? ["start", "cancel"]
    : [];
}
export function verifyTransition(
  row: ShiftRecord,
  original: ShiftRecord,
  action: ShiftAction,
): void {
  const target = { start: "ACTIVO", end: "FINALIZADO", cancel: "CANCELADO" }[
    action
  ];
  if (
    row.id !== original.id ||
    row.rider_id !== original.rider_id ||
    row.start_time !== original.start_time ||
    row.status !== target
  )
    throw Error("Respuesta de cambio de turno no verificable");
  if (action === "start" && (!row.check_in_at || row.check_out_at))
    throw Error("Inicio sin asistencia verificable");
  if (
    action === "end" &&
    (!row.check_in_at ||
      !row.check_out_at ||
      Date.parse(row.check_out_at) < Date.parse(row.check_in_at))
  )
    throw Error("Salida sin asistencia verificable");
}

/** Tab/owner-scoped reminder. New submissions send key to the server as well.
 * Existing reminders may predate server receipts and never prove creation. */
export interface ShiftIntent {
  version: 1;
  owner: string;
  key: string;
  rider_id: string;
  start_time: string;
  end_time: string;
}
const storageKey = (owner: string) => `delivery360-shift-create-v1:${owner}`;
export function readShiftIntent(owner: string): {
  raw: string | null;
  intent: ShiftIntent | null;
} {
  const raw = sessionStorage.getItem(storageKey(owner));
  if (raw === null) return { raw, intent: null };
  if (raw.length > 2048) throw Error("Recordatorio pendiente no verificable");
  const v = object(JSON.parse(raw));
  if (
    v.version !== 1 ||
    v.owner !== owner ||
    typeof v.key !== "string" ||
    !v.key ||
    v.key.length > 100 ||
    !stamp(v.start_time) ||
    !stamp(v.end_time)
  )
    throw Error("Recordatorio pendiente no verificable");
  id(v.rider_id);
  return { raw, intent: v as unknown as ShiftIntent };
}
export function saveShiftIntent(intent: ShiftIntent): string {
  if (sessionStorage.getItem(storageKey(intent.owner)) !== null)
    throw Error("Revisa primero la solicitud pendiente.");
  const raw = JSON.stringify(intent);
  sessionStorage.setItem(storageKey(intent.owner), raw);
  if (readShiftIntent(intent.owner).raw !== raw)
    throw Error("No se pudo conservar el recordatorio.");
  return raw;
}
export function clearShiftIntent(
  owner: string,
  expectedRaw: string | null,
): void {
  if (sessionStorage.getItem(storageKey(owner)) !== expectedRaw)
    throw Error("El recordatorio cambió; consulta de nuevo.");
  sessionStorage.removeItem(storageKey(owner));
}
export function rawShiftIntent(owner: string): string | null {
  return sessionStorage.getItem(storageKey(owner));
}
