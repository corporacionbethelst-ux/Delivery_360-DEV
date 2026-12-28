import { capturePrivateTask } from '@/lib/private-task';
import { orderQuoteId } from '@/lib/order-currency-quote';
import { PRODUCTIVITY_ORDER_LIMIT, summarizeRiderOrders } from '@/lib/rider-productivity-sample';
import { validateRiderReport } from '@/lib/rider-earnings-exact';
import { riderService } from './rider.service';
import { riderExactService } from './rider-earnings-exact.service';
import { orderService, type Order } from './order.service';

export class ProductivityIdentityError extends Error {
    constructor() { super('Identidad de productividad por confirmar'); }
}
export function readProductivitySnapshot(profile: unknown, earnings: unknown, orders: Order[], userId: string) {
    orderQuoteId(userId);
    if (!profile || typeof profile !== 'object' || Array.isArray(profile)) throw new ProductivityIdentityError();
    const row = profile as Record<string, unknown>;
    let riderId: string;
    try { riderId = orderQuoteId(row.id); } catch { throw new ProductivityIdentityError(); }
    if (row.user_id !== userId) throw new ProductivityIdentityError();
    if (!earnings || typeof earnings !== 'object' || Array.isArray(earnings) || (earnings as Record<string, unknown>).user_id !== userId || (earnings as Record<string, unknown>).rider_id !== riderId) throw new ProductivityIdentityError();
    const report = validateRiderReport(earnings, userId);
    if (report.rider_id !== riderId || !Array.isArray(orders) || orders.some(o => !o || o.assigned_rider_id !== riderId || (o.rider_id != null && o.rider_id !== riderId))) throw new ProductivityIdentityError();
    const seen = new Set<string>();
    for (const order of orders) {
        orderQuoteId(order.id);
        if (seen.has(order.id)) throw new Error('Muestra de productividad por confirmar');
        seen.add(order.id);
    }
    return {
        ...summarizeRiderOrders(orders, report),
        rider_id: riderId,
        total_earnings: report.lifetime.credit_usd,
        level: Number.isSafeInteger(row.level) && Number(row.level) >= 1 ? Number(row.level) : null,
        points: Number.isSafeInteger(row.total_points) && Number(row.total_points) >= 0 ? Number(row.total_points) : null,
        reference_day: report.today,
        generated_at: report.generated_at,
    };
}
export type ProductivityStats = ReturnType<typeof readProductivitySnapshot>;
export async function readRiderProductivity(userId: string): Promise<ProductivityStats> {
    orderQuoteId(userId);
    const task = capturePrivateTask();
    const [profile, earnings, orders] = await Promise.all([
        riderService.getProfile(), riderExactService.report(userId),
        orderService.getAll({ limit: PRODUCTIVITY_ORDER_LIMIT }),
    ]);
    task.assertCurrent();
    return readProductivitySnapshot(profile, earnings, orders, userId);
}
