import { dashboardReport } from '@/lib/dashboard-report';
import { parseDashboardSnapshot } from '@/services/operational-dashboard.service';
import { ACCEPTANCE_FILE_LIMIT } from '@/lib/acceptance-file';
import { readLocalEvidence } from '@/lib/local-evidence-file';

const invalid=():never=>{throw Error('Resumen operativo no verificable.');};
const exact=(v:unknown,names:string[]):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join(',')===[...names].sort().join(',');

/** Parse finite JSON with unique decoded keys, bounded nesting and node count. */
export function parseOperationalJson(raw:string):unknown {
  if(typeof raw!=='string'||!raw.length||new TextEncoder().encode(raw).length>ACCEPTANCE_FILE_LIMIT)return invalid();
  let at=0,nodes=0;
  const ws=()=>{while(at<raw.length&&/[\x20\t\r\n]/.test(raw[at]))at++;};
  const string=():string=>{const start=at++;while(at<raw.length){if(raw[at]==='\\'){at+=2;continue;}if(raw[at++]==='"')return JSON.parse(raw.slice(start,at));}return invalid();};
  const value=(depth:number):void=>{
    if(depth>10||++nodes>2000)return invalid();ws();const token=raw[at];
    if(token==='{') {at++;ws();const seen=new Set<string>();if(raw[at]==='}'){at++;return;}
      while(at<raw.length){if(raw[at]!=='"')return invalid();const key=string();if(seen.has(key))return invalid();seen.add(key);ws();if(raw[at++]!==':')return invalid();value(depth+1);ws();if(raw[at]==='}'){at++;return;}if(raw[at++]!==',')return invalid();ws();}return invalid();}
    if(token==='['){at++;ws();if(raw[at]===']'){at++;return;}while(at<raw.length){value(depth+1);ws();if(raw[at]===']'){at++;return;}if(raw[at++]!==',')return invalid();}return invalid();}
    if(token==='"'){string();return;}
    const literal=/^(true|false|null|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)/.exec(raw.slice(at));
    if(!literal)return invalid();if(!['true','false','null'].includes(literal[0])&&!Number.isFinite(Number(literal[0])))return invalid();at+=literal[0].length;
  };
  try{value(0);ws();if(at!==raw.length)return invalid();return JSON.parse(raw);}catch{return invalid();}
}

export function validateOperationalReport(data:unknown) {
  if(!exact(data,['schema','version','source','period','period_cohorts','current_state','daily_activity','financials_included','identities_included','acceptance_verified'])
    ||data.schema!=='delivery360.operational-summary'||data.version!==1||data.source!=='database_snapshot'
    ||data.financials_included!==false||data.identities_included!==false||data.acceptance_verified!==false
    ||!exact(data.period,['start','end_exclusive','timezone','generated_at'])
    ||!exact(data.period_cohorts,['orders_created','completed_deliveries','sla_percent','sla_known_count','sla_unknown_count','avg_delivery_minutes','valid_duration_count'])
    ||!exact(data.current_state,['pending_orders','in_progress_orders','active_deliveries','riders_online','available_riders','active_shifts','open_alerts'])
    ||!Array.isArray(data.daily_activity)||!data.daily_activity.every(p=>exact(p,['date','orders_created','completed_deliveries'])))return invalid();
  // Reuse the live contract for count, chronology, calendar and cohort invariants.
  return dashboardReport(parseDashboardSnapshot({summary:{...data.period_cohorts,...data.current_state,cancelled_orders:0,active_users:0},
    series:data.daily_activity,period_start:data.period.start,period_end:data.period.end_exclusive,
    timezone:data.period.timezone,generated_at:data.period.generated_at,pending_orders:[],riders_online:[],
    queue_truncated:false,positions_truncated:false,source:data.source,financials_available:false}));
}
export const readOperationalReport=(raw:string)=>validateOperationalReport(parseOperationalJson(raw));
export type OperationalReport=ReturnType<typeof validateOperationalReport>;
export async function readOperationalFile(file:File,guard:()=>void){const report=readOperationalReport(await readLocalEvidence(file,guard));guard();return report;}
