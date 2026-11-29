import { operationalOrderPrice } from "./operational-order-price";
import { normalizeTrackingTimestamp } from "./realtime-client";
import { deliveryDate } from "./delivery-detail";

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
