import { act, cleanup, renderHook } from '@testing-library/react';
import { useLocalReviewTask } from '@/hooks/useLocalReviewTask';
import { useAuthStore } from '@/stores/authStore';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
import { credentials, profile } from '../../test-utils/realtime';

beforeEach(()=>{localStorage.clear();storeTokens(credentials);useAuthStore.setState({user:profile,isAuthenticated:true,sessionRevision:1});});
afterEach(()=>{cleanup();clearStoredTokens();});
test('permits a task only for the mounted authenticated manager',()=>{const {result}=renderHook(()=>useLocalReviewTask());const guard=result.current();expect(()=>guard()).not.toThrow();});
test.each(['OPERADOR','REPARTIDOR','CLIENTE','AUDITOR'])('rejects %s local access',role=>{useAuthStore.setState({user:{...profile,role:role as typeof profile.role}});const {result}=renderHook(()=>useLocalReviewTask());expect(()=>result.current()).toThrow();});
test('an account switch invalidates an already captured read',()=>{const {result}=renderHook(()=>useLocalReviewTask());const guard=result.current();act(()=>useAuthStore.setState({user:{...profile,id:'22222222-2222-4222-8222-222222222222'}}));expect(()=>guard()).toThrow();});
test('a role switch invalidates a read even between authorized roles',()=>{const {result}=renderHook(()=>useLocalReviewTask());const guard=result.current();act(()=>useAuthStore.setState({user:{...profile,role:profile.role==='GERENTE'?'SUPERADMIN':'GERENTE'}}));expect(()=>guard()).toThrow();});
test('credential replacement cannot make an older mounted review current again',()=>{const {result}=renderHook(()=>useLocalReviewTask());const guard=result.current();act(()=>storeTokens({...credentials,access_token:'replacement-token'}));expect(()=>guard()).toThrow();expect(()=>result.current()).toThrow();});
test('logout rejects both old and new tasks',()=>{const {result}=renderHook(()=>useLocalReviewTask());const guard=result.current();act(()=>useAuthStore.setState({user:null,isAuthenticated:false}));expect(()=>guard()).toThrow();expect(()=>result.current()).toThrow();});
test('a read completed after unmount is discarded',()=>{const {result,unmount}=renderHook(()=>useLocalReviewTask());const guard=result.current();unmount();expect(()=>guard()).toThrow();});

test('an inactive manager cannot begin a local review', () => {
  useAuthStore.setState({ user: { ...profile, is_active: false } });
  const { result } = renderHook(() => useLocalReviewTask());
  expect(() => result.current()).toThrow();
});
test('deactivation invalidates an already captured private task', () => {
  const { result } = renderHook(() => useLocalReviewTask());
  const guard = result.current();
  act(() => useAuthStore.setState({ user: { ...profile, is_active: false } }));
  expect(() => guard()).toThrow();
  expect(() => result.current()).toThrow();
});
