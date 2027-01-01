import { api } from "@/lib/api";
import { capturePrivateTask } from "@/lib/private-task";
import {
  validateOperationalHttpOrder,
  type OperationalHttpOrder,
} from "@/lib/operational-catalog";
import {
  prepareOrderQuery,
  orderQueryParams,
  pageInteger,
  invalidOrderPage,
  ORDER_EXPORT_LIMIT,
  type PreparedOrderQuery,
  type OrderPageQuery,
  type OrderExportQuery,
} from "@/lib/order-page-query";
export type { OrderPageQuery } from "@/lib/order-page-query";
export interface OrderCatalogPage {
  items: OperationalHttpOrder[];
  total: number;
  limit: number;
  offset: number;
}
export interface OrderExportSnapshot extends OrderCatalogPage {
  scope: "complete_filtered_query";
}
export class OrderExportTooLarge extends Error {
  constructor() {
    super(
      "La consulta supera 1.000 órdenes. Acota los filtros para exportarla completa o utiliza Exportar página.",
    );
  }
}
function assertReadCurrent(task: ReturnType<typeof capturePrivateTask>, signal?: AbortSignal) {
  task.assertCurrent();
  if (signal?.aborted) throw Error("La consulta de órdenes fue retirada.");
}
function checkedPage(
  raw: unknown,
  q: PreparedOrderQuery,
  complete: boolean,
): OrderCatalogPage {
  if (!raw || typeof raw !== "object" || Array.isArray(raw))
    throw invalidOrderPage();
  const b = raw as Record<string, unknown>;
  if (
    !pageInteger(b.total) ||
    b.limit !== q.limit ||
    b.offset !== q.offset ||
    !Array.isArray(b.items) ||
    b.items.length !== Math.min(q.limit, Math.max(0, b.total - q.offset)) ||
    (complete &&
      (b.scope !== "complete_filtered_query" ||
        b.total > ORDER_EXPORT_LIMIT ||
        b.items.length !== b.total))
  )
    throw invalidOrderPage();
  const items = b.items.map(validateOperationalHttpOrder);
  if (
    new Set(items.map((r) => r.id)).size !== items.length ||
    items.some(
      (r) =>
        (q.status !== "ALL" && r.status !== q.status) ||
        (q.rider && r.assigned_rider_id !== q.rider) ||
        (q.assignment === "assigned" && r.assigned_rider_id == null) ||
        (q.assignment === "unassigned" && r.assigned_rider_id !== null),
    )
  )
    throw invalidOrderPage();
  return { items, total: b.total, limit: q.limit, offset: q.offset };
}
/** One server page; no claim of completeness or snapshot across requests. */
export async function readOrderCatalogPage(
  input: OrderPageQuery = {},
  signal?: AbortSignal,
): Promise<OrderCatalogPage> {
  const task = capturePrivateTask(),
    q = prepareOrderQuery(input);
  try {
    assertReadCurrent(task, signal);
    const url = `/orders/page?${orderQueryParams(q)}`;
    const raw = signal ? await api.get<unknown>(url, { signal }) : await api.get<unknown>(url);
    assertReadCurrent(task, signal);
    return checkedPage(raw, q, false);
  } catch (e) {
    assertReadCurrent(task, signal);
    throw e;
  }
}
/** One complete filtered read from the server, never stitched from offset pages. */
export async function readOrderExport(
  input: OrderExportQuery = {},
  signal?: AbortSignal,
): Promise<OrderExportSnapshot> {
  const task = capturePrivateTask(),
    q = prepareOrderQuery(input, true);
  try {
    const params = orderQueryParams(q, true).toString();
    assertReadCurrent(task, signal);
    const url = `/orders/export-snapshot${params ? `?${params}` : ""}`;
    const raw = signal ? await api.get<unknown>(url, { signal }) : await api.get<unknown>(url);
    assertReadCurrent(task, signal);
    return { ...checkedPage(raw, q, true), scope: "complete_filtered_query" };
  } catch (e) {
    assertReadCurrent(task, signal);
    const error = e as { response?: { status?: number } };
    if (error?.response?.status === 409) throw new OrderExportTooLarge();
    throw e;
  }
}

/** Session-owned page. Never accepts a client-selected rider or assignment scope. */
export async function readMyOrderCatalogPage(
  input: OrderPageQuery = {},
  signal?: AbortSignal,
): Promise<OrderCatalogPage> {
  const task = capturePrivateTask(),
    q = prepareOrderQuery(input);
  if (q.rider || q.assignment !== "ALL") throw invalidOrderPage();
  try {
    assertReadCurrent(task, signal);
    const url = `/orders/my/page?${orderQueryParams(q)}`;
    const raw = signal ? await api.get<unknown>(url, { signal }) : await api.get<unknown>(url);
    assertReadCurrent(task, signal);
    if (!raw || typeof raw !== "object" || Array.isArray(raw))
      throw invalidOrderPage();
    const owner = (raw as Record<string, unknown>).owner_rider_id;
    if (
      typeof owner !== "string" ||
      !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
        owner,
      )
    )
      throw invalidOrderPage();
    return checkedPage(raw, { ...q, rider: owner.toLowerCase() }, false);
  } catch (e) {
    assertReadCurrent(task, signal);
    if ((e as { response?: { status?: number } })?.response?.status === 404)
      throw Object.assign(new Error("Perfil de repartidor no confirmado"), {
        response: { status: 403 },
      });
    throw e;
  }
}
