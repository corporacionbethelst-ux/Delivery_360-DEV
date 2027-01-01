import { copyFinancialReceipt, financialReceiptUrl, RECEIPT_CLIPBOARD_WAIT_MS, type FinancialReceiptKind } from '@/lib/financial-receipt-link';
const order = '11111111-1111-4111-8111-111111111111';
const receipt = '22222222-2222-4222-8222-222222222222';
const descriptor = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
const clipboard = (value: unknown) => Object.defineProperty(navigator, 'clipboard', { configurable: true, value });
beforeEach(() => { jest.useFakeTimers(); });
afterEach(() => {
  jest.useRealTimers();
  if (descriptor) Object.defineProperty(navigator, 'clipboard', descriptor);
  else delete (navigator as { clipboard?: Clipboard }).clipboard;
});
it.each(['collection', 'refund'] as const)('exports only the canonical %s link, omitting all unrelated query and fragment data', kind => {
  const url = financialReceiptUrl('https://app.example.test/manager/operations/orders/' + order + '?token=PRIVATE&refund=OLD&customer_collection=OLD#PRIVATE', order, receipt, kind);
  expect(url).toBe('https://app.example.test/manager/operations/orders/' + order + '?' + (kind === 'collection' ? 'customer_collection' : 'refund') + '=' + receipt);
  expect(url).not.toContain('PRIVATE');
});
it('preserves an authorized operator detail route and its actual origin/port', () => {
  expect(financialReceiptUrl('http://192.0.2.1:3000/operator/orders/' + order, order, receipt, 'collection')).toBe('http://192.0.2.1:3000/operator/orders/' + order + '?customer_collection=' + receipt);
});
it.each([
  '/manager/operations/orders', '/manager/operations/orders/' + receipt,
  '/manager/operations/orders/' + order + '/edit', '/rider/my-orders/' + order,
])('rejects a mismatched route: %s', route => {
  expect(() => financialReceiptUrl('https://app.example.test' + route, order, receipt, 'refund')).toThrow();
});
it.each(['javascript:alert(1)', 'file:///manager/operations/orders/' + order, 'https://user:secret@app.example.test/manager/operations/orders/' + order])('rejects a non-web or credential-bearing URL', href => {
  expect(() => financialReceiptUrl(href, order, receipt, 'refund')).toThrow();
});
it.each([
  ['invalid', receipt, 'refund'], [order, 'invalid', 'refund'], [order, receipt, 'other'],
])('rejects invalid identifiers or receipt kind', (o, r, k) => {
  expect(() => financialReceiptUrl('https://app.example.test/manager/operations/orders/' + order, o, r, k as FinancialReceiptKind)).toThrow();
});
it.each([undefined, {}])('offers manual copy when Clipboard API is missing: %j', value => {
  clipboard(value);
  return expect(copyFinancialReceipt('private-url', new AbortController().signal, () => true)).resolves.toBe('manual');
});
it('starts exactly one clipboard write and reports confirmed resolution', async () => {
  const writeText = jest.fn().mockResolvedValue(undefined); clipboard({ writeText });
  const result = copyFinancialReceipt('private-url', new AbortController().signal, () => true);
  expect(writeText).toHaveBeenCalledTimes(1); expect(writeText).toHaveBeenCalledWith('private-url');
  await expect(result).resolves.toBe('copied'); expect(jest.getTimerCount()).toBe(0);
});
it.each(['throw', 'reject'])('does not expose private browser failures: %s', mode => {
  clipboard({ writeText: () => { if (mode === 'throw') throw Error('PRIVATE'); return Promise.reject(Error('PRIVATE')); } });
  return expect(copyFinancialReceipt('private-url', new AbortController().signal, () => true)).resolves.toBe('manual');
});
it('bounds a pending permission prompt, never retries, and ignores its late resolution', async () => {
  let settle!: () => void;
  const writeText = jest.fn(() => new Promise<void>(resolve => { settle = resolve; })); clipboard({ writeText });
  const result = copyFinancialReceipt('private-url', new AbortController().signal, () => true);
  jest.advanceTimersByTime(RECEIPT_CLIPBOARD_WAIT_MS);
  await expect(result).resolves.toBe('manual');
  settle(); await Promise.resolve();
  expect(writeText).toHaveBeenCalledTimes(1); expect(jest.getTimerCount()).toBe(0);
});
it('retires a pending copy on unmount without leaving a timer or waiting for the browser', async () => {
  clipboard({ writeText: () => new Promise<void>(() => {}) });
  const controller = new AbortController();
  const result = copyFinancialReceipt('private-url', controller.signal, () => true);
  controller.abort(); await expect(result).resolves.toBe('retired'); expect(jest.getTimerCount()).toBe(0);
});
it.each(['abort', 'denied', 'throw'])('never dispatches from a retired scope: %s', mode => {
  const writeText = jest.fn(); clipboard({ writeText }); const controller = new AbortController();
  if (mode === 'abort') controller.abort();
  const result = copyFinancialReceipt('private-url', controller.signal, () => { if (mode === 'throw') throw Error('private'); return mode !== 'denied'; });
  expect(writeText).not.toHaveBeenCalled();
  return expect(result).resolves.toBe('retired');
});
it('discards success after the account or access changes while the browser is pending', async () => {
  let current = true, settle!: () => void;
  clipboard({ writeText: () => new Promise<void>(resolve => { settle = resolve; }) });
  const result = copyFinancialReceipt('private-url', new AbortController().signal, () => current);
  current = false; settle(); await expect(result).resolves.toBe('retired');
});
