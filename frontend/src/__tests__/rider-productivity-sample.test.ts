import { summarizeRiderOrders } from "@/lib/rider-productivity-sample";
import type { Order } from "@/services/order.service";
const reference = { today: "2026-10-29", generated_at: "2026-10-30T03:30:00Z", timezone: "America/Caracas" as const };
const order = (values: Partial<Order> = {}) => ({ id: "sample", status: "ENTREGADO", created_at: "2026-10-29T22:00:00Z", ...values } as Order);
test("unknown durations and SLA remain null", () => {
  const data = summarizeRiderOrders([order()], reference);
  expect(data.avg_time_minutes).toBeNull(); expect(data.sla_compliance_rate).toBeNull();
  expect(data.unknown_sla_count).toBe(1); expect(data.statusDistribution[2].value).toBe(1);
});
test("groups UTC midnight into the Caracas day and retains deadline equality", () => {
  const data = summarizeRiderOrders([order({ delivered_at: "2026-10-30T02:00:00Z", sla_deadline: "2026-10-30T02:00:00Z" })], reference);
  expect(data.dailyDeliveries.at(-1)).toMatchObject({ date: "2026-10-29", count: 1 });
  expect(data.avg_time_minutes).toBe(240); expect(data.sla_compliance_rate).toBe(100);
});
test("naive stored UTC timestamps agree with explicit UTC", () => {
  const raw = { created_at: "2026-10-29T22:00:00", delivered_at: "2026-10-30T02:00:00", sla_deadline: "2026-10-30T02:00:00" };
  expect(summarizeRiderOrders([order(raw)], reference)).toEqual(summarizeRiderOrders([order(Object.fromEntries(Object.entries(raw).map(([k,v]) => [k,v+"Z"])))], reference));
});
test.each(["invalid", "2026-02-30T00:00:00Z", "2026-10-30T04:00:00Z", "2026-10-29T24:00:00Z", "2026-10-29T23:60:00Z"])("rejects invalid or future completions: %s", (delivered_at) => {
  const data = summarizeRiderOrders([order({ delivered_at, sla_deadline: "2026-10-30T05:00:00Z" })], reference);
  expect(data.avg_time_minutes).toBeNull(); expect(data.sla_compliance_rate).toBeNull();
  expect(data.dailyDeliveries.every(d => d.count === 0)).toBe(true);
});
test("distinguishes valid zero duration from reversed time", () => {
  expect(summarizeRiderOrders([order({ delivered_at: "2026-10-29T22:00:00Z" })], reference).avg_time_minutes).toBe(0);
  expect(summarizeRiderOrders([order({ delivered_at: "2026-10-29T21:00:00Z" })], reference).avg_time_minutes).toBeNull();
});
test("excludes non-delivered orders and retains seven calendar days", () => {
  const data = summarizeRiderOrders([order({ status: "CANCELADO" }), order({ delivered_at: "2026-10-20T23:00:00Z" })], reference);
  expect(data.sampled_orders).toBe(2); expect(data.total_deliveries).toBe(1);
  expect(data.dailyDeliveries).toHaveLength(7); expect(data.dailyDeliveries.reduce((sum,d) => sum+d.count,0)).toBe(0);
});
test("marks a full sample and rejects overflow", () => {
  expect(summarizeRiderOrders(Array.from({ length: 200 }, () => order()), reference).sample_at_limit).toBe(true);
  expect(() => summarizeRiderOrders(Array.from({ length: 201 }, () => order()), reference)).toThrow();
});
test("rejects contradictory calendar reference", () => { expect(() => summarizeRiderOrders([], { ...reference, today: "2026-10-30" })).toThrow(); });
test('reports missing, invalid and future completion clocks without zero durations',()=>{
 const data=summarizeRiderOrders([order(),order({delivered_at:'2026-10-30T05:00:00Z'}),order({delivered_at:'2026-10-29T22:00:00Z'})],reference);
 expect(data).toMatchObject({total_deliveries:3,unknown_completion_count:2,known_duration_count:1,unknown_duration_count:2,avg_time_minutes:0});
});
test('a reversed duration remains unknown even with an evaluable completion clock',()=>{expect(summarizeRiderOrders([order({delivered_at:'2026-10-29T21:00:00Z'})],reference)).toMatchObject({unknown_completion_count:0,unknown_duration_count:1});});
test('rejects a runtime timezone outside the agreed Caracas calendar',()=>{expect(()=>summarizeRiderOrders([],{...reference,timezone:'UTC' as any})).toThrow();});
