import { validateOperationalReport, type OperationalReport } from '@/lib/operational-report-file';

const stamp=(value:string)=>BigInt(Date.parse(value))*BigInt(1000000)+BigInt((/\.(\d+)(?:Z|[+-]\d\d:\d\d)$/.exec(value)?.[1]??'').slice(3).padEnd(6,'0'));
export function compareOperationalReports(beforeInput:OperationalReport,afterInput:OperationalReport) {
  const before=validateOperationalReport(beforeInput),after=validateOperationalReport(afterInput);
  if(before.period.timezone!==after.period.timezone||stamp(before.period.start)!==stamp(after.period.start)
    ||stamp(after.period.end_exclusive)<stamp(before.period.end_exclusive)||stamp(after.period.generated_at)<stamp(before.period.generated_at))
    throw Error('Se necesita el mismo inicio y calendario, con fin y consulta posteriores no anteriores.');
  const difference=(a:number|null,b:number|null)=>a===null||b===null?null:b-a;
  const cohorts=(Object.keys(before.period_cohorts) as Array<keyof OperationalReport['period_cohorts']>).map(key=>({
    metric:key,before:before.period_cohorts[key],after:after.period_cohorts[key],difference:difference(before.period_cohorts[key],after.period_cohorts[key]),
    unit:key==='sla_percent'?'percentage_points':key==='avg_delivery_minutes'?'minutes':'count',
  }));
  const current=(Object.keys(before.current_state) as Array<keyof OperationalReport['current_state']>).map(key=>({metric:key,
    before:before.current_state[key],after:after.current_state[key],difference:after.current_state[key]-before.current_state[key],unit:'count',
  }));
  const dates=[...new Set([...before.daily_activity,...after.daily_activity].map(p=>p.date))].sort();
  const daily=dates.map(date=>{const a=before.daily_activity.find(p=>p.date===date),b=after.daily_activity.find(p=>p.date===date);return {
    date,orders_created_before:a?.orders_created??null,orders_created_after:b?.orders_created??null,
    orders_created_difference:a&&b?b.orders_created-a.orders_created:null,
    completed_deliveries_before:a?.completed_deliveries??null,completed_deliveries_after:b?.completed_deliveries??null,
    completed_deliveries_difference:a&&b?b.completed_deliveries-a.completed_deliveries:null,
  };});
  return {schema:'delivery360.operational-comparison',version:1,
    period:{start:before.period.start,end_exclusive:before.period.end_exclusive,timezone:before.period.timezone},
    period_after:{start:after.period.start,end_exclusive:after.period.end_exclusive,timezone:after.period.timezone},
    same_interval:stamp(before.period.end_exclusive)===stamp(after.period.end_exclusive),
    generated_before:before.period.generated_at,generated_after:after.period.generated_at,
    cohorts,current_state:current,daily_activity:daily,authenticity_verified:false,acceptance_verified:false,changes_readiness:false,
    financials_included:false,identities_included:false,
  };
}
export type OperationalComparison=ReturnType<typeof compareOperationalReports>;
export const operationalMetricLabels:Record<string,string>={orders_created:'Pedidos creados',completed_deliveries:'Entregas completadas',sla_percent:'SLA conocido',sla_known_count:'Resultados SLA conocidos',sla_unknown_count:'Resultados SLA desconocidos',avg_delivery_minutes:'Duración media',valid_duration_count:'Entregas con duración válida',pending_orders:'Pedidos pendientes',in_progress_orders:'Pedidos en proceso',active_deliveries:'Entregas en curso',riders_online:'Repartidores conectados',available_riders:'Repartidores disponibles',active_shifts:'Turnos en curso',open_alerts:'Alertas abiertas'};
