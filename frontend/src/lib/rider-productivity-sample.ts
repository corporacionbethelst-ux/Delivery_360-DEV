import type { Order } from "@/services/order.service";

export const PRODUCTIVITY_ORDER_LIMIT = 200;

// Legacy order timestamps without an offset persist UTC, never browser-local time.
function instant(value: unknown): number | null {
  if (typeof value !== "string") return null;
  const match = /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(Z|[+-]\d{2}:\d{2})?$/.exec(value);
  if (!match || +match[2] > 23 || +match[3] > 59 || +match[4] > 59) return null;
  const day = Date.parse(`${match[1]}T00:00:00Z`);
  if (!Number.isFinite(day) || new Date(day).toISOString().slice(0, 10) !== match[1]) return null;
  const result = Date.parse(match[5] ? value : `${value}Z`);
  return Number.isFinite(result) ? result : null;
}

export function summarizeRiderOrders(
  orders: Order[],
  reference: { today: string; generated_at: string; timezone: "America/Caracas" },
) {
  const cutoff = instant(reference.generated_at);
  const day = Date.parse(`${reference.today}T12:00:00Z`);
  if (reference.timezone !== "America/Caracas" || cutoff === null || !Number.isFinite(day) || new Date(day).toISOString().slice(0, 10) !== reference.today || orders.length > PRODUCTIVITY_ORDER_LIMIT) {
    throw new Error("Muestra de productividad inválida");
  }
  const formatter = new Intl.DateTimeFormat("en-CA", { timeZone: reference.timezone, year: "numeric", month: "2-digit", day: "2-digit" });
  const localDay = (stamp: number) => {
    const parts = formatter.formatToParts(new Date(stamp));
    return ["year", "month", "day"].map((type) => parts.find((p) => p.type === type)!.value).join("-");
  };
  if (localDay(cutoff) !== reference.today) throw new Error("Calendario de productividad contradictorio");
  const completed = orders.filter((order) => order.status === "ENTREGADO");
  const durations: number[] = [], sla: boolean[] = [];
  const dailyDeliveries = Array.from({ length: 7 }, (_, index) => {
    const date = new Date(day - (6 - index) * 86400000).toISOString().slice(0, 10);
    return { date, day: new Intl.DateTimeFormat("es-VE", { weekday: "short", timeZone: "UTC" }).format(new Date(`${date}T12:00:00Z`)), count: 0 };
  });
  let unknown_completion_count = 0;
  for (const order of completed) {
    const end = instant(order.delivered_at);
    if (end === null || end > cutoff) { unknown_completion_count++; continue; }
    const start = instant(order.accepted_at ?? order.created_at);
    if (start !== null && end >= start) durations.push((end - start) / 60000);
    const deadline = instant(order.sla_deadline);
    if (deadline !== null) sla.push(end <= deadline);
    const cohort = dailyDeliveries.find((entry) => entry.date === localDay(end));
    if (cohort) cohort.count += 1;
  }
  const onTime = sla.filter(Boolean).length;
  return {
    sampled_orders: orders.length,
    sample_at_limit: orders.length === PRODUCTIVITY_ORDER_LIMIT,
    total_deliveries: completed.length,
    avg_time_minutes: durations.length ? durations.reduce((a, b) => a + b, 0) / durations.length : null,
    sla_compliance_rate: sla.length ? onTime / sla.length * 100 : null,
    known_duration_count: durations.length,
    unknown_duration_count: completed.length - durations.length,
    unknown_completion_count,
    unknown_sla_count: completed.length - sla.length,
    dailyDeliveries,
    statusDistribution: [
      { name: "A tiempo", value: onTime, color: "#10b981" },
      { name: "Retraso", value: sla.length - onTime, color: "#f43f5e" },
      { name: "Sin SLA confirmado", value: completed.length - sla.length, color: "#94a3b8" },
    ],
  };
}
