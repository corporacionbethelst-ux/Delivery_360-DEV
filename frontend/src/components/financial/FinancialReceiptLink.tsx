"use client";

import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { toast } from '@/lib/feedback';
import { copyFinancialReceipt, financialReceiptUrl, type FinancialReceiptKind } from '@/lib/financial-receipt-link';

type Props = { orderId: string; receiptId: string; kind: FinancialReceiptKind; current: () => boolean };

export function FinancialReceiptLink(props: Props) {
  return <ReceiptLink key={JSON.stringify([props.orderId, props.receiptId, props.kind])} {...props} />;
}
function ReceiptLink({ orderId, receiptId, kind, current }: Props) {
  const [busy, setBusy] = useState(false);
  const [manual, setManual] = useState<{ url: string | null } | null>(null);
  const controller = useRef<AbortController | null>(null), locked = useRef(false);
  const owner = useRef(current); owner.current = current;
  useEffect(() => {
    const abort = new AbortController(); controller.current = abort;
    return () => { abort.abort(); controller.current = null; };
  }, []);
  const live = () => {
    try { return !!controller.current && !controller.current.signal.aborted && owner.current(); } catch { return false; }
  };
  const copy = async () => {
    if (locked.current || !live()) return;
    locked.current = true; setBusy(true); setManual(null);
    try {
      const url = financialReceiptUrl(window.location.href, orderId, receiptId, kind);
      const result = await copyFinancialReceipt(url, controller.current!.signal, live);
      if (!live() || result === 'retired') return;
      if (result === 'copied') toast.info(kind === 'collection' ? 'Enlace del cobro copiado. Su consulta requiere una sesión autorizada.' : 'Enlace de devolución copiado. Su consulta requiere una sesión autorizada.');
      else setManual({ url });
    } catch {
      if (live()) setManual({ url: null });
    } finally {
      locked.current = false;
      if (live()) setBusy(false);
    }
  };
  return <>
    <Button type="button" variant="outline" size="sm" disabled={busy} aria-busy={busy} onClick={() => { void copy(); }}>
      {kind === 'collection' ? 'Copiar enlace del cobro' : 'Copiar enlace de devolución'}
    </Button>
    <Dialog open={manual !== null} onOpenChange={open => { if (!open) setManual(null); }}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] max-w-lg overflow-y-auto">
        <DialogHeader><DialogTitle>{kind === 'collection' ? 'Conservar enlace del cobro' : 'Conservar enlace de devolución'}</DialogTitle>
          <DialogDescription>{manual?.url ? 'No se pudo confirmar la copia automática. Selecciona el enlace y usa Copiar o Ctrl+C. En el móvil puedes mantener pulsado el campo.' : 'No se pudo preparar un enlace válido. Abre de nuevo el detalle de la orden y consulta el registro conservado.'}</DialogDescription></DialogHeader>
        {manual?.url && <div className="space-y-3 rounded-xl border border-cyan-200 bg-gradient-to-br from-cyan-50 to-blue-50 p-4 text-sm">
          <label className="block font-medium text-blue-950">Enlace del registro conservado
            <input aria-label="Enlace del registro conservado" className="mt-2 w-full min-w-0 rounded-lg border border-blue-200 bg-white p-3 font-mono text-xs" readOnly value={manual.url} onFocus={event => event.currentTarget.select()} />
          </label>
          <p className="text-slate-700">Conserva este enlace de forma privada. Requiere una sesión autorizada; no confirma un pago ni ejecuta cobros o devoluciones.</p>
        </div>}
        <DialogFooter><Button type="button" variant="outline" onClick={() => setManual(null)}>Cerrar enlace manual</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  </>;
}
