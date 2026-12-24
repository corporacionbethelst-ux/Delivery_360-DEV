import { dashboardReport, downloadDashboardReport } from '@/lib/dashboard-report';
import { dashboardSnapshot } from '../../test-utils/operational-dashboard';
import { toast } from '@/lib/feedback';
jest.mock('@/lib/feedback',()=>({toast:{info:jest.fn()}}));
it('keeps period cohorts and current state separate with original context',()=>{
 const d=dashboardSnapshot(),r=dashboardReport(d);
 expect(r.period).toEqual({start:d.period_start,end_exclusive:d.period_end,timezone:d.timezone,generated_at:d.generated_at});
 expect(r.period_cohorts).toMatchObject({orders_created:12,completed_deliveries:3,sla_percent:null,avg_delivery_minutes:null});
 expect(r.current_state).toMatchObject({pending_orders:123,riders_online:8});
 expect(r.daily_activity).toEqual(d.series);expect(r.acceptance_verified).toBe(false);
});
it('omits identities, destinations, GPS, accounts and financial data',()=>{
 const d=dashboardSnapshot();d.pending_orders=[{id:'private-id',number:'private-number',status:'PENDIENTE',address:'private-address',priority:null}];
 d.riders_online=[{id:'private-rider',lat:10,lng:-66,recorded_at:d.generated_at}];
 const text=JSON.stringify(dashboardReport(d));for(const value of ['private-id','private-number','private-address','private-rider','last_lat','active_users','cancelled_orders'])expect(text).not.toContain(value);
});
it('does not share mutable objects with its source',()=>{
 const d=dashboardSnapshot(),original=JSON.stringify(d),r=dashboardReport(d);r.daily_activity[0].orders_created=999;
 expect(JSON.stringify(d)).toBe(original);
});
it('rejects incoherent cohorts before preparing a copy',()=>{
 const d=dashboardSnapshot();d.summary.orders_created++;expect(()=>dashboardReport(d)).toThrow();
});
describe('private report download',()=>{
 let click:jest.SpyInstance;
 beforeEach(()=>{jest.useFakeTimers();URL.createObjectURL=jest.fn(()=> 'blob:report');URL.revokeObjectURL=jest.fn();click=jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});});
 afterEach(()=>{jest.runOnlyPendingTimers();jest.useRealTimers();click.mockRestore();});
 it('prepares a JSON blob and releases its URL without HTTP',()=>{
   downloadDashboardReport(dashboardSnapshot(),'manager',()=>true);expect(click).toHaveBeenCalledTimes(1);
   expect((URL.createObjectURL as jest.Mock).mock.calls[0][0].type).toBe('application/json;charset=utf-8');
   expect(document.querySelector('a[download]')).toBeNull();jest.runOnlyPendingTimers();expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:report');expect(toast.info).toHaveBeenCalledWith('Resumen operativo preparado');
 });
 it('blocks an obsolete snapshot before creating a blob',()=>{
   expect(()=>downloadDashboardReport(dashboardSnapshot(),'manager',()=>false)).toThrow();expect(URL.createObjectURL).not.toHaveBeenCalled();expect(click).not.toHaveBeenCalled();
 });
 it('rechecks the session immediately before clicking and still cleans up',()=>{
   const guard=jest.fn().mockReturnValueOnce(true).mockReturnValue(false);
   expect(()=>downloadDashboardReport(dashboardSnapshot(),'operator',guard)).toThrow();expect(click).not.toHaveBeenCalled();jest.runOnlyPendingTimers();expect(URL.revokeObjectURL).toHaveBeenCalled();expect(document.querySelector('a[download]')).toBeNull();
 });
 it('rejects an unknown mode before creating a blob',()=>{
   expect(()=>downloadDashboardReport(dashboardSnapshot(),'bad' as 'manager',()=>true)).toThrow();expect(URL.createObjectURL).not.toHaveBeenCalled();
 });
});
