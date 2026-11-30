import { operationalOrderPrice } from "./operational-order-price";
import { normalizeTrackingTimestamp } from "./realtime-client";
import { deliveryDate } from "./delivery-detail";
import type { OperationalHttpOrder } from "./operational-catalog";
import type { PreparedOrderQuery } from "./order-page-query";

/** API timestamps without an offset are UTC; invalid calendar dates stay absent. */
export function catalogInstant(value: unknown): string | null {
  const normalized = normalizeTrackingTimestamp(value);
  if (!normalized) return null;
  const [year, month, day] = normalized.slice(0, 10).split("-").map(Number);
  const [hour, minute, second] = normalized
    .slice(11, 19)
    .split(":")
    .map(Number);
  const calendar = new Date(Date.UTC(year, month - 1, day));
  if (
    hour > 23 ||
    minute > 59 ||
    second > 59 ||
    calendar.getUTCFullYear() !== year ||
    calendar.getUTCMonth() !== month - 1 ||
    calendar.getUTCDate() !== day
  )
    return null;
  return normalized;
}
export const catalogDate = (value: unknown) =>
  deliveryDate(catalogInstant(value));

/** Export only versioned money; never turn compatibility Float values into USD. */
export function catalogPriceColumns(order: unknown) {
  const price = operationalOrderPrice(order);
  return {
    Estado_precio:
      price.state === "exact"
        ? "Versionado"
        : price.state === "review"
          ? "Por revisar"
          : "No disponible",
    Moneda_precio: price.state === "exact" ? "USD" : "",
    Revision_precio: price.state === "exact" ? price.pricing.revision : "",
    Subtotal_precio: price.state === "exact" ? price.pricing.subtotal : "",
    Envio_precio: price.state === "exact" ? price.pricing.delivery_fee : "",
    Total_precio: price.state === "exact" ? price.pricing.total : "",
  };
}

/** These are pages of an already validated bounded read, not server snapshots. */
export function catalogWindow<T>(
  rows: readonly T[],
  requested: number,
  size: number,
) {
  if (
    ![20, 50, 100].includes(size) ||
    !Number.isSafeInteger(requested) ||
    requested < 1
  )
    throw Error("Página de órdenes inválida");
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const page = Math.min(requested, pages),
    offset = (page - 1) * size;
  return {
    page,
    pages,
    from: rows.length ? offset + 1 : 0,
    to: Math.min(offset + size, rows.length),
    rows: rows.slice(offset, offset + size),
  };
}

/** Fixed public read errors never expose HTTP bodies, SQL, tokens or private hints. */
export function catalogReadFailure(error: unknown) {
  const e = error as {
    status?: unknown;
    response?: { status?: unknown };
  } | null;
  const status = e?.response?.status ?? e?.status;
  if (status === 401 || status === 403)
    return "Acceso a órdenes no confirmado. Los datos privados se retiraron; verifica tu sesión antes de consultar de nuevo.";
  return `No se pudieron cargar las órdenes.${typeof status === "number" && Number.isInteger(status) && status >= 400 && status <= 599 ? ` HTTP ${status}.` : ""} No se aceptó un catálogo parcial. Reintenta la consulta; si persiste, solicita revisar su alcance y los registros del servidor.`;
}

export function catalogHttpStatus(error: unknown): string {
  const e = error as {
    status?: unknown;
    response?: { status?: unknown };
  } | null;
  const status = e?.response?.status ?? e?.status;
  return typeof status === "number" &&
    Number.isInteger(status) &&
    status >= 400 &&
    status <= 599
    ? ` HTTP ${status}.`
    : "";
}

/** Export descriptions come from the same order read, never auxiliary live catalogs. */
export function catalogExportRows(
  rows: readonly OperationalHttpOrder[],
  scope: "page" | "complete",
  query: PreparedOrderQuery,
  total: number,
) {
  const ref = (v: unknown) =>
    typeof v === "string" && v.trim()
      ? v
      : v == null
        ? "No registrado"
        : "Referencia no válida";
  const text = (v: unknown) => (typeof v === "string" ? v : "");
  return rows.map((o) => {
    const r = o.assigned_rider ?? o.rider;
    const rider = r as unknown as Record<string, unknown> | null | undefined;
    const name =
      text(rider?.full_name) ||
      [text(rider?.first_name), text(rider?.last_name)]
        .filter(Boolean)
        .join(" ");
    const vehicle = [text(rider?.vehicle_type), text(rider?.vehicle_plate)]
      .filter(Boolean)
      .join(" ");
    return {
      ID: o.external_id || o.id,
      ID_orden: o.id,
      Revision_asignacion:
        o.assignment_review ?? "Sin inconsistencias detectadas",
      Repartidor_orden: ref(o.assigned_rider_id),
      Repartidor_entrega: ref(o.delivery?.rider_id),
      Estado: o.status,
      Cliente: o.customer_name || "No informado",
      Rider: o.assignment_review
        ? "Asignación por revisar"
        : name || (o.assigned_rider_id ? "Repartidor asignado" : "Sin asignar"),
      Vehiculo: o.assignment_review
        ? "Vehículo sin confirmar"
        : vehicle || "Vehículo no informado",
      ...catalogPriceColumns(o),
      Fecha_registrada: catalogInstant(o.created_at) ?? "",
      Fecha_Caracas: catalogDate(o.created_at),
      Zona_horaria: "America/Caracas",
      Alcance:
        scope === "complete"
          ? "Consulta filtrada completa"
          : "Página consultada",
      Offset_consultado: scope === "page" ? query.offset : 0,
      Limite_pagina: scope === "page" ? query.limit : 1000,
      Filas_exportadas: rows.length,
      Total_consulta: total,
      Filtro_estado: query.status,
      Filtro_asignacion: query.assignment,
      Filtro_repartidor: query.rider,
      Busqueda: query.search,
    };
  });
}
