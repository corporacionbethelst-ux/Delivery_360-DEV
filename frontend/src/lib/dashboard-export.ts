import { parseDashboardSnapshot, type DashboardSnapshot } from '@/services/operational-dashboard.service';

/** Daily aggregate cohorts only: no customer, address, GPS, account or revenue data. */
export function dashboardActivityCSV(value: DashboardSnapshot): Array<Record<string, unknown>> {
  const snapshot = parseDashboardSnapshot(value);
  return snapshot.series.map(point => ({
    alcance: 'actividad_diaria_del_periodo_consultado',
    fecha: point.date,
    pedidos_por_fecha_creacion: point.orders_created,
    entregas_por_fecha_finalizacion: point.completed_deliveries,
    inicio_periodo: snapshot.period_start,
    fin_periodo_exclusivo: snapshot.period_end,
    zona_horaria: snapshot.timezone,
    consultado_en: snapshot.generated_at,
    fuente: snapshot.source,
    incluye_datos_financieros: false,
  }));
}
