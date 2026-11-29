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
