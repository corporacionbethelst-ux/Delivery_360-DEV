import { dashboardActivityCSV } from '@/lib/dashboard-export';
import { serializeCSV } from '@/lib/csv-export';
import { dashboardSnapshot } from '../../test-utils/operational-dashboard';
it('exports all daily rows with the original period and distinct cohorts',()=>{
 const d=dashboardSnapshot(),rows=dashboardActivityCSV(d);expect(rows).toHaveLength(2);
 expect(rows[0]).toMatchObject({fecha:'2026-10-29',pedidos_por_fecha_creacion:5,entregas_por_fecha_finalizacion:1,inicio_periodo:d.period_start,fin_periodo_exclusivo:d.period_end,consultado_en:d.generated_at,zona_horaria:'UTC',incluye_datos_financieros:false});
 expect(rows[1].pedidos_por_fecha_creacion).toBe(7);
});
it('omits destinations, GPS, account identity and arbitrary fields',()=>{
 const d=dashboardSnapshot();d.pending_orders=[{id:'order',number:'secret-number',status:'PENDIENTE',address:'private-address',priority:null}];d.riders_online=[{id:'private-rider',lat:10,lng:-66,recorded_at:d.generated_at}];
 const result=serializeCSV(dashboardActivityCSV(d));expect(result).not.toMatch(/private-address|private-rider|secret-number|pending_orders|lat|lng/);
});
it('rejects inconsistent aggregates instead of downloading partial totals',()=>{
 const d=dashboardSnapshot();d.series[0].orders_created++;expect(()=>dashboardActivityCSV(d)).toThrow();
});
it('does not mutate source and retains numeric zero',()=>{
 const d=dashboardSnapshot(),original=JSON.stringify(d);dashboardActivityCSV(d);expect(JSON.stringify(d)).toBe(original);
 d.series[0].orders_created=0;d.summary.orders_created=7;expect(dashboardActivityCSV(d)[0].pedidos_por_fecha_creacion).toBe(0);
});
