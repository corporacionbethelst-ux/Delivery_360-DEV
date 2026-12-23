import React from 'react';
import { act,cleanup,fireEvent,render,screen,renderHook } from '@testing-library/react';
import OperationalDashboard from '@/components/dashboard/OperationalDashboard';
import { useOperationalDashboard } from '@/hooks/useOperationalDashboard';
import { useAuthStore } from '@/stores/authStore';
import { storeTokens,clearStoredTokens } from '@/lib/auth-session';
import { getOperationalDashboard } from '@/services/operational-dashboard.service';
import { downloadCSV } from '@/lib/csv-export';
import { dashboardSnapshot } from '../../test-utils/operational-dashboard';
import { credentials,profile,deferred } from '../../test-utils/realtime';
jest.mock('@/services/operational-dashboard.service',()=>({...jest.requireActual('@/services/operational-dashboard.service'),getOperationalDashboard:jest.fn()}));
jest.mock('@/lib/csv-export',()=>({downloadCSV:jest.fn()}));
const get=jest.mocked(getOperationalDashboard),save=jest.mocked(downloadCSV);
beforeEach(()=>{localStorage.clear();storeTokens(credentials);useAuthStore.setState({user:profile,isAuthenticated:true,sessionRevision:1});get.mockReset().mockResolvedValue(dashboardSnapshot());save.mockReset().mockReturnValue(true);});
afterEach(()=>{cleanup();clearStoredTokens();});
it('downloads the displayed aggregate snapshot without extra HTTP',async()=>{
 render(<OperationalDashboard mode="manager"/>);await screen.findByTestId('Pedidos pendientes');fireEvent.click(screen.getByRole('button',{name:'Descargar actividad CSV'}));expect(get).toHaveBeenCalledTimes(1);expect(save).toHaveBeenCalledWith(expect.arrayContaining([expect.objectContaining({fecha:'2026-10-29',pedidos_por_fecha_creacion:5})]),'actividad_manager');
});
it('disables download while the next period is loading',async()=>{
 render(<OperationalDashboard mode="manager"/>);await screen.findByTestId('Pedidos pendientes');get.mockReturnValueOnce(deferred<ReturnType<typeof dashboardSnapshot>>().promise);fireEvent.change(screen.getByLabelText('Período'),{target:{value:'30'}});expect(screen.getByRole('button',{name:'Descargar actividad CSV'})).toBeDisabled();expect(save).not.toHaveBeenCalled();
});
it('shows a private central error if file preparation fails',async()=>{
 save.mockImplementation(()=>{throw Error('private details')});render(<OperationalDashboard mode="manager"/>);await screen.findByTestId('Pedidos pendientes');fireEvent.click(screen.getByRole('button',{name:'Descargar actividad CSV'}));expect(await screen.findByRole('dialog',{name:'No se pudo preparar la descarga'})).toBeInTheDocument();expect(screen.queryByText('private details')).not.toBeInTheDocument();
});
it.each(['logout','credentials','role','revision'])('an old callback cannot export after %s changes',async change=>{
 const {result}=renderHook(()=>useOperationalDashboard('manager',7));await act(async()=>{});const previous=result.current.currentSnapshot;expect(previous().summary.pending_orders).toBe(123);
 await act(async()=>{if(change==='logout')useAuthStore.setState({isAuthenticated:false});if(change==='credentials')storeTokens({...credentials,access_token:'replacement'});if(change==='role')useAuthStore.setState({user:{...profile,role:'REPARTIDOR'}});if(change==='revision')useAuthStore.setState({sessionRevision:2});});
 expect(()=>previous()).toThrow();expect(save).not.toHaveBeenCalled();
});

it('an old callback cannot download after the period changes',async()=>{
 const {result,rerender}=renderHook(({days})=>useOperationalDashboard('manager',days),{initialProps:{days:7}});await act(async()=>{});const previous=result.current.currentSnapshot;get.mockReturnValueOnce(deferred<ReturnType<typeof dashboardSnapshot>>().promise);rerender({days:30});expect(()=>previous()).toThrow();
});
it('an old callback cannot download after the panel unmounts',async()=>{
 const {result,unmount}=renderHook(()=>useOperationalDashboard('manager',7));await act(async()=>{});const previous=result.current.currentSnapshot;unmount();expect(()=>previous()).toThrow();
});
