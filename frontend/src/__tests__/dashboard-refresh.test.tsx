import { act,cleanup,renderHook } from '@testing-library/react';
import { useOperationalDashboard } from '@/hooks/useOperationalDashboard';
import { useAuthStore } from '@/stores/authStore';
import { storeTokens,clearStoredTokens } from '@/lib/auth-session';
import { getOperationalDashboard } from '@/services/operational-dashboard.service';
import { dashboardSnapshot } from '../../test-utils/operational-dashboard';
import { credentials,profile,deferred } from '../../test-utils/realtime';
jest.mock('@/services/operational-dashboard.service',()=>({...jest.requireActual('@/services/operational-dashboard.service'),getOperationalDashboard:jest.fn()}));
const get=jest.mocked(getOperationalDashboard);
beforeEach(()=>{localStorage.clear();storeTokens(credentials);useAuthStore.setState({user:profile,isAuthenticated:true,sessionRevision:1});get.mockReset().mockResolvedValue(dashboardSnapshot());});
afterEach(()=>{cleanup();clearStoredTokens();});
it('invalidates an old download callback synchronously before a refresh renders',async()=>{
 const {result}=renderHook(()=>useOperationalDashboard('manager',7));await act(async()=>{});
 const old=result.current.currentSnapshot;expect(old()).toEqual(dashboardSnapshot());
 get.mockReturnValueOnce(deferred<ReturnType<typeof dashboardSnapshot>>().promise);
 act(()=>{result.current.refresh();expect(()=>old()).toThrow();});
 expect(result.current.data).toBeNull();expect(result.current.loading).toBe(true);
});
it('batches repeated refresh requests and only exposes the new completed snapshot',async()=>{
 const {result}=renderHook(()=>useOperationalDashboard('manager',7));await act(async()=>{});
 const old=result.current.currentSnapshot;const next=deferred<ReturnType<typeof dashboardSnapshot>>();get.mockReturnValueOnce(next.promise);
 act(()=>{result.current.refresh();result.current.refresh();expect(()=>old()).toThrow();});
 expect(get).toHaveBeenCalledTimes(2);expect(result.current.data).toBeNull();
 const value=dashboardSnapshot();value.summary.pending_orders=124;await act(async()=>next.resolve(value));
 expect(result.current.currentSnapshot().summary.pending_orders).toBe(124);expect(()=>old()).toThrow();
});
