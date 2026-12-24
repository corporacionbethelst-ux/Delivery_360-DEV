import { parseDashboardSnapshot } from '@/services/operational-dashboard.service';
import { dashboardSnapshot } from '../../test-utils/operational-dashboard';

function empty(start:string,end:string,zone:string,dates:string[]) {
 const d=dashboardSnapshot();d.period_start=start;d.period_end=end;d.generated_at=end;d.timezone=zone;
 d.summary.orders_created=0;d.summary.completed_deliveries=0;d.summary.sla_unknown_count=0;
 d.series=dates.map(date=>({date,orders_created:0,completed_deliveries:0}));return d;
}
it.each(['first','last','middle'])('rejects an omitted %s day even when totals still match', kind=>{
 const d=empty('2026-10-28T00:00:00Z','2026-10-30T12:00:00Z','UTC',['2026-10-28','2026-10-29','2026-10-30']);
 d.series.splice(kind==='first'?0:kind==='last'?2:1,1);expect(()=>parseDashboardSnapshot(d)).toThrow();
});
it('excludes midnight activity while retaining a canonical empty end bucket',()=>{
 const d=empty('2026-10-29T00:00:00Z','2026-10-30T00:00:00Z','UTC',['2026-10-29']);expect(parseDashboardSnapshot(d)).toEqual(d);
 d.series.push({date:'2026-10-30',orders_created:0,completed_deliveries:0});expect(parseDashboardSnapshot(d)).toEqual(d);
 d.series[1].orders_created=d.summary.orders_created=1;expect(()=>parseDashboardSnapshot(d)).toThrow();
});
it('accepts an empty current-day window at midnight',()=>{
 const d=empty('2026-10-30T04:00:00Z','2026-10-30T04:00:00Z','America/Caracas',['2026-10-30']);expect(parseDashboardSnapshot(d)).toEqual(d);
});
it.each([
 ['2026-03-08T05:00:00Z','2026-03-09T04:00:00Z','2026-03-08'],
 ['2026-11-01T04:00:00Z','2026-11-02T05:00:00Z','2026-11-01'],
])('uses local dates through DST: %s', (start,end,date)=>{
 const d=empty(start,end,'America/New_York',[date]);expect(parseDashboardSnapshot(d)).toEqual(d);
});
it.each(['2026-02-30T12:00:00Z','2026-10-30T24:00:00Z','2026-10-30T12:60:00Z','2026-10-30TnoonZ'])('rejects invalid timestamps %s', value=>{
 const d=dashboardSnapshot();d.generated_at=value;expect(()=>parseDashboardSnapshot(d)).toThrow();
});
it('rejects generation before the period ends',()=>{
 const d=dashboardSnapshot();d.generated_at=d.period_start;expect(()=>parseDashboardSnapshot(d)).toThrow();
});
it('bounds a malicious multi-year period without traversing its days',()=>{
 const d=dashboardSnapshot();d.period_end=d.generated_at='9999-12-30T12:00:00Z';expect(()=>parseDashboardSnapshot(d)).toThrow();
});

it('preserves the current day immediately after midnight at microsecond precision',()=>{
 const d=empty('2026-10-29T00:00:00Z','2026-10-30T00:00:00.000001Z','UTC',['2026-10-29','2026-10-30']);expect(parseDashboardSnapshot(d)).toEqual(d);
});

it('rejects a reversed interval within the same millisecond',()=>{
 const d=empty('2026-10-30T00:00:00.000002Z','2026-10-30T00:00:00.000001Z','UTC',['2026-10-30']);expect(()=>parseDashboardSnapshot(d)).toThrow();
});
it('rejects generation before the end within the same millisecond',()=>{
 const d=empty('2026-10-29T00:00:00Z','2026-10-30T00:00:00.000002Z','UTC',['2026-10-29','2026-10-30']);d.generated_at='2026-10-30T00:00:00.000001Z';expect(()=>parseDashboardSnapshot(d)).toThrow();
});
it('rejects nonzero cohorts in an empty half-open interval',()=>{
 const d=empty('2026-10-30T00:00:00Z','2026-10-30T00:00:00Z','UTC',['2026-10-30']);d.summary.orders_created=d.series[0].orders_created=1;expect(()=>parseDashboardSnapshot(d)).toThrow();
});

it.each([7,31])('preserves the server calendar_window %s-day zero bucket at midnight',days=>{
 const dates=Array.from({length:days},(_,index)=>{const day=new Date('2026-10-30T00:00:00Z');day.setUTCDate(day.getUTCDate()-days+1+index);return day.toISOString().slice(0,10);});
 const d=empty(dates[0]+'T00:00:00Z','2026-10-30T00:00:00Z','UTC',dates);expect(parseDashboardSnapshot(d)).toEqual(d);
});
