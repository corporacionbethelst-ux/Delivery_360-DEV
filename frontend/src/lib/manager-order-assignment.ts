import type { OperatorOrderRecord } from "./operator-order-detail";
export function coordinates(lat: unknown, lng: unknown) {
  return typeof lat === "number" &&
    Number.isFinite(lat) &&
    Math.abs(lat) <= 90 &&
    typeof lng === "number" &&
    Number.isFinite(lng) &&
    Math.abs(lng) <= 180
    ? { lat, lng }
    : null;
}
export function mayAssign(row: OperatorOrderRecord) {
  const delivery = row.priceOrder.delivery;
  return (
    (row.status === "PENDIENTE" &&
      !row.riderId &&
      (!delivery || (delivery.status === "PENDIENTE" && !delivery.rider_id))) ||
    (row.status === "ASIGNADO" &&
      !!row.riderId &&
      delivery?.status === "INICIADA" &&
      delivery.rider_id === row.riderId)
  );
}
export function mayAutoAssign(row: OperatorOrderRecord) {
  return (
    mayAssign(row) &&
    row.status === "PENDIENTE" &&
    !row.riderId &&
    !!coordinates(row.priceOrder.pickup_lat, row.priceOrder.pickup_lng)
  );
}
export interface AssignmentIntent {
  version: 1;
  owner: string;
  order: string;
  key: string;
  mode: "manual" | "auto";
  rider: string | null;
}
const name = (owner: string, order: string) =>
  `delivery360-manager-assignment-v1:${encodeURIComponent(owner)}:${encodeURIComponent(order)}`;
export const assignmentRaw = (owner: string, order: string) =>
  sessionStorage.getItem(name(owner, order));
export function readAssignmentIntent(owner: string, order: string) {
  const raw = sessionStorage.getItem(name(owner, order));
  if (raw === null) return { raw, intent: null };
  if (raw.length > 4096) throw Error("Recordatorio no verificable.");
  const data = JSON.parse(raw) as AssignmentIntent;
  if (
    !data ||
    data.version !== 1 ||
    data.owner !== owner ||
    data.order !== order ||
    typeof data.key !== "string" ||
    !data.key ||
    data.key.length > 100 ||
    !["manual", "auto"].includes(data.mode) ||
    !(data.mode === "auto"
      ? data.rider === null
      : typeof data.rider === "string" && !!data.rider.trim())
  )
    throw Error("Recordatorio no verificable.");
  return { raw, intent: data };
}
export function saveAssignmentIntent(value: AssignmentIntent) {
  if (readAssignmentIntent(value.owner, value.order).raw !== null)
    throw Error("Revisa el envío pendiente.");
  const raw = JSON.stringify(value);
  sessionStorage.setItem(name(value.owner, value.order), raw);
  if (readAssignmentIntent(value.owner, value.order).raw !== raw)
    throw Error("No se conservó el recordatorio.");
  return raw;
}
export function clearAssignmentIntent(
  owner: string,
  order: string,
  raw: string | null,
) {
  if (sessionStorage.getItem(name(owner, order)) !== raw)
    throw Error("El recordatorio cambió; consulta otra vez.");
  sessionStorage.removeItem(name(owner, order));
  if (sessionStorage.getItem(name(owner, order)) !== null)
    throw Error("No se pudo cerrar el recordatorio.");
}

/** Catalogue visibility over the existing detail-flow reminders; never a receipt or queue. */
export interface AssignmentReminderSnapshot {
  ready: boolean;
  error: string | null;
  entries: { orderId: string; valid: boolean }[];
}
function scopePart(value: unknown): string {
  if (typeof value !== "string" || !value.trim() || value.length > 200 || /[\u0000-\u001f\u007f-\u009f]/u.test(value))
    throw Error("Referencia de asignación no verificable.");
  return value;
}
export function assignmentReminders(owner: string | null | undefined): AssignmentReminderSnapshot {
  if (!owner) return { ready: false, error: null, entries: [] };
  const entries: AssignmentReminderSnapshot["entries"] = [];
  let unknown = false;
  try {
    const prefix = `delivery360-manager-assignment-v1:${encodeURIComponent(scopePart(owner))}:`;
    for (let i = 0; i < sessionStorage.length; i++) {
      const key = sessionStorage.key(i);
      if (!key?.startsWith(prefix)) continue;
      try {
        const encoded = key.slice(prefix.length), orderId = scopePart(decodeURIComponent(encoded));
        if (encodeURIComponent(orderId) !== encoded) throw Error("Referencia no verificable.");
        let valid = false, exists = true;
        try {
          const found = readAssignmentIntent(owner, orderId);
          exists = found.raw !== null;
          valid = !!found.intent;
        } catch { /* Keep malformed reminders visible; no automatic deletion. */ }
        if (exists) entries.push({ orderId, valid });
        if (entries.length > 100) { entries.length = 100; unknown = true; break; }
      } catch { unknown = true; }
    }
    return { ready: true, entries, error: unknown ? "Hay recordatorios de asignación que requieren revisión. Los nuevos comandos permanecen bloqueados." : null };
  } catch {
    return { ready: false, entries: [], error: "No se pudo comprobar el almacenamiento de esta pestaña. Reintenta antes de enviar cambios." };
  }
}
export function assertNoAssignmentIntent(owner: string | null | undefined, order: string): void {
  scopePart(order);
  const state = assignmentReminders(owner);
  if (!owner || !state.ready || state.error || assignmentRaw(owner, order) !== null)
    throw Error("Revisa el recordatorio de asignación antes de enviar otro comando.");
}
