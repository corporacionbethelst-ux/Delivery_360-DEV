import { TextEncoder } from 'util';
Object.assign(global, { TextEncoder });
import React from 'react';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import fixture from '../../e2e/capacity-summary.fixture.json';
import { CapacityEvidenceReview } from '@/components/acceptance/CapacityEvidenceReview';
import { ManagerPageBoundary } from '@/components/layout/ManagerPageBoundary';
import { readCapacityFile, readCapacitySummary } from '@/lib/capacity-summary';
import { downloadLocalEvidence } from '@/lib/local-evidence-export';
import { useAuthStore } from '@/stores/authStore';
import { clearStoredTokens, storeTokens } from '@/lib/auth-session';
import { credentials, deferred, profile } from '../../test-utils/realtime';
jest.mock('@/lib/capacity-summary', () => ({ ...jest.requireActual('@/lib/capacity-summary'), readCapacityFile: jest.fn() }));
jest.mock('@/lib/local-evidence-export', () => ({ downloadLocalEvidence: jest.fn() }));
jest.mock('@/lib/feedback', () => ({ toast: { info: jest.fn() } }));
jest.mock('next/navigation', () => ({ useRouter: () => ({ replace: jest.fn() }) }));
const sha = 'a'.repeat(40), read = jest.mocked(readCapacityFile), download = jest.mocked(downloadLocalEvidence);
const value = () => readCapacitySummary(JSON.stringify(fixture), sha);
function select() {
  fireEvent.change(screen.getByLabelText('Revisión Git del ensayo'), { target: { value: sha } });
  fireEvent.change(screen.getByLabelText('Seleccionar resumen de capacidad'), { target: { files: [new File(['{}'], 'PRIVATE_FILE.json')] } });
}
beforeEach(() => { localStorage.clear(); storeTokens(credentials); useAuthStore.setState({ user: profile, isAuthenticated: true, sessionRevision: 1 }); read.mockReset(); download.mockReset(); });
afterEach(() => { cleanup(); clearStoredTokens(); });
test('whole-run p95 and slower burst are distinct and export cannot grant approval', async () => {
  read.mockResolvedValue(value()); render(<CapacityEvidenceReview />); select();
  const result = await screen.findByTestId('capacity-evidence'); expect(result).toHaveTextContent('750 ms'); expect(result).toHaveTextContent('1.500 ms'); expect(result).toHaveTextContent('capacidad productiva sigue pendiente');
  fireEvent.click(screen.getByRole('button', { name: 'Descargar resumen de capacidad' }));
  const [raw, , filename, guard] = download.mock.calls[0]; expect(JSON.parse(raw)).toEqual(fixture); expect(raw).not.toContain('PRIVATE'); expect(filename).toBe('delivery360-resumen-capacidad.json'); expect(() => guard()).not.toThrow();
});
test('a rejected replacement removes the old summary and reports no file name or payload', async () => {
  read.mockResolvedValueOnce(value()).mockRejectedValueOnce(Error('PRIVATE_FILE PRIVATE_PAYLOAD')); render(<CapacityEvidenceReview />); select(); await screen.findByTestId('capacity-evidence'); select();
  const modal = await screen.findByRole('dialog', { name: 'No se pudo revisar la capacidad' }); expect(modal).not.toHaveTextContent('PRIVATE'); expect(screen.queryByTestId('capacity-evidence')).toBeNull();
});
test('a late earlier selection cannot overwrite the latest report', async () => {
  const old = deferred<ReturnType<typeof value>>(); read.mockReturnValueOnce(old.promise).mockResolvedValueOnce(value()); render(<CapacityEvidenceReview />); select(); select(); await screen.findByTestId('capacity-evidence');
  const prior = value(); prior.latency.endpoint_p95_ms.heartbeat = 900; await act(async () => old.resolve(prior)); expect(screen.getByTestId('capacity-evidence')).toHaveTextContent('750 ms'); expect(screen.queryByText('900 ms')).toBeNull();
});
test('confirmed clear invalidates a pending read and clears its revision', async () => {
  const pending = deferred<ReturnType<typeof value>>(); read.mockReturnValue(pending.promise); render(<CapacityEvidenceReview />); select(); fireEvent.click(screen.getByRole('button', { name: 'Retirar resumen de capacidad' })); fireEvent.click(screen.getByRole('button', { name: 'Retirar datos de capacidad' }));
  await act(async () => pending.resolve(value())); expect(screen.queryByTestId('capacity-evidence')).toBeNull(); expect(screen.queryByRole('dialog')).toBeNull(); expect(screen.getByLabelText('Revisión Git del ensayo')).toHaveValue('');
});
test('changing revision invalidates a pending read without publishing an error', async () => {
  const pending = deferred<ReturnType<typeof value>>(); read.mockReturnValue(pending.promise); render(<CapacityEvidenceReview />); select(); fireEvent.change(screen.getByLabelText('Revisión Git del ensayo'), { target: { value: 'b'.repeat(40) } });
  await act(async () => pending.resolve(value())); expect(screen.queryByTestId('capacity-evidence')).toBeNull(); expect(screen.queryByRole('dialog')).toBeNull();
});
test('credential withdrawal removes the visible report and any retained export guard', async () => {
  read.mockResolvedValue(value()); render(<ManagerPageBoundary scope="local-evidence-review"><CapacityEvidenceReview /></ManagerPageBoundary>); select(); await screen.findByTestId('capacity-evidence'); fireEvent.click(screen.getByRole('button', { name: 'Descargar resumen de capacidad' })); const guard = download.mock.calls[0][3];
  act(() => { clearStoredTokens(); }); expect(screen.queryByTestId('capacity-evidence')).toBeNull(); expect(() => guard()).toThrow();
});
test('download failures use a private central modal while retaining the reviewed data', async () => {
  read.mockResolvedValue(value()); download.mockImplementation(() => { throw Error('PRIVATE_DOWNLOAD'); }); render(<CapacityEvidenceReview />); select(); await screen.findByTestId('capacity-evidence'); fireEvent.click(screen.getByRole('button', { name: 'Descargar resumen de capacidad' }));
  const modal = await screen.findByRole('dialog', { name: 'No se pudo revisar la capacidad' }); expect(modal).not.toHaveTextContent('PRIVATE_DOWNLOAD'); expect(screen.getByTestId('capacity-evidence')).toBeInTheDocument();
});

test('closing either controlled modal restores focus to its initiating control', async () => {
  read.mockRejectedValue(Error('private')); render(<CapacityEvidenceReview />); select();
  await screen.findByRole('dialog', { name: 'No se pudo revisar la capacidad' }); fireEvent.click(screen.getByRole('button', { name: 'Entendido' }));
  await waitFor(() => expect(screen.getByLabelText('Seleccionar resumen de capacidad')).toHaveFocus());
  const trigger = screen.getByRole('button', { name: 'Retirar resumen de capacidad' }); fireEvent.click(trigger); fireEvent.click(screen.getByRole('button', { name: 'Conservar resumen' }));
  await waitFor(() => expect(trigger).toHaveFocus());
});
