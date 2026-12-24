import { acceptanceSummary, acceptanceSummaryCSV, downloadLocalEvidence, operationalComparisonCSV } from '@/lib/local-evidence-export';
import { acceptanceMatrix } from '@/lib/acceptance-matrix';
import { initialResults, makeReport } from '@/lib/local-acceptance';
import { dashboardReport } from '@/lib/dashboard-report';
import { compareOperationalReports } from '@/lib/operational-report-compare';
import { dashboardSnapshot } from '../../test-utils/operational-dashboard';
const sha='a'.repeat(40);
const matrix=()=>acceptanceMatrix([makeReport({revision:sha,device:'private-device',browser:'private-browser',operator_id:'11111111-1111-4111-8111-111111111111',operator_role:'GERENTE',started_at:'2026-12-23T00:00:00.000Z'},initialResults().map(r=>({...r,status:'failed',note:'private-note'})),'2026-12-23T00:01:00.000Z')],sha);
test('acceptance exports retain all fifteen cases without identities, notes or device metadata',()=>{const m=matrix(),r=acceptanceSummary(m);expect(r.cases).toHaveLength(15);const raw=JSON.stringify(r)+acceptanceSummaryCSV(m);for(const secret of ['private-device','private-browser','private-note','11111111-1111-4111-8111-111111111111'])expect(raw).not.toContain(secret);expect(r.acceptance_verified||r.changes_readiness||r.authenticity_verified).toBe(false);expect(acceptanceSummaryCSV(m).split('\r\n')).toHaveLength(17);});
test('comparison CSV retains context and separate daily/period/current scopes',()=>{const a=dashboardReport(dashboardSnapshot()),b=dashboardReport(dashboardSnapshot());b.current_state.pending_orders--;const c=compareOperationalReports(a,b),csv=operationalComparisonCSV(c);expect(csv).toContain('period_cohort');expect(csv).toContain('current_state');expect(csv).toContain('daily_activity');expect(csv).toContain('"-1"');expect(csv.split('\r\n')).toHaveLength(2+c.cohorts.length+c.current_state.length+c.daily_activity.length*2);});
describe('bound downloads',()=>{
 let click:jest.SpyInstance;
 beforeEach(()=>{jest.useFakeTimers();URL.createObjectURL=jest.fn(()=>'blob:local');URL.revokeObjectURL=jest.fn();click=jest.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{});});
 afterEach(()=>{jest.runOnlyPendingTimers();jest.useRealTimers();click.mockRestore();});
 test('guard failure before creation leaves no blob',()=>{expect(()=>downloadLocalEvidence('{}','application/json','out.json',()=>{throw Error('changed');})).toThrow();expect(URL.createObjectURL).not.toHaveBeenCalled();});
 test('guard failure immediately before click still cleans resources',()=>{let n=0;expect(()=>downloadLocalEvidence('{}','application/json','out.json',()=>{if(++n===2)throw Error('changed');})).toThrow();expect(click).not.toHaveBeenCalled();expect(document.querySelector('a[download]')).toBeNull();jest.runOnlyPendingTimers();expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:local');});
 test('click failure still removes link and URL',()=>{click.mockImplementation(()=>{throw Error('browser refused');});expect(()=>downloadLocalEvidence('{}','application/json','out.json',()=>{})).toThrow();expect(document.querySelector('a[download]')).toBeNull();jest.runOnlyPendingTimers();expect(URL.revokeObjectURL).toHaveBeenCalled();});
 test('successful download is explicit and cleans up',()=>{downloadLocalEvidence('{}','application/json','out.json',()=>{});expect(click).toHaveBeenCalledTimes(1);expect(document.querySelector('a[download]')).toBeNull();});
});
