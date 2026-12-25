import { vehicleCreationUUID as uuid } from "@/lib/vehicle-creation-receipt";
export type ZoneQuery = {
  active: boolean | null;
  priority: boolean | null;
  search: string;
};
export type ZoneItem = {
  id: string;
  name: string;
  code: string;
  is_active: boolean;
  is_priority: boolean;
  has_center: boolean;
  riders_count: number;
  active_orders_count: number;
};
export type ZonePage = {
  version: 1;
  metric_scope: "direct_zone_id";
  snapshot_scope: "single_statement_per_page";
  generated_at: string;
  filters: {
    active: boolean | null;
    priority: boolean | null;
    search_applied: boolean;
  };
  counts: {
    total: number;
    active: number;
    inactive: number;
    priority: number;
    with_center: number;
  };
  limit: number;
  offset: number;
  items: ZoneItem[];
  has_more: boolean;
};
const fail = (): never => {
  throw Error("Respuesta del directorio de zonas inválida.");
};
function exact(value: unknown, keys: string[]) {
  if (!value || typeof value !== "object" || Array.isArray(value))
    return fail();
  const r = value as Record<string, unknown>;
  if (Object.keys(r).sort().join("|") !== [...keys].sort().join("|"))
    return fail();
  return r;
}
function count(value: unknown) {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0)
    return fail();
  return value;
}
function bool(value: unknown) {
  if (typeof value !== "boolean") return fail();
  return value;
}
function optionalBool(value: unknown) {
  return value === null ? null : bool(value);
}
function text(value: unknown, max: number) {
  if (typeof value !== "string" || value.length > max) return fail();
  return value;
}
export function zoneQuery(value: ZoneQuery): ZoneQuery {
  const r = exact(value, ["active", "priority", "search"]);
  return {
    active: optionalBool(r.active),
    priority: optionalBool(r.priority),
    search: text(r.search, 100).trim(),
  };
}
export function zoneOffset(value: unknown) {
  const n = count(value);
  if (n > 2147483647) return fail();
  return n;
}
export function readZoneDirectory(
  value: unknown,
  query: ZoneQuery,
  offset = 0,
  limit = 50,
): ZonePage {
  const q = zoneQuery(query),
    position = zoneOffset(offset);
  const r = exact(value, [
    "version",
    "metric_scope",
    "snapshot_scope",
    "generated_at",
    "filters",
    "counts",
    "limit",
    "offset",
    "items",
    "has_more",
  ]);
  if (
    r.version !== 1 ||
    r.metric_scope !== "direct_zone_id" ||
    r.snapshot_scope !== "single_statement_per_page" ||
    r.limit !== limit ||
    r.offset !== position ||
    !Number.isSafeInteger(limit) ||
    limit < 1 ||
    limit > 100
  )
    return fail();
  const generated = text(r.generated_at, 40);
  if (
    !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z$/.test(generated) ||
    !Number.isFinite(Date.parse(generated)) ||
    new Date(generated).toISOString().slice(0, 10) !== generated.slice(0, 10) ||
    +generated.slice(11, 13) > 23 ||
    +generated.slice(14, 16) > 59 ||
    +generated.slice(17, 19) > 59
  )
    return fail();
  const f = exact(r.filters, ["active", "priority", "search_applied"]);
  if (
    f.active !== q.active ||
    f.priority !== q.priority ||
    f.search_applied !== !!q.search
  )
    return fail();
  const keys = [
    "total",
    "active",
    "inactive",
    "priority",
    "with_center",
  ] as const;
  const c = exact(r.counts, [...keys]);
  const counts = Object.fromEntries(
    keys.map((k) => [k, count(c[k])]),
  ) as ZonePage["counts"];
  if (
    counts.active + counts.inactive !== counts.total ||
    keys.some((k) => counts[k] > counts.total) ||
    (q.active === true && counts.active !== counts.total) ||
    (q.active === false && counts.inactive !== counts.total) ||
    (q.priority === true && counts.priority !== counts.total) ||
    (q.priority === false && counts.priority !== 0)
  )
    return fail();
  if (
    !Array.isArray(r.items) ||
    r.items.length !== Math.min(limit, Math.max(counts.total - position, 0))
  )
    return fail();
  const seen = new Set<string>();
  const items = r.items.map((value: unknown): ZoneItem => {
    const row = exact(value, [
      "id",
      "name",
      "code",
      "is_active",
      "is_priority",
      "has_center",
      "riders_count",
      "active_orders_count",
    ]);
    const id = uuid(row.id),
      name = text(row.name, 100),
      code = text(row.code, 20);
    if (seen.has(id) || !name.trim() || !code.trim()) return fail();
    seen.add(id);
    const item = {
      id,
      name,
      code,
      is_active: bool(row.is_active),
      is_priority: bool(row.is_priority),
      has_center: bool(row.has_center),
      riders_count: count(row.riders_count),
      active_orders_count: count(row.active_orders_count),
    };
    if (
      (q.active !== null && q.active !== item.is_active) ||
      (q.priority !== null && q.priority !== item.is_priority)
    )
      return fail();
    return item;
  });
  if (
    items.filter((v) => v.is_active).length > counts.active ||
    items.filter((v) => !v.is_active).length > counts.inactive ||
    items.filter((v) => v.is_priority).length > counts.priority ||
    items.filter((v) => v.has_center).length > counts.with_center
  )
    return fail();
  const has_more = bool(r.has_more);
  if (has_more !== position + items.length < counts.total) return fail();
  return {
    version: 1,
    metric_scope: "direct_zone_id",
    snapshot_scope: "single_statement_per_page",
    generated_at: generated,
    filters: {
      active: q.active,
      priority: q.priority,
      search_applied: !!q.search,
    },
    counts,
    limit,
    offset: position,
    items,
    has_more,
  };
}
export function zoneSummary(page: ZonePage) {
  return {
    schema: "delivery360.zone-directory-summary",
    version: 1,
    generated_at: page.generated_at,
    snapshot_scope: page.snapshot_scope,
    filters: { ...page.filters },
    counts: { ...page.counts },
    offset: page.offset,
    returned_rows: page.items.length,
    page_has_more: page.has_more,
    identities_included: false,
    financials_included: false,
    acceptance_verified: false,
    current_state_verified: false,
  };
}
export function zoneCSV(page: ZonePage) {
  const s = zoneSummary(page),
    keys = Object.keys(s.counts) as (keyof ZonePage["counts"])[];
  return (
    "\uFEFF" +
    [
      "consultado_utc,alcance," +
        keys.join(",") +
        ",offset,filas_pagina,hay_mas_paginas,activas,prioritarias,busqueda_aplicada,incluye_identidades,incluye_finanzas",
      [
        s.generated_at,
        "seleccion_filtrada_en_una_sentencia",
        ...keys.map((k) => s.counts[k]),
        s.offset,
        s.returned_rows,
        s.page_has_more,
        s.filters.active ?? "TODAS",
        s.filters.priority ?? "TODAS",
        s.filters.search_applied,
        false,
        false,
      ].join(","),
    ].join("\r\n") +
    "\r\n"
  );
}
