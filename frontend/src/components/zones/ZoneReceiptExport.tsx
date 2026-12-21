"use client";
import { useMemo, useState } from "react";
import { Download } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { capturePrivateTask } from "@/lib/private-task";
import { downloadZoneReceiptExport, type ReceiptExportIdentity } from "@/lib/zone-receipt-export";
import { toast } from "@/lib/feedback";
import { Button } from "@/components/ui/button";
import type { ZoneDeletionReceipt } from "@/types/zone";

/** Both receipt views share the same current-account download boundary. */
export function ZoneReceiptExport({ receipt, expected }: {
  receipt: ZoneDeletionReceipt; expected: ReceiptExportIdentity;
}) {
  const { user, isAuthenticated } = useAuthStore();
  const [failed, setFailed] = useState(false);
  const task = useMemo(() => {
    try {
      if (receipt.actor_id.toLowerCase() !== expected.actorId.toLowerCase()) return null;
      return capturePrivateTask();
    } catch { return null; }
  }, [receipt, expected.actorId]);
  if (!isAuthenticated || !user || user.id !== expected.actorId ||
    typeof receipt.actor_id !== "string" ||
    user.id.toLowerCase() !== receipt.actor_id.toLowerCase() ||
    !["GERENTE", "SUPERADMIN"].includes(user.role)) return null;
  const save = () => {
    setFailed(false);
    try {
      const current = useAuthStore.getState();
      if (!current.isAuthenticated || current.user?.id !== expected.actorId ||
        !["GERENTE", "SUPERADMIN"].includes(current.user.role)) throw new Error();
      if (!task) throw new Error();
      task.assertCurrent();
      downloadZoneReceiptExport(receipt, expected);
      toast.success("Copia del comprobante preparada.");
    } catch { setFailed(true); }
  };
  return <div className="space-y-2">
    <p className="text-xs leading-relaxed text-slate-600">
      Copia operativa sin firma digital. No es una copia de seguridad ni autoriza reenvíos.
      Verifica su clave en línea con la cuenta original.
    </p>
    {failed && <p role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
      No se pudo preparar la copia. Conserva la clave y revisa tu sesión o las descargas del navegador.
    </p>}
    <Button variant="outline" onClick={save}
      className="h-auto min-h-10 w-full whitespace-normal border-violet-200 text-violet-900 hover:bg-violet-50">
      <Download aria-hidden="true" className="mr-2 h-4 w-4 shrink-0" />
      Descargar comprobante operativo
    </Button>
  </div>;
}
