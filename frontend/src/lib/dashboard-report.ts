import { parseDashboardSnapshot, type DashboardSnapshot, type DashboardMode } from '@/services/operational-dashboard.service';
import { toast } from '@/lib/feedback';

/** An aggregate operational copy, never a payment or acceptance certificate. */
export function dashboardReport(value: DashboardSnapshot) {
  const d = parseDashboardSnapshot(value), s = d.summary;
  return {
    schema: 'delivery360.operational-summary', version: 1,
    source: d.source,
    period: { start: d.period_start, end_exclusive: d.period_end, timezone: d.timezone, generated_at: d.generated_at },
    period_cohorts: {
      orders_created: s.orders_created, completed_deliveries: s.completed_deliveries,
      sla_percent: s.sla_percent, sla_known_count: s.sla_known_count, sla_unknown_count: s.sla_unknown_count,
      avg_delivery_minutes: s.avg_delivery_minutes, valid_duration_count: s.valid_duration_count,
    },
    current_state: {
      pending_orders: s.pending_orders, in_progress_orders: s.in_progress_orders,
      active_deliveries: s.active_deliveries, riders_online: s.riders_online,
      available_riders: s.available_riders, active_shifts: s.active_shifts, open_alerts: s.open_alerts,
    },
    daily_activity: d.series.map(point => ({ ...point })),
    financials_included: false, identities_included: false, acceptance_verified: false,
  };
}

export function downloadDashboardReport(value: DashboardSnapshot, mode: DashboardMode, isCurrent: () => boolean): void {
  if (!['manager', 'operator'].includes(mode)) throw Error('Panel inválido');
  const report = dashboardReport(value);
  const contents = JSON.stringify(report, null, 2) + '\n';
  if (!isCurrent()) throw Error('Consulta cambiada');
  const url = URL.createObjectURL(new Blob([contents], { type: 'application/json;charset=utf-8' }));
  let link: HTMLAnchorElement | undefined;
  try {
    link = document.createElement('a'); link.href = url;
    link.download = `resumen_operativo_${mode}_${report.period.generated_at.slice(0, 10)}.json`;
    link.style.visibility = 'hidden'; document.body.appendChild(link);
    if (!isCurrent()) throw Error('Consulta cambiada');
    link.click(); toast.info('Resumen operativo preparado');
  } finally {
    link?.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
