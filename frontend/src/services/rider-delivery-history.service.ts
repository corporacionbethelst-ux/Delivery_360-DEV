import { api } from "@/lib/api";
import { capturePrivateTask } from "@/lib/private-task";
export const HISTORY_PAGE_SIZE = 10;
export interface CompletedDeliveryRow {
    id: string;
    order_id: string;
    rider_id: string;
    status: "COMPLETADA";
    customer_name: string | null;
    external_id: string | null;
    completed_at: string | null;
}
export interface CompletedDeliveryPage {
    version: 1;
    scope: "own_completed_deliveries";
    owner_rider_id: string;
    items: CompletedDeliveryRow[];
    total: number;
    undated_count: number;
    limit: number;
    offset: number;
    timezone: string;
    generated_at: string;
}
const invalid = (): never => { throw new Error("Historial de entregas inválido"); };
const object = (v: unknown): Record<string, unknown> => v && typeof v === "object" && !Array.isArray(v) ? v as Record<string, unknown> : invalid();
const uuid = (v: unknown): string => typeof v === "string" && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(v) ? v : invalid();
const integer = (v: unknown): number => typeof v === "number" && Number.isSafeInteger(v) && v >= 0 ? v : invalid();
const optionalText = (v: unknown): string | null => v === null ? null : typeof v === "string" && v.length <= 500 ? v : invalid();
function stamp(v: unknown): string {
    if (typeof v !== "string")
        return invalid();
    const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$/.exec(v);
    const day = m ? Date.parse(`${m[1]}T00:00:00Z`) : NaN;
    if (!m || +m[2] > 23 || +m[3] > 59 || +m[4] > 59 || !Number.isFinite(day) || new Date(day).toISOString().slice(0, 10) !== m[1] || !Number.isFinite(Date.parse(v)))
        return invalid();
    return v;
}
function compare(a: string, b: string) {
    const remainder = (v: string) => Number((/\.(\d+)(?:Z|[+-]\d{2}:\d{2})$/.exec(v)?.[1] ?? "").slice(3).padEnd(3, "0"));
    return Date.parse(a) - Date.parse(b) || remainder(a) - remainder(b);
}
export function validateCompletedDeliveryPage(raw: unknown, owner: string, offset: number): CompletedDeliveryPage {
    uuid(owner);
    integer(offset);
    if (offset % HISTORY_PAGE_SIZE || offset > 2147483647)
        return invalid();
    const p = object(raw), total = integer(p.total), undated = integer(p.undated_count);
    if (p.version !== 1 || p.scope !== "own_completed_deliveries" || uuid(p.owner_rider_id) !== owner || p.limit !== HISTORY_PAGE_SIZE || p.offset !== offset || undated > total || !Array.isArray(p.items) || p.items.length !== Math.min(HISTORY_PAGE_SIZE, Math.max(0, total - offset)))
        return invalid();
    if (typeof p.timezone !== "string" || !p.timezone)
        return invalid();
    try {
        new Intl.DateTimeFormat("es-VE", { timeZone: p.timezone });
    }
    catch {
        return invalid();
    }
    const generated = stamp(p.generated_at), ids = new Set<string>(), orders = new Set<string>();
    const items = p.items.map((value): CompletedDeliveryRow => {
        const row = object(value), id = uuid(row.id), order = uuid(row.order_id);
        if (ids.has(id) || orders.has(order) || uuid(row.rider_id) !== owner || row.status !== "COMPLETADA")
            return invalid();
        ids.add(id);
        orders.add(order);
        return { id, order_id: order, rider_id: owner, status: "COMPLETADA", customer_name: optionalText(row.customer_name), external_id: optionalText(row.external_id), completed_at: row.completed_at === null ? null : stamp(row.completed_at) };
    });
    const missing = items.filter(i => i.completed_at === null).length;
    if (missing > undated || items.length - missing > total - undated)
        return invalid();
    for (let i = 1; i < items.length; i++) {
        const previous = items[i - 1].completed_at, next = items[i].completed_at;
        if (next !== null && (previous === null || compare(previous, next) < 0))
            return invalid();
    }
    return { version: 1, scope: "own_completed_deliveries", owner_rider_id: owner, items, total, undated_count: undated, limit: HISTORY_PAGE_SIZE, offset, timezone: p.timezone, generated_at: generated };
}
export async function readCompletedDeliveryPage(owner: string, offset = 0, signal?: AbortSignal): Promise<CompletedDeliveryPage> {
    uuid(owner);
    integer(offset);
    if (offset % HISTORY_PAGE_SIZE || offset > 2147483647)
        return invalid();
    const task = capturePrivateTask();
    const raw = await api.get<unknown>(`/deliveries/my/completed?limit=${HISTORY_PAGE_SIZE}&offset=${offset}`, { signal });
    task.assertCurrent();
    return validateCompletedDeliveryPage(raw, owner, offset);
}
