"use client";

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { operationStyles as styles } from '@/components/operations/OperationsUI';

/** Memory-only guard. Browser history and forced mobile shutdown cannot be intercepted reliably. */
export function AcceptanceDraftProtection({ dirty, assertOwner, onError }: {
  dirty: boolean; assertOwner: () => unknown; onError: () => void;
}) {
  const router = useRouter();
  const [destination, setDestination] = useState<string | null>(null);
  const current = useRef({ dirty, assertOwner });
  current.current = { dirty, assertOwner };
  useEffect(() => {
    const canGuard = () => {
      if (!current.current.dirty) return false;
      try { current.current.assertOwner(); return true; } catch { return false; }
    };
    const unload = (event: BeforeUnloadEvent) => {
      if (!canGuard()) return;
      event.preventDefault();
      event.returnValue = '';
    };
    const link = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const target = event.target instanceof Element ? event.target.closest('a[href]') : null;
      if (!(target instanceof HTMLAnchorElement) || target.hasAttribute('download') || (target.target && target.target !== '_self')) return;
      const next = new URL(target.href, window.location.href), here = new URL(window.location.href);
      if (!['http:', 'https:'].includes(next.protocol) || next.origin !== here.origin || (next.pathname === here.pathname && next.search === here.search)) return;
      if (!canGuard()) return;
      event.preventDefault();
      event.stopPropagation();
      setDestination(next.pathname + next.search + next.hash);
    };
    window.addEventListener('beforeunload', unload);
    document.addEventListener('click', link, true);
    return () => {
      window.removeEventListener('beforeunload', unload);
      document.removeEventListener('click', link, true);
    };
  }, []);
  useEffect(() => { if (!dirty) setDestination(null); }, [dirty]);
  return <Dialog open={destination !== null} onOpenChange={open => { if (!open) setDestination(null); }}>
    <DialogContent className="max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] max-w-lg overflow-y-auto">
      <DialogHeader><DialogTitle>¿Salir de la ronda sin guardar?</DialogTitle>
        <DialogDescription>Hay cambios que aún no has confirmado como guardados en el informe JSON. Salir retira el borrador de esta pestaña. Puedes continuar revisando y descargarlo primero.</DialogDescription></DialogHeader>
      <DialogFooter>
        <button type="button" className={styles.button} onClick={() => setDestination(null)}>Continuar con la ronda</button>
        <button type="button" className={styles.primaryButton} onClick={() => {
          try {
            current.current.assertOwner();
            const next = destination;
            setDestination(null);
            if (next) router.push(next);
          } catch { setDestination(null); onError(); }
        }}>Salir y retirar borrador</button>
      </DialogFooter>
    </DialogContent>
  </Dialog>;
}
