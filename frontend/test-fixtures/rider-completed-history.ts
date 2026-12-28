import type { CompletedDeliveryPage } from "../src/services/rider-delivery-history.service";
export const HISTORY_RIDER = "00000000-0000-4000-a000-000000000310";
export const HISTORY_USER = "00000000-0000-4000-a000-000000000311";
export function completedPage(total = 1, offset = 0): CompletedDeliveryPage {
    return { version: 1, scope: "own_completed_deliveries", owner_rider_id: HISTORY_RIDER, total, undated_count: 0, limit: 10, offset, timezone: "America/Caracas", generated_at: "2026-10-30T03:30:00.123456Z",
        items: Array.from({ length: Math.min(10, Math.max(0, total - offset)) }, (_, i) => ({ id: `00000000-0000-4000-a000-${String(offset + i + 1).padStart(12, "0")}`, order_id: `00000000-0000-4000-b000-${String(offset + i + 1).padStart(12, "0")}`, rider_id: HISTORY_RIDER, status: "COMPLETADA", customer_name: `Cliente ${offset + i + 1}`, external_id: `H-${offset + i + 1}`, completed_at: `2026-10-29T12:00:${String(59 - (offset + i) % 60).padStart(2, "0")}Z` })) };
}
