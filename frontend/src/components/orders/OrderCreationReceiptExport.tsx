"use client";
import { useMemo, useState, useSyncExternalStore } from "react";
import { Download } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { getCredentialGeneration, onCredentialsChanged } from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { downloadOrderCreationExport, type CreationExportIdentity } from "@/lib/order-creation-export";
import { toast } from "@/lib/feedback";
import type { OrderCreationReceipt } from "@/services/order-creation.service";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog";

/** The same account/session boundary protects both original-receipt views. */
export function OrderCreationReceiptExport({ receipt, expected, compact = false }: {
  receipt: OrderCreationReceipt; expected: CreationExportIdentity; compact?: boolean;
}) {
  const { user, isAuthenticated } = useAuthStore();
  const generation = useSyncExternalStore(onCredentialsChanged, getCredentialGeneration, () => 0);
  const [failed, setFailed] = useState(false);
  const boundary = useMemo(() => {
    try { return { task: capturePrivateTask(), role: user?.role }; }
    catch { return null; }
    // A credential change must retire this receipt, not rebind it to a new session.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [receipt, expected.actorId, expected.requestKey, expected.orderId]);
  const permitted = isAuthenticated && !!user && user.id === expected.actorId &&
    receipt.actor_id === expected.actorId && receipt.request_key === expected.requestKey &&
    receipt.order_id === expected.orderId && ["GERENTE", "SUPERADMIN", "OPERADOR"].includes(user.role) &&
    boundary?.role === user.role && boundary.task.generation === generation;
  const save = () => {
    setFailed(false);
    try {
      const current = useAuthStore.getState();
      if (!permitted || !current.isAuthenticated || current.user?.id !== expected.actorId ||
        current.user.role !== boundary?.role || !boundary) throw Error();
      boundary.task.assertCurrent();
      downloadOrderCreationExport(receipt, expected);
      toast.success("Copia del comprobante original preparada.");
    } catch { setFailed(true); }
  };
  if (!permitted) return null;
  return <div className={compact ? "w-full" : "space-y-3 rounded-xl border border-blue-200 bg-blue-50/60 p-3"}>
    <p className={compact ? "sr-only" : "text-xs leading-relaxed text-slate-700"}>
      {compact ? "Copia operativa sin firma digital; no acredita un pago. Verifica su clave en línea con tu cuenta."
        : "Copia operativa sin firma digital. No acredita un pago ni el estado o precio actual. Conserva el archivo de forma privada y verifica su clave en línea con la cuenta original."}
    </p>
    <Button type="button" variant="outline" onClick={save}
      className="h-auto min-h-11 w-full whitespace-normal border-blue-200 bg-white text-blue-900 hover:bg-blue-100">
      <Download aria-hidden="true" className="mr-2 h-4 w-4 shrink-0" />Descargar comprobante de creación
    </Button>
    <Dialog open={failed} onOpenChange={setFailed}>
      <DialogContent className="w-[calc(100vw-2rem)] rounded-2xl border-amber-200 sm:max-w-md">
        <DialogHeader>
          <DialogTitle>No se pudo preparar la copia</DialogTitle>
          <DialogDescription>Conserva la clave y revisa tu sesión o las descargas del navegador. El comprobante y el recordatorio no se modificaron; no se envió otra orden.</DialogDescription>
        </DialogHeader>
        <DialogFooter><Button type="button" onClick={() => setFailed(false)} className="w-full">Entendido</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  </div>;
}
