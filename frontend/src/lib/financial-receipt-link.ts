export type FinancialReceiptKind = 'collection' | 'refund';
export type ClipboardResult = 'copied' | 'manual' | 'retired';
export const RECEIPT_CLIPBOARD_WAIT_MS = 3000;
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;

/** Retain the authorized detail route; export only this receipt, never unrelated URL data. */
export function financialReceiptUrl(href: string, order: string, receipt: string, kind: FinancialReceiptKind): string {
  if (!uuid.test(order) || !uuid.test(receipt) || !['collection', 'refund'].includes(kind)) throw new Error('Invalid receipt link');
  const current = new URL(href);
  if (!['http:', 'https:'].includes(current.protocol) || current.username || current.password
      || ![`/manager/operations/orders/${order}`, `/operator/orders/${order}`].includes(current.pathname)) throw new Error('Invalid receipt route');
  const link = new URL(current.pathname, current.origin);
  link.searchParams.set(kind === 'collection' ? 'customer_collection' : 'refund', receipt);
  return link.toString();
}

/** Bounds UI waiting only. A clipboard request already given to the browser cannot be revoked. */
export function copyFinancialReceipt(text: string, signal: AbortSignal, current: () => boolean): Promise<ClipboardResult> {
  const live = () => { try { return !signal.aborted && current(); } catch { return false; } };
  if (!live()) return Promise.resolve('retired');
  return new Promise(resolve => {
    let settled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const aborted = () => finish('retired');
    const finish = (result: ClipboardResult) => {
      if (settled) return;
      settled = true;
      if (timer !== undefined) clearTimeout(timer);
      signal.removeEventListener('abort', aborted);
      resolve(live() ? result : 'retired');
    };
    signal.addEventListener('abort', aborted, { once: true });
    timer = setTimeout(() => finish('manual'), RECEIPT_CLIPBOARD_WAIT_MS);
    try {
      if (typeof navigator.clipboard?.writeText !== 'function') { finish('manual'); return; }
      Promise.resolve(navigator.clipboard.writeText(text)).then(() => finish('copied'), () => finish('manual'));
    } catch { finish('manual'); }
  });
}
