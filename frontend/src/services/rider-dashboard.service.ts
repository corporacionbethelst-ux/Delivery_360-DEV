import { capturePrivateTask } from '@/lib/private-task';
import { orderQuoteId } from '@/lib/order-currency-quote';
import { riderService } from './rider.service';
import { riderExactService } from './rider-earnings-exact.service';
import { readRiderOrderOverview } from './rider-order-overview.service';

export class RiderDashboardIdentityError extends Error {
    constructor() { super('Identidad del panel por confirmar'); }
}
/** Correlate independent owner-scoped reads; never a joint database snapshot. */
export async function readRiderDashboard(userId: string) {
    orderQuoteId(userId);
    const task = capturePrivateTask();
    const [profileResult, reportResult, balanceResult, ordersResult] = await Promise.allSettled([
        riderService.getProfile(), riderExactService.report(userId),
        riderExactService.balance(userId), readRiderOrderOverview(),
    ]);
    task.assertCurrent();
    if (profileResult.status === 'rejected') throw profileResult.reason;
    const profile = profileResult.value;
    let riderId: string;
    try { riderId = orderQuoteId(profile?.id); } catch { throw new RiderDashboardIdentityError(); }
    if (profile.user_id != null && profile.user_id !== userId) throw new RiderDashboardIdentityError();
    const report = reportResult.status === 'fulfilled' ? reportResult.value : null;
    const balance = balanceResult.status === 'fulfilled' ? balanceResult.value : null;
    if ((report && (report.rider_id !== riderId || report.user_id !== userId)) || (balance && (balance.rider_id !== riderId || balance.user_id !== userId))) throw new RiderDashboardIdentityError();
    const overview = ordersResult.status === 'fulfilled' && ordersResult.value.owner_rider_id === riderId ? ordersResult.value : null;
    // Historical profiles may lack an owner; verified financial reads remain valid,
    // but GPS requires explicit ownership and a boolean server observation.
    return {
        riderId,
        gpsRiderId: profile.user_id === userId && typeof profile.is_online === 'boolean' ? riderId : null,
        initiallyOnline: profile.user_id === userId && profile.is_online === true,
        report, balance, overview,
    };
}
