import { parseDashboardSnapshot } from '@/services/operational-dashboard.service';
import { dashboardSnapshot } from '../../test-utils/operational-dashboard';
it.each(['orders_created', 'completed_deliveries'] as const)('rejects an inconsistent %s cohort', field => {
  const d=dashboardSnapshot(); d.series[0][field]++;
  expect(()=>parseDashboardSnapshot(d)).toThrow('Respuesta de métricas inválida');
});
it('rejects reversed days and unsafe aggregate totals',()=>{
  const d=dashboardSnapshot();d.series.reverse();expect(()=>parseDashboardSnapshot(d)).toThrow();
  d.series.reverse();d.series.forEach(p=>p.orders_created=Number.MAX_SAFE_INTEGER);expect(()=>parseDashboardSnapshot(d)).toThrow();
});
it.each(['pending_orders','riders_online'] as const)('rejects duplicate or empty %s identities', field=>{
  const d=dashboardSnapshot();
  if(field==='pending_orders') d.pending_orders=[{id:'same',number:null,status:'PENDIENTE',address:'Private',priority:null}];
  else d.riders_online=[{id:'same',lat:0,lng:0,recorded_at:d.generated_at}];
  (d[field] as unknown[]).push(d[field][0]);expect(()=>parseDashboardSnapshot(d)).toThrow();
  d[field].pop();d[field][0].id=' ';expect(()=>parseDashboardSnapshot(d)).toThrow();
});
it('rejects impossible subset counters',()=>{
  const d=dashboardSnapshot();d.summary.available_riders=d.summary.riders_online+1;expect(()=>parseDashboardSnapshot(d)).toThrow();
  d.summary.available_riders=0;d.summary.cancelled_orders=d.summary.orders_created+1;expect(()=>parseDashboardSnapshot(d)).toThrow();
});
it('retains valid zeros without mutating the source',()=>{
  const d=dashboardSnapshot();const original=JSON.stringify(d);expect(parseDashboardSnapshot(d)).toEqual(d);expect(JSON.stringify(d)).toBe(original);
  d.summary.orders_created=0;d.summary.completed_deliveries=0;d.summary.sla_unknown_count=0;d.series.forEach(p=>{p.orders_created=0;p.completed_deliveries=0;});expect(parseDashboardSnapshot(d).summary.orders_created).toBe(0);
});

it('rejects dates outside the declared local period',()=>{
 const d=dashboardSnapshot();d.series[0].date='2026-10-28';expect(()=>parseDashboardSnapshot(d)).toThrow();d.series[0].date='2026-10-29';d.series[1].date='2026-10-31';expect(()=>parseDashboardSnapshot(d)).toThrow();
});
