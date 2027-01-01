import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { FinancialReceiptLink } from '@/components/financial/FinancialReceiptLink';
import { RECEIPT_CLIPBOARD_WAIT_MS } from '@/lib/financial-receipt-link';
import { toast } from '@/lib/feedback';
jest.mock('@/lib/feedback', () => ({ toast: { info: jest.fn() } }));
const orderId = '11111111-1111-4111-8111-111111111111', receiptId = '22222222-2222-4222-8222-222222222222';
const otherId = '33333333-3333-4333-8333-333333333333';
const descriptor = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
const clipboard = (value: unknown) => Object.defineProperty(navigator, 'clipboard', { configurable: true, value });
beforeEach(() => {
  jest.clearAllMocks();
  window.history.replaceState(null, '', '/manager/operations/orders/' + orderId + '?token=PRIVATE#PRIVATE');
  clipboard(undefined);
});
afterEach(() => {
  jest.useRealTimers();
  if (descriptor) Object.defineProperty(navigator, 'clipboard', descriptor);
  else delete (navigator as { clipboard?: Clipboard }).clipboard;
});
it.each(['collection', 'refund'] as const)('provides a private manual %s link when Clipboard API is unavailable', async kind => {
  render(<FinancialReceiptLink orderId={orderId} receiptId={receiptId} kind={kind} current={() => true} />);
  fireEvent.click(screen.getByRole('button', { name: /Copiar enlace/ }));
  const dialog = await screen.findByRole('dialog');
  const input = within(dialog).getByRole('textbox', { name: 'Enlace del registro conservado' });
  expect(input).toHaveAttribute('readonly');
  expect(input).toHaveValue(window.location.origin + '/manager/operations/orders/' + orderId + '?' + (kind === 'collection' ? 'customer_collection' : 'refund') + '=' + receiptId);
  expect(dialog).not.toHaveTextContent('PRIVATE');
  fireEvent.focus(input);
  expect((input as HTMLInputElement).selectionEnd).toBe((input as HTMLInputElement).value.length);
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cerrar enlace manual' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(toast.info).not.toHaveBeenCalled();
});
it('reports only successful copy through a nonblocking informational notice', async () => {
  const writeText = jest.fn().mockResolvedValue(undefined); clipboard({ writeText });
  render(<FinancialReceiptLink orderId={orderId} receiptId={receiptId} kind="collection" current={() => true} />);
  await act(async () => { fireEvent.click(screen.getByRole('button')); });
  expect(toast.info).toHaveBeenCalledTimes(1);
  expect(jest.mocked(toast.info).mock.calls[0][0]).toContain('copiado');
  expect(jest.mocked(toast.info).mock.calls[0][0]).not.toContain(receiptId);
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  expect(writeText).toHaveBeenCalledTimes(1);
});
it('suppresses repeated clicks during an outstanding permission request and provides manual recovery on timeout', async () => {
  jest.useFakeTimers();
  let settle!: () => void; const writeText = jest.fn(() => new Promise<void>(resolve => { settle = resolve; })); clipboard({ writeText });
  render(<FinancialReceiptLink orderId={orderId} receiptId={receiptId} kind="refund" current={() => true} />);
  const button = screen.getByRole('button');
  fireEvent.click(button); fireEvent.click(button);
  expect(button).toBeDisabled(); expect(writeText).toHaveBeenCalledTimes(1);
  await act(async () => { jest.advanceTimersByTime(RECEIPT_CLIPBOARD_WAIT_MS); });
  expect(screen.getByRole('dialog')).toBeInTheDocument();
  await act(async () => { settle(); });
  expect(toast.info).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Cerrar enlace manual' }));
  expect(button).toBeEnabled(); expect(writeText).toHaveBeenCalledTimes(1);
});
it.each(['resolve', 'reject'])('retires a late %s after unmount', async outcome => {
  let resolve!: () => void, reject!: (error: Error) => void;
  clipboard({ writeText: () => new Promise<void>((yes, no) => { resolve = yes; reject = no; }) });
  const view = render(<FinancialReceiptLink orderId={orderId} receiptId={receiptId} kind="refund" current={() => true} />);
  fireEvent.click(screen.getByRole('button')); view.unmount();
  await act(async () => { if (outcome === 'resolve') resolve(); else reject(Error('PRIVATE')); });
  expect(toast.info).not.toHaveBeenCalled(); expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});
it('discards pending work and the manual URL when the selected receipt changes', async () => {
  let reject!: (error: Error) => void;
  clipboard({ writeText: () => new Promise<void>((_, no) => { reject = no; }) });
  const view = render(<FinancialReceiptLink orderId={orderId} receiptId={receiptId} kind="refund" current={() => true} />);
  fireEvent.click(screen.getByRole('button'));
  view.rerender(<FinancialReceiptLink orderId={orderId} receiptId={otherId} kind="refund" current={() => true} />);
  await act(async () => { reject(Error('PRIVATE')); });
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument(); expect(toast.info).not.toHaveBeenCalled();
  clipboard(undefined); fireEvent.click(screen.getByRole('button'));
  expect(await screen.findByRole('textbox')).toHaveValue(window.location.origin + '/manager/operations/orders/' + orderId + '?refund=' + otherId);
});
it.each(['before', 'during'])('does not copy or disclose feedback from an invalid scope: %s', async timing => {
  let live = timing !== 'before', resolve!: () => void;
  const writeText = jest.fn(() => new Promise<void>(yes => { resolve = yes; })); clipboard({ writeText });
  render(<FinancialReceiptLink orderId={orderId} receiptId={receiptId} kind="collection" current={() => live} />);
  fireEvent.click(screen.getByRole('button'));
  if (timing === 'during') { live = false; await act(async () => { resolve(); }); }
  else expect(writeText).not.toHaveBeenCalled();
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument(); expect(toast.info).not.toHaveBeenCalled();
});
it('shows a safe central error and never writes when the current route is not this order detail', async () => {
  const writeText = jest.fn(); clipboard({ writeText });
  window.history.replaceState(null, '', '/manager/operations/orders/' + otherId + '?token=PRIVATE');
  render(<FinancialReceiptLink orderId={orderId} receiptId={receiptId} kind="collection" current={() => true} />);
  fireEvent.click(screen.getByRole('button'));
  const dialog = await screen.findByRole('dialog');
  expect(dialog).toHaveTextContent('No se pudo preparar un enlace válido');
  expect(dialog).not.toHaveTextContent('PRIVATE'); expect(within(dialog).queryByRole('textbox')).not.toBeInTheDocument();
  expect(writeText).not.toHaveBeenCalled();
});
