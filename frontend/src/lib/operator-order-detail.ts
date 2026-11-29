import type { Order } from "@/services/order.service";
import { deliveryAccessDenied } from "./delivery-detail";
import { normalizeTrackingTimestamp } from "./realtime-client";

export const orderAccessDenied = deliveryAccessDenied;
export function orderInstant(value: unknown): string | null {
  const normalized = normalizeTrackingTimestamp(value);
  if (!normalized) return null;
  const [year, month, day] = normalized.slice(0, 10).split("-").map(Number);
  const [hour, minute, second] = normalized
    .slice(11, 19)
    .split(":")
    .map(Number);
  const calendar = new Date(Date.UTC(year, month - 1, day));
  return calendar.getUTCFullYear() === year &&
    calendar.getUTCMonth() === month - 1 &&
    calendar.getUTCDate() === day &&
    hour < 24 &&
    minute < 60 &&
    second < 60
    ? normalized
    : null;
}
export function orderPhase(status: string) {
  return ["ENTREGADO", "FALLIDO", "CANCELADO"].includes(status)
    ? "Estado terminal registrado."
    : [
          "PENDIENTE",
          "ASIGNADO",
          "EN_RECOLECCION",
          "RECOLECTADO",
          "EN_RUTA",
        ].includes(status)
      ? "Orden en proceso operativo."
      : "Estado por revisar.";
}
export function checkedOperatorOrder(value: unknown, expectedId: string) {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Orden recibida no verificable.");
  const raw = value as Record<string, unknown>;
  if (raw.id !== expectedId)
    throw Error("La respuesta pertenece a otra orden.");
  const text = (v: unknown): string | null => {
    if (v == null) return null;
    if (typeof v !== "string" || v.length > 5000)
      throw Error("Datos de orden no verificables.");
    return v.trim() || null;
  };
  const object = (v: unknown): Record<string, unknown> | null => {
    if (v == null) return null;
    if (typeof v !== "object" || Array.isArray(v))
      throw Error("Identidad de asignación no verificable.");
    return v as Record<string, unknown>;
  };
  const rider = object(raw.assigned_rider) ?? object(raw.rider),
    delivery = object(raw.delivery);
  const identities = [
    raw.assigned_rider_id,
    raw.rider_id,
    object(raw.assigned_rider)?.id,
    object(raw.rider)?.id,
    delivery?.rider_id,
  ].filter((v) => v !== undefined);
  if (
    identities.some(
      (v) => v !== null && (typeof v !== "string" || !v.trim()),
    ) ||
    new Set(identities).size > 1
  )
    throw Error("Identidades de asignación contradictorias.");
  if (delivery && (delivery.order_id !== expectedId || !text(delivery.id)))
    throw Error("El vínculo de entrega requiere revisión.");
  if (rider && !text(rider.id)) throw Error("Repartidor no verificable.");
  return {
    id: expectedId,
    reference: text(raw.external_id),
    status: text(raw.status),
    customer: text(raw.customer_name),
    phone: text(raw.customer_phone),
    pickup: text(raw.pickup_address),
    destination: text(raw.delivery_address),
    payment: text(raw.payment_method),
    created: orderInstant(raw.created_at),
    updated: orderInstant(raw.updated_at),
    riderId: text(
      raw.assigned_rider_id ?? raw.rider_id ?? rider?.id ?? delivery?.rider_id,
    ),
    riderName: rider
      ? text(rider.full_name) ||
        [text(rider.first_name), text(rider.last_name)]
          .filter(Boolean)
          .join(" ") ||
        null
      : null,
    deliveryId: delivery ? text(delivery.id) : null,
    priceOrder: raw as unknown as Order,
  };
}
export type OperatorOrderRecord = ReturnType<typeof checkedOperatorOrder>;
