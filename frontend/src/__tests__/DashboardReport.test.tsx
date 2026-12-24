import React from 'react';
import { cleanup,fireEvent,render,screen } from '@testing-library/react';
import OperationalDashboard from '@/components/dashboard/OperationalDashboard';
import { useAuthStore } from '@/stores/authStore';
import { storeTokens,clearStoredTokens } from '@/lib/auth-session';
import { getOperationalDashboard } from '@/services/operational-dashboard.service';
import { downloadDashboardReport } from '@/lib/dashboard-report';
import { dashboardSnapshot } from '../../test-utils/operational-dashboard';
import { credentials,profile,deferred } from '../../test-utils/realtime';
jest.mock('@/services/operational-dashboard.service',()=>({...jest.requireActual('@/services/operational-dashboard.service'),getOperationalDashboard:jest.fn()}));
jest.mock('@/lib/dashboard-report',()=>({downloadDashboardReport:jest.fn()}));
const get=jest.mocked(getOperationalDashboard),save=jest.mocked(downloadDashboardReport);
beforeEach(()=>{localStorage.clear();storeTokens(credentials);useAuthStore.setState({user:profile,isAuthenticated:true,sessionRevision:1});get.mockReset().mockResolvedValue(dashboardSnapshot());save.mockReset();});
afterEach(()=>{cleanup();clearStoredTokens();});
it('exports the displayed summary without an additional request',async()=>{
 render(<OperationalDashboard mode="manager"/>);await screen.findByTestId('Pedidos pendientes');fireEvent.click(screen.getByRole('button',{name:'Descargar resumen JSON'}));
 expect(save).toHaveBeenCalledWith(expect.objectContaining({source:'database_snapshot'}),'manager',expect.any(Function));expect(get).toHaveBeenCalledTimes(1);expect(save.mock.calls[0][2]()).toBe(true);
});
it('shows a private central error on preparation failure',async()=>{
 save.mockImplementation(()=>{throw Error('private details')});render(<OperationalDashboard mode="manager"/>);await screen.findByTestId('Pedidos pendientes');fireEvent.click(screen.getByRole('button',{name:'Descargar resumen JSON'}));
 expect(await screen.findByRole('dialog',{name:'No se pudo preparar la descarga'})).toBeInTheDocument();expect(screen.queryByText('private details')).toBeNull();
});
it('disables summary download and clears old metrics while refreshing',async()=>{
 render(<OperationalDashboard mode="manager"/>);await screen.findByTestId('Pedidos pendientes');get.mockReturnValueOnce(deferred<ReturnType<typeof dashboardSnapshot>>().promise);fireEvent.click(screen.getByRole('button',{name:'Actualizar'}));
 expect(screen.getByRole('button',{name:'Descargar resumen JSON'})).toBeDisabled();expect(screen.queryByTestId('Pedidos pendientes')).toBeNull();
});
it('does not expose export controls to unauthorized accounts',()=>{
 useAuthStore.setState({user:{...profile,role:'REPARTIDOR'}});render(<OperationalDashboard mode="manager"/>);expect(screen.queryByRole('button',{name:'Descargar resumen JSON'})).toBeNull();expect(get).not.toHaveBeenCalled();
});
