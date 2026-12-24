import { vehicleCreationUUID as uuid } from "@/lib/vehicle-creation-receipt";
export const inventoryTypes = [
  "MOTO",
  "AUTO",
  "FURGONETA",
  "BICICLETA",
] as const;
export const inventoryStatuses = ["ACTIVO", "MANTENIMIENTO", "BAJA"] as const;
export type InventoryQuery = {
  type: string | null;
  status: string | null;
  search: string;
  available_only: boolean;
};
export type InventoryCounts = {
  total: number;
  active: number;
  maintenance: number;
  inactive: number;
  available: number;
  insurance_expired: number;
  insurance_missing: number;
};
export type InventoryItem = {
  id: string;
  plate: string;
  type: string;
  model: string;
  color: string;
  year: number;
  status: string;
  insurance_expiry: string | null;
  available: boolean;
};
export type InventoryPage = {
  version: 1;
  snapshot_scope: "single_statement_per_page";
  generated_at: string;
  filters: {
    type: string | null;
    status: string | null;
    available_only: boolean;
    search_applied: boolean;
  };
  counts: InventoryCounts;
  limit: number;
  items: InventoryItem[];
  next_cursor: string | null;
};
const fail = (): never => {
  throw Error("Respuesta de inventario inválida.");
};
function record(v: unknown): Record<string, unknown> {
  if (!v || typeof v !== "object" || Array.isArray(v)) return fail();
  return v as Record<string, unknown>;
}
function exact(v: unknown, keys: string[]) {
  const r = record(v);
  if (Object.keys(r).sort().join("|") !== [...keys].sort().join("|"))
    return fail();
  return r;
}
function text(v: unknown, max: number) {
  if (typeof v !== "string" || v.length > max) return fail();
  return v;
}
function count(v: unknown) {
  if (typeof v !== "number" || !Number.isSafeInteger(v) || v < 0) return fail();
  return v;
}
function bool(v: unknown) {
  if (typeof v !== "boolean") return fail();
  return v;
}
function choice(v: unknown, values: readonly string[]) {
  if (typeof v !== "string" || !values.includes(v)) return fail();
  return v;
}
function day(v: unknown) {
  if (v === null) return null;
  const t = text(v, 10);
  if (
    !/^\d{4}-\d{2}-\d{2}$/.test(t) ||
    !Number.isFinite(Date.parse(t)) ||
    new Date(t).toISOString().slice(0, 10) !== t
  )
    return fail();
  return t;
}
export function inventoryQuery(v: InventoryQuery): InventoryQuery {
  const r = exact(v, ["type", "status", "search", "available_only"]);
  return {
    type: r.type === null ? null : choice(r.type, inventoryTypes),
    status: r.status === null ? null : choice(r.status, inventoryStatuses),
    search: text(r.search, 100).trim(),
    available_only: bool(r.available_only),
  };
}
export function inventoryCursor(v: unknown) {
  if (v === null) return null;
  const c = text(v, 2048);
  if (!/^[A-Za-z0-9_-]+$/.test(c)) return fail();
  return c;
}
export function readInventory(
  v: unknown,
  query: InventoryQuery,
  limit = 50,
): InventoryPage {
  const q = inventoryQuery(query),
    r = exact(v, [
      "version",
      "snapshot_scope",
      "generated_at",
      "filters",
      "counts",
      "limit",
      "items",
      "next_cursor",
    ]);
  if (
    r.version !== 1 ||
    r.snapshot_scope !== "single_statement_per_page" ||
    r.limit !== limit
  )
    return fail();
  const generated = text(r.generated_at, 40);
  if (
    !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z$/.test(generated) ||
    !Number.isFinite(Date.parse(generated))
  )
    return fail();
  day(generated.slice(0, 10));
  if (
    +generated.slice(11, 13) > 23 ||
    +generated.slice(14, 16) > 59 ||
    +generated.slice(17, 19) > 59
  )
    return fail();
  const f = exact(r.filters, [
    "type",
    "status",
    "available_only",
    "search_applied",
  ]);
  if (
    f.type !== q.type ||
    f.status !== q.status ||
    f.available_only !== q.available_only ||
    f.search_applied !== !!q.search
  )
    return fail();
  const keys = [
      "total",
      "active",
      "maintenance",
      "inactive",
      "available",
      "insurance_expired",
      "insurance_missing",
    ] as const,
    c = exact(r.counts, [...keys]);
  const counts = Object.fromEntries(
    keys.map((k) => [k, count(c[k])]),
  ) as InventoryCounts;
  if (
    counts.active + counts.maintenance + counts.inactive !== counts.total ||
    keys.some((k) => counts[k] > counts.total) ||
    counts.available > counts.active ||
    counts.insurance_expired + counts.insurance_missing > counts.total
  )
    return fail();
  if (
    !Array.isArray(r.items) ||
    r.items.length > limit ||
    r.items.length > counts.total
  )
    return fail();
  const seen = new Set<string>();
  const items = r.items.map((v: unknown) => {
    const row = exact(v, [
      "id",
      "plate",
      "type",
      "model",
      "color",
      "year",
      "status",
      "insurance_expiry",
      "available",
    ]);
    const id = uuid(row.id);
    if (seen.has(id)) return fail();
    seen.add(id);
    if (typeof row.year !== "number" || !Number.isSafeInteger(row.year))
      return fail();
    const item = {
      id,
      plate: text(row.plate, 40),
      type: choice(row.type, inventoryTypes),
      model: text(row.model, 200),
      color: text(row.color, 100),
      year: row.year,
      status: choice(row.status, inventoryStatuses),
      insurance_expiry: day(row.insurance_expiry),
      available: bool(row.available),
    };
    if (
      (q.type && item.type !== q.type) ||
      (q.status && item.status !== q.status) ||
      (q.available_only && !item.available) ||
      (item.available && item.status !== "ACTIVO")
    )
      return fail();
    return item;
  });
  if (
    items.filter((v) => v.available).length > counts.available ||
    items.filter((v) => v.status === "ACTIVO").length > counts.active ||
    items.filter((v) => v.status === "MANTENIMIENTO").length >
      counts.maintenance ||
    items.filter((v) => v.status === "BAJA").length > counts.inactive
  )
    return fail();
  const next_cursor = inventoryCursor(r.next_cursor);
  if (
    next_cursor !== null &&
    (items.length !== limit || counts.total <= items.length)
  )
    return fail();
  return {
    version: 1,
    snapshot_scope: "single_statement_per_page",
    generated_at: generated,
    filters: {
      type: q.type,
      status: q.status,
      available_only: q.available_only,
      search_applied: !!q.search,
    },
    counts,
    limit,
    items,
    next_cursor,
  };
}
export function inventorySummary(page: InventoryPage) {
  return {
    schema: "delivery360.vehicle-inventory-summary",
    version: 1,
    generated_at: page.generated_at,
    snapshot_scope: page.snapshot_scope,
    filters: { ...page.filters },
    counts: { ...page.counts },
    returned_rows: page.items.length,
    page_has_more: page.next_cursor !== null,
    identities_included: false,
    acceptance_verified: false,
    current_state_verified: false,
  };
}
export function inventoryCSV(page: InventoryPage) {
  const s = inventorySummary(page);
  const keys = Object.keys(s.counts) as (keyof InventoryCounts)[];
  return (
    "\uFEFF" +
    [
      "consultado_utc,alcance," +
        keys.join(",") +
        ",filas_pagina,hay_mas_paginas,tipo,estado,solo_disponibles,busqueda_aplicada,incluye_identidades",
      [
        s.generated_at,
        "seleccion_filtrada_en_una_sentencia",
        ...keys.map((k) => s.counts[k]),
        s.returned_rows,
        s.page_has_more,
        s.filters.type ?? "TODOS",
        s.filters.status ?? "TODOS",
        s.filters.available_only,
        s.filters.search_applied,
        false,
      ].join(","),
    ].join("\r\n") +
    "\r\n"
  );
}
