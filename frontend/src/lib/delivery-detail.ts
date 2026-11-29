import { normalizeDeliveryPage, firstDeliveryQuery } from "./delivery-catalog";
import { normalizeTrackingTimestamp } from "./realtime-client";

function instant(value: unknown): string | null {
  const normalized = normalizeTrackingTimestamp(value);
  if (!normalized) return null;
  const [year, month, day] = normalized.slice(0, 10).split("-").map(Number);
  const [hour, minute, second] = normalized
    .slice(11, 19)
    .split(":")
    .map(Number);
  if (hour > 23 || minute > 59 || second > 59) return null;
  const calendar = new Date(Date.UTC(year, month - 1, day));
  return calendar.getUTCFullYear() === year &&
    calendar.getUTCMonth() === month - 1 &&
    calendar.getUTCDate() === day
    ? normalized
    : null;
}

/** Read only the canonical API fields; compatibility money is never consumed. */
export function checkedDeliveryDetail(value: unknown, expectedId: string) {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Entrega recibida no verificable.");
  const raw = value as Record<string, unknown>;
  if (raw.id !== expectedId)
    throw Error("La respuesta pertenece a otra entrega.");
  const row = normalizeDeliveryPage(
    { items: [raw], total: 1, limit: 20, offset: 0 },
    firstDeliveryQuery,
  ).rows[0];
  const text = (v: unknown) => {
    if (v == null) return null;
    if (typeof v !== "string" || v.length > 5000)
      throw Error("Datos de entrega no verificables.");
    return v.trim() || null;
  };
  const lat = raw.current_latitude,
    lng = raw.current_longitude;
  const position =
    typeof lat === "number" &&
    Number.isFinite(lat) &&
    Math.abs(lat) <= 90 &&
    typeof lng === "number" &&
    Number.isFinite(lng) &&
    Math.abs(lng) <= 180
      ? { lat, lng }
      : null;
  return {
    ...row,
    started: instant(row.started),
    completed: instant(row.completed),
    pickup: text(raw.pickup_address),
    destination: text(raw.delivery_address),
    paymentMethod: text(raw.payment_method),
    position,
    positionAt: instant(raw.last_location_update),
  };
}
export type DeliveryDetailRecord = ReturnType<typeof checkedDeliveryDetail>;
export function deliveryDate(value: string | null) {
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
    : "Fecha no informada";
}

export function deliveryAccessDenied(error: unknown) {
  const row = error as {
    status?: number;
    response?: { status?: number };
  } | null;
  return [401, 403].includes(row?.response?.status ?? row?.status ?? 0);
}
