import { act, fireEvent, render, screen, within } from '@testing-library/react';
import Page from '@/app/(dashboard)/rider/notifications/page';
import { api } from '@/lib/api';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
let mockUser: any = { id: '00000000-0000-4000-a000-000000000311', role: 'REPARTIDOR' };
let mockAuthenticated = true;
const mockReplace = jest.fn();
jest.mock('next/navigation', () => ({ useRouter: () => ({ replace: mockReplace }) }));
jest.mock('@/stores/authStore', () => ({ useAuthStore: () => ({ user: mockUser, isAuthenticated: mockAuthenticated, sessionRevision: 1 }) }));
jest.mock('@/lib/api', () => ({ api: { get: jest.fn(), patch: jest.fn(), delete: jest.fn() } }));
jest.mock('@/lib/feedback', () => ({ toast: { success: jest.fn() } }));
jest.mock('@/components/notifications/NotificationProviderDiagnosticsPanel', () => ({ NotificationProviderDiagnosticsPanel: () => null }));
jest.mock('@/components/notifications/TerminalDispatchReviewPanel', () => ({ TerminalDispatchReviewPanel: () => null }));
const notice = { id: '00000000-0000-4000-a000-000000000801', title: 'Aviso privado', body: 'Mi entrega', channel: 'IN_APP', status: 'ENVIADO', template_code: null, created_at: '2026-10-30T03:30:00', read_at: null };
const data = (items: any[] = [notice]) => ({ items, page: 1, size: 10, total: items.length, pages: items.length ? 1 : 0, unread_count: items.length });
beforeEach(() => { jest.resetAllMocks(); mockUser = { id: '00000000-0000-4000-a000-000000000311', role: 'REPARTIDOR' }; mockAuthenticated = true; storeTokens({ access_token: 'rider-inbox-a', refresh_token: 'refresh-a' }); jest.mocked(api.get).mockResolvedValue(data()); });
afterEach(() => { clearStoredTokens(); delete process.env.NEXT_PUBLIC_FEATURE_NOTIFICATIONS; });
test('uses the canonical owner inbox and avoids operational alert mutations', async () => {
    render(<Page />);
    expect(await screen.findByRole('article', { name: 'Aviso privado' })).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith('/notifications/inbox?page=1&size=10&include_all_channels=true');
    expect(screen.queryByRole('button', { name: /Marcar todas/ })).not.toBeInTheDocument();
    expect(api.patch).not.toHaveBeenCalled();
    expect(api.delete).not.toHaveBeenCalled();
});
test.each(['GERENTE', 'SUPERADMIN', 'OPERADOR', 'CLIENTE', 'anonymous'])('does not mount private rider loads for %s', role => {
    if (role === 'anonymous') {
        mockAuthenticated = false;
        mockUser = null;
    }
    else
        mockUser.role = role;
    render(<Page />);
    expect(api.get).not.toHaveBeenCalled();
    expect(screen.queryByRole('article')).not.toBeInTheDocument();
    expect(mockReplace).toHaveBeenCalledWith('/login');
});
test('honors the feature flag without a private load', () => { process.env.NEXT_PUBLIC_FEATURE_NOTIFICATIONS = 'false'; render(<Page />); expect(api.get).not.toHaveBeenCalled(); expect(screen.getByText(/deshabilitadas/)).toBeInTheDocument(); });
test('distinguishes an outage from a confirmed empty inbox and retries explicitly', async () => {
    jest.mocked(api.get).mockRejectedValueOnce(new Error('PRIVATE_TOKEN')).mockResolvedValue(data([]));
    render(<Page />);
    const modal = await screen.findByRole('dialog', { name: 'No se pudo cargar la bandeja' });
    expect(screen.queryByText('Tu bandeja está vacía.')).not.toBeInTheDocument();
    expect(screen.queryByText(/PRIVATE_TOKEN/)).not.toBeInTheDocument();
    fireEvent.click(within(modal).getByRole('button', { name: 'Consultar de nuevo' }));
    expect(await screen.findByText('Tu bandeja está vacía.')).toBeInTheDocument();
});
test('profile-only updates do not restart the private request', async () => {
    const view = render(<Page />);
    await screen.findByRole('article', { name: 'Aviso privado' });
    mockUser = { ...mockUser, is_online: true };
    view.rerender(<Page />);
    expect(api.get).toHaveBeenCalledTimes(1);
});
test('retires an old private result when the credentials change', async () => {
    let finish!: (v: any) => void;
    jest.mocked(api.get).mockReturnValueOnce(new Promise(r => { finish = r; }));
    render(<Page />);
    jest.mocked(api.get).mockResolvedValue(data([]));
    await act(async () => storeTokens({ access_token: 'rider-inbox-b', refresh_token: 'refresh-b' }));
    expect(await screen.findByText('Tu bandeja está vacía.')).toBeInTheDocument();
    await act(async () => finish(data()));
    expect(screen.queryByText('Aviso privado')).not.toBeInTheDocument();
});
test('missing creation and read clocks remain explicit', async () => {
    jest.mocked(api.get).mockResolvedValue(data([{ ...notice, status: 'LEIDO', created_at: null, read_at: null }]));
    render(<Page />);
    expect(await screen.findByText('Fecha de creación sin confirmar.')).toBeInTheDocument();
    expect(screen.getByText('Lectura marcada; fecha sin confirmar.')).toBeInTheDocument();
    expect(screen.queryByText(/Invalid Date/)).not.toBeInTheDocument();
});
