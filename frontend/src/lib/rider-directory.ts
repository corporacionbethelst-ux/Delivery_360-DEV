import { vehicleCreationUUID as uuid } from "@/lib/vehicle-creation-receipt";
import { inventoryCursor } from "@/lib/vehicle-inventory";
export const directoryStatuses = [
  "ACTIVO",
  "PENDIENTE",
  "INACTIVO",
  "OCUPADO",
  "SUSPENDIDO",
] as const;
export const directoryCountKeys = [
  "total",
  "active",
  "pending",
  "inactive",
  "busy",
  "suspended",
  "status_unknown",
  "online",
  "online_unknown",
  "accounts_active",
  "accounts_unknown",
  "order_linked",
  "company_linked",
  "undated",
] as const;
export type DirectoryQuery = {
  status: string | null;
  online: boolean | null;
  account_active: boolean | null;
  search: string;
};
export type DirectoryCounts = Record<
  (typeof directoryCountKeys)[number],
  number
>;
export type DirectoryRow = {
  id: string;
  full_name: string;
  status: string | null;
  is_online: boolean | null;
  account_active: boolean | null;
  order_linked: boolean;
  company_linked: boolean;
  undated: boolean;
};
export type DirectoryPage = {
  version: 1;
  snapshot_scope: "single_statement_per_page";
  generated_at: string;
  filters: {
    status: string | null;
    online: boolean | null;
    account_active: boolean | null;
    search_applied: boolean;
  };
  counts: DirectoryCounts;
  limit: number;
  items: DirectoryRow[];
  next_cursor: string | null;
};
const fail = (): never => {
  throw Error("Respuesta de directorio inválida.");
};
function exact(v: unknown, keys: readonly string[]) {
  if (!v || typeof v !== "object" || Array.isArray(v)) return fail();
  const r = v as Record<string, unknown>;
  if (Object.keys(r).sort().join("|") !== [...keys].sort().join("|"))
    return fail();
  return r;
}
function text(v: unknown, max: number) {
  if (typeof v !== "string" || v.length > max) return fail();
  return v;
}
function flag(v: unknown) {
  if (typeof v !== "boolean") return fail();
  return v;
}
function nullable(v: unknown) {
  return v === null ? null : flag(v);
}
function status(v: unknown) {
  if (v === null) return null;
  if (typeof v !== "string" || !directoryStatuses.includes(v as never))
    return fail();
  return v;
}
function integer(v: unknown) {
  if (typeof v !== "number" || !Number.isSafeInteger(v) || v < 0) return fail();
  return v;
}
export const directoryCursor = inventoryCursor;
export function directoryQuery(v: DirectoryQuery): DirectoryQuery {
  const q = exact(v, ["status", "online", "account_active", "search"]);
  return {
    status: status(q.status),
    online: nullable(q.online),
    account_active: nullable(q.account_active),
    search: text(q.search, 100).trim(),
  };
}
export function readDirectory(
  v: unknown,
  query: DirectoryQuery,
  limit = 50,
): DirectoryPage {
  const q = directoryQuery(query),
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
    !/^\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?Z$/.test(
      generated,
    ) ||
    !Number.isFinite(Date.parse(generated)) ||
    new Date(generated).toISOString().slice(0, 10) !== generated.slice(0, 10)
  )
    return fail();
  const f = exact(r.filters, [
    "status",
    "online",
    "account_active",
    "search_applied",
  ]);
  if (
    f.status !== q.status ||
    f.online !== q.online ||
    f.account_active !== q.account_active ||
    f.search_applied !== !!q.search
  )
    return fail();
  const c = exact(r.counts, directoryCountKeys),
    counts = Object.fromEntries(
      directoryCountKeys.map((k) => [k, integer(c[k])]),
    ) as DirectoryCounts;
  if (
    counts.active +
      counts.pending +
      counts.inactive +
      counts.busy +
      counts.suspended +
      counts.status_unknown !==
      counts.total ||
    directoryCountKeys.some((k) => counts[k] > counts.total) ||
    counts.online + counts.online_unknown > counts.total ||
    counts.accounts_active + counts.accounts_unknown > counts.total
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
        "full_name",
        "status",
        "is_online",
        "account_active",
        "order_linked",
        "company_linked",
        "undated",
      ]),
      id = uuid(row.id);
    if (seen.has(id)) return fail();
    seen.add(id);
    const item = {
      id,
      full_name: text(row.full_name, 402),
      status: status(row.status),
      is_online: nullable(row.is_online),
      account_active: nullable(row.account_active),
      order_linked: flag(row.order_linked),
      company_linked: flag(row.company_linked),
      undated: flag(row.undated),
    };
    if (
      (q.status !== null && item.status !== q.status) ||
      (q.online !== null && item.is_online !== q.online) ||
      (q.account_active !== null && item.account_active !== q.account_active)
    )
      return fail();
    return item;
  });
  const predicates: Partial<
    Record<keyof DirectoryCounts, (v: DirectoryRow) => boolean>
  > = {
    active: (v) => v.status === "ACTIVO",
    pending: (v) => v.status === "PENDIENTE",
    inactive: (v) => v.status === "INACTIVO",
    busy: (v) => v.status === "OCUPADO",
    suspended: (v) => v.status === "SUSPENDIDO",
    status_unknown: (v) => v.status === null,
    online: (v) => v.is_online === true,
    online_unknown: (v) => v.is_online === null,
    accounts_active: (v) => v.account_active === true,
    accounts_unknown: (v) => v.account_active === null,
    order_linked: (v) => v.order_linked,
    company_linked: (v) => v.company_linked,
    undated: (v) => v.undated,
  };
  for (const [key, predicate] of Object.entries(predicates))
    if (items.filter(predicate!).length > counts[key as keyof DirectoryCounts])
      return fail();
  const next_cursor = directoryCursor(r.next_cursor);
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
      status: q.status,
      online: q.online,
      account_active: q.account_active,
      search_applied: !!q.search,
    },
    counts,
    limit,
    items,
    next_cursor,
  };
}
export function directorySummary(page: DirectoryPage) {
  return {
    schema: "delivery360.rider-directory-summary",
    version: 1,
    generated_at: page.generated_at,
    snapshot_scope: page.snapshot_scope,
    filters: { ...page.filters },
    counts: { ...page.counts },
    returned_rows: page.items.length,
    page_has_more: page.next_cursor !== null,
    identities_included: false,
    eligibility_verified: false,
    acceptance_verified: false,
    current_state_verified: false,
  };
}
export function directoryCSV(page: DirectoryPage) {
  const s = directorySummary(page);
  return (
    "\uFEFF" +
    [
      "consultado_utc,alcance," +
        directoryCountKeys.join(",") +
        ",filas_pagina,hay_mas_paginas,estado,conexion,cuenta_activa,busqueda_aplicada,incluye_identidades,certifica_elegibilidad",
      [
        s.generated_at,
        "seleccion_filtrada_en_una_sentencia",
        ...directoryCountKeys.map((k) => s.counts[k]),
        s.returned_rows,
        s.page_has_more,
        s.filters.status ?? "TODOS",
        s.filters.online ?? "TODOS",
        s.filters.account_active ?? "TODOS",
        s.filters.search_applied,
        false,
        false,
      ].join(","),
    ].join("\r\n") +
    "\r\n"
  );
}
