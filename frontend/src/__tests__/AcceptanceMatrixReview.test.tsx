import React from 'react';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { AcceptanceMatrixReview } from '@/components/acceptance/AcceptanceMatrixReview';
import { ManagerPageBoundary } from '@/components/layout/ManagerPageBoundary';
import { readAcceptanceBatch } from '@/lib/local-evidence-file';
import { acceptanceMatrix } from '@/lib/acceptance-matrix';
import { initialResults, makeReport } from '@/lib/local-acceptance';
import { useAuthStore } from '@/stores/authStore';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
import { credentials, deferred, profile } from '../../test-utils/realtime';
jest.mock('@/lib/local-evidence-file',()=>({readAcceptanceBatch:jest.fn()}));
jest.mock('@/lib/feedback',()=>({toast:{info:jest.fn()}}));
jest.mock('next/navigation',()=>({useRouter:()=>({replace:jest.fn()})}));
const read=jest.mocked(readAcceptanceBatch),sha='a'.repeat(40);
const value=()=>acceptanceMatrix([makeReport({revision:sha,device:'PC',browser:'Chrome',operator_id:'11111111-1111-4111-8111-111111111111',operator_role:'GERENTE',started_at:'2026-12-23T00:00:00.000Z'},initialResults(),'2026-12-23T00:01:00.000Z')],sha);
beforeEach(()=>{localStorage.clear();storeTokens(credentials);useAuthStore.setState({user:profile,isAuthenticated:true,sessionRevision:1});read.mockReset();});
afterEach(()=>{cleanup();clearStoredTokens();});
function select(){fireEvent.change(screen.getByLabelText('Revisión Git de los informes'),{target:{value:sha}});fireEvent.change(screen.getByLabelText('Seleccionar informes de aceptación'),{target:{files:[new File(['{}'],'private-name.json')]}});}
test('explicit confirmation separates successful reading from applying a matrix',async()=>{read.mockResolvedValue(value());render(<AcceptanceMatrixReview/>);select();await screen.findByRole('dialog',{name:'Revisar selección de aceptación'});expect(screen.queryByTestId('acceptance-matrix')).toBeNull();fireEvent.click(screen.getByRole('button',{name:'Mostrar matriz revisada'}));expect(screen.getByTestId('acceptance-matrix')).toBeInTheDocument();});
test('confirmed clear invalidates a pending read before its result arrives',async()=>{const pending=deferred<ReturnType<typeof value>>();read.mockReturnValue(pending.promise);render(<AcceptanceMatrixReview/>);select();fireEvent.click(screen.getByRole('button',{name:'Retirar selección de aceptación'}));fireEvent.click(screen.getByRole('button',{name:'Retirar datos de aceptación'}));await act(async()=>pending.resolve(value()));expect(screen.queryByTestId('acceptance-matrix')).toBeNull();expect(screen.queryByRole('dialog')).toBeNull();expect(screen.getByLabelText('Revisión Git de los informes')).toHaveValue('');});
test('credentials replaced during a read cannot publish a preview',async()=>{const pending=deferred<ReturnType<typeof value>>();read.mockReturnValue(pending.promise);render(<AcceptanceMatrixReview/>);select();act(()=>storeTokens({...credentials,access_token:'replacement-token'}));await act(async()=>pending.resolve(value()));expect(screen.queryByRole('dialog')).toBeNull();expect(screen.queryByTestId('acceptance-matrix')).toBeNull();});
test('failure is private and does not reveal file names or raw payload',async()=>{read.mockRejectedValue(Error('private-name.json private-payload'));render(<AcceptanceMatrixReview/>);select();const dialog=await screen.findByRole('dialog',{name:'No se pudo revisar la aceptación'});expect(dialog).not.toHaveTextContent('private-name');expect(dialog).not.toHaveTextContent('private-payload');expect(screen.queryByTestId('acceptance-matrix')).toBeNull();});
test.each(['storage','focus'])('an idle %s observation retires visible data through its private boundary',async event=>{read.mockResolvedValue(value());render(<ManagerPageBoundary scope="review"><AcceptanceMatrixReview/></ManagerPageBoundary>);select();await screen.findByRole('dialog',{name:'Revisar selección de aceptación'});fireEvent.click(screen.getByRole('button',{name:'Mostrar matriz revisada'}));expect(screen.getByTestId('acceptance-matrix')).toBeInTheDocument();act(()=>{localStorage.removeItem('access_token');localStorage.removeItem('refresh_token');window.dispatchEvent(event==='storage'?new StorageEvent('storage',{key:'access_token',newValue:null}):new Event('focus'));});expect(screen.queryByTestId('acceptance-matrix')).toBeNull();});

test('an inactive live profile cannot start a private batch read', () => {
  render(<AcceptanceMatrixReview />);
  act(() => useAuthStore.setState({ user: { ...profile, is_active: false } }));
  select(); expect(read).not.toHaveBeenCalled(); expect(screen.queryByTestId('acceptance-matrix')).toBeNull();
});
test('deactivation during a private read cannot publish its preview', async () => {
  const pending = deferred<ReturnType<typeof value>>(); read.mockReturnValue(pending.promise);
  render(<AcceptanceMatrixReview />); select();
  act(() => useAuthStore.setState({ user: { ...profile, is_active: false } }));
  await act(async () => pending.resolve(value()));
  expect(screen.queryByRole('dialog')).toBeNull(); expect(screen.queryByTestId('acceptance-matrix')).toBeNull();
});
