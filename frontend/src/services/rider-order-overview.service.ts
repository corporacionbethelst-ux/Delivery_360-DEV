import { api } from "@/lib/api";
import { capturePrivateTask } from "@/lib/private-task";
import { record, validateHttpOrder } from "@/lib/operational-catalog";
import type { Order } from "@/services/order.service";

const ACTIVE = new Set(["ASIGNADO", "EN_RECOLECCION", "RECOLECTADO", "EN_RUTA"]);
export interface RiderOrderOverview {
  schema: 1;
  scope: "own_operational_orders";
  owner_rider_id: string;
  active_count: number;
  delivered_today_count: number;
  next_order: Order | null;
  timezone: string;
  period_start: string;
  period_end: string;
  generated_at: string;
}
const invalid = (): never => { throw new Error("Resumen de órdenes inválido"); };
function count(value: unknown): number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : invalid();
}
function stamp(value: unknown): string {
  if (typeof value !== "string") return invalid();
  const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$/.exec(value);
  const day = m ? Date.parse(`${m[1]}T00:00:00Z`) : NaN;
  if (!m || +m[2] > 23 || +m[3] > 59 || +m[4] > 59 || !Number.isFinite(day) || new Date(day).toISOString().slice(0,10) !== m[1] || !Number.isFinite(Date.parse(value))) return invalid();
  return value;
}
export function validateRiderOrderOverview(raw: unknown): RiderOrderOverview {
  const row = record(raw);
  if (row.schema !== 1 || row.scope !== "own_operational_orders" || typeof row.owner_rider_id !== "string" || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(row.owner_rider_id)) return invalid();
  if (typeof row.timezone !== "string" || !row.timezone) return invalid();
  try { new Intl.DateTimeFormat("es-VE", { timeZone: row.timezone }); } catch { return invalid(); }
  const active = count(row.active_count), completed = count(row.delivered_today_count);
  const start = stamp(row.period_start), end = stamp(row.period_end), generated = stamp(row.generated_at);
  const remainder = (value: string) => Number((/\.(\d+)(?:Z|[+-]\d{2}:\d{2})$/.exec(value)?.[1] ?? "").slice(3).padEnd(3, "0"));
  const reversed = Date.parse(start) > Date.parse(end) || (Date.parse(start) === Date.parse(end) && remainder(start) > remainder(end));
  if (end !== generated || reversed || Date.parse(end) - Date.parse(start) > 48 * 3600000) return invalid();
  const next = row.next_order === null ? null : validateHttpOrder(row.next_order);
  if ((active === 0) !== (next === null)) return invalid();
  if (next && (!ACTIVE.has(next.status) || next.assigned_rider_id !== row.owner_rider_id)) return invalid();
  return { schema: 1, scope: "own_operational_orders", owner_rider_id: row.owner_rider_id, active_count: active, delivered_today_count: completed, next_order: next, timezone: row.timezone, period_start: start, period_end: end, generated_at: generated };
}
export async function readRiderOrderOverview(): Promise<RiderOrderOverview> {
  const task = capturePrivateTask();
  const raw = await api.get<unknown>("/orders/my/overview");
  task.assertCurrent();
  return validateRiderOrderOverview(raw);
}
