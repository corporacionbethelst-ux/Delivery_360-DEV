import { api } from "@/lib/api";
import { capturePrivateTask } from "@/lib/private-task";
import {
  ORDER_STATUSES,
  validateOperationalHttpOrder,
  type OperationalHttpOrder,
} from "@/lib/operational-catalog";

export interface OrderPageQuery {
  limit?: number;
  offset?: number;
  status?: string;
  rider?: string;
  assignment?: "ALL" | "assigned" | "unassigned";
}
export interface OrderCatalogPage {
  items: OperationalHttpOrder[];
  total: number;
  limit: number;
  offset: number;
}
const invalid = () => Error("No se pudo comprobar la página de órdenes.");
const integer = (value: unknown): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= 0;

/** One authorized server page, never a claim of a complete catalog or cross-page snapshot. */
export async function readOrderCatalogPage(
  input: OrderPageQuery = {},
): Promise<OrderCatalogPage> {
  const task = capturePrivateTask();
  const limit = input.limit ?? 20,
    offset = input.offset ?? 0;
  const status = input.status ?? "ALL",
    rider = input.rider?.trim() ?? "";
  const assignment = input.assignment ?? "ALL";
  if (
    !integer(limit) ||
    limit < 1 ||
    limit > 200 ||
    !integer(offset) ||
    offset > 2147483647 ||
    !["ALL", ...ORDER_STATUSES].includes(status) ||
    !["ALL", "assigned", "unassigned"].includes(assignment) ||
    (rider &&
      (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
        rider,
      ) ||
        assignment === "unassigned"))
  )
    throw invalid();
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  if (status !== "ALL") query.set("status", status);
  if (rider) query.set("rider_id", rider.toLowerCase());
  if (assignment !== "ALL")
    query.set("unassigned", String(assignment === "unassigned"));
  try {
    const raw = await api.get<unknown>(`/orders/page?${query}`);
    task.assertCurrent();
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw invalid();
    const body = raw as Record<string, unknown>;
    if (
      !integer(body.total) ||
      body.limit !== limit ||
      body.offset !== offset ||
      !Array.isArray(body.items) ||
      body.items.length !== Math.min(limit, Math.max(0, body.total - offset))
    )
      throw invalid();
    const items = body.items.map(validateOperationalHttpOrder);
    if (
      new Set(items.map((row) => row.id)).size !== items.length ||
      items.some(
        (row) =>
          (status !== "ALL" && row.status !== status) ||
          (rider && row.assigned_rider_id !== rider.toLowerCase()) ||
          (assignment === "assigned" && row.assigned_rider_id == null) ||
          (assignment === "unassigned" && row.assigned_rider_id !== null),
      )
    )
      throw invalid();
    return { items, total: body.total, limit, offset };
  } catch (error) {
    task.assertCurrent();
    throw error;
  }
}
