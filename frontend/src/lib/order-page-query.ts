import { ORDER_STATUSES } from "./operational-catalog";
export interface OrderPageQuery {
  limit?: number;
  offset?: number;
  status?: string;
  rider?: string;
  assignment?: "ALL" | "assigned" | "unassigned";
  search?: string;
}
export type PreparedOrderQuery = Required<OrderPageQuery>;
export type OrderExportQuery = Omit<OrderPageQuery, "limit" | "offset">;
export const ORDER_EXPORT_LIMIT = 1000;
export const invalidOrderPage = () =>
  Error("No se pudo comprobar la consulta de órdenes.");
export const pageInteger = (v: unknown): v is number =>
  typeof v === "number" && Number.isSafeInteger(v) && v >= 0;
export function prepareOrderQuery(
  input: OrderPageQuery = {},
  complete = false,
): PreparedOrderQuery {
  if (
    !input ||
    typeof input !== "object" ||
    Array.isArray(input) ||
    Object.keys(input).some(
      (k) =>
        ![
          "status",
          "rider",
          "assignment",
          "search",
          ...(complete ? [] : ["limit", "offset"]),
        ].includes(k),
    )
  )
    throw invalidOrderPage();
  const limit = complete ? ORDER_EXPORT_LIMIT : (input.limit ?? 20),
    offset = complete ? 0 : (input.offset ?? 0);
  const status = input.status ?? "ALL",
    assignment = input.assignment ?? "ALL";
  if (
    (input.rider != null && typeof input.rider !== "string") ||
    (input.search != null && typeof input.search !== "string")
  )
    throw invalidOrderPage();
  const rider = input.rider?.trim().toLowerCase() ?? "",
    search = input.search?.trim() ?? "";
  if (
    !pageInteger(limit) ||
    limit < 1 ||
    limit > (complete ? ORDER_EXPORT_LIMIT : 200) ||
    !pageInteger(offset) ||
    offset > 2147483647 ||
    search.length > 200 ||
    !["ALL", ...ORDER_STATUSES].includes(status) ||
    !["ALL", "assigned", "unassigned"].includes(assignment) ||
    (rider &&
      (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(
        rider,
      ) ||
        assignment === "unassigned"))
  )
    throw invalidOrderPage();
  return { limit, offset, status, rider, assignment, search };
}
export const orderFilters = (q: PreparedOrderQuery): OrderExportQuery => ({
  status: q.status,
  rider: q.rider,
  assignment: q.assignment,
  search: q.search,
});
export const orderFilterKey = (q: PreparedOrderQuery) =>
  JSON.stringify({ ...orderFilters(q), limit: q.limit });
export function orderQueryParams(q: PreparedOrderQuery, complete = false) {
  const p = new URLSearchParams();
  if (!complete) {
    p.set("limit", String(q.limit));
    p.set("offset", String(q.offset));
  }
  if (q.status !== "ALL") p.set("status", q.status);
  if (q.rider) p.set("rider_id", q.rider);
  if (q.assignment !== "ALL")
    p.set("unassigned", String(q.assignment === "unassigned"));
  if (q.search) p.set("search", q.search);
  return p;
}
