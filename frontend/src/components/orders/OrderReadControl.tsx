"use client";
import { RefreshCw, X } from "lucide-react";
import { Button } from "@/components/ui/button";

/** Cancellation retires only a GET; it cannot cancel a submitted business change. */
export function OrderReadControl({ busy, exporting = false, cancel }: {
  busy: boolean; exporting?: boolean; cancel: () => void;
}) {
  if (!busy) return null;
  return <section aria-label="Control de consulta de órdenes" role="region"
    className="my-4 flex min-w-0 flex-col gap-3 rounded-2xl border border-cyan-200 bg-gradient-to-r from-cyan-50 via-white to-blue-50 p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between">
    <div className="flex min-w-0 items-start gap-3">
      <RefreshCw aria-hidden="true" className="mt-1 h-5 w-5 shrink-0 animate-spin text-blue-600" />
      <div className="min-w-0 text-sm text-blue-950">
        <p role="status" className="font-semibold">{exporting ? "Preparando exportación de órdenes…" : "Consultando órdenes…"}</p>
        <p className="mt-1 break-words text-slate-600">Puedes retirar esta lectura. Los cambios enviados en una orden se revisan por separado.</p>
      </div>
    </div>
    <Button variant="outline" type="button" onClick={cancel}
      className="min-h-11 h-auto w-full shrink-0 gap-2 whitespace-normal border-blue-200 bg-white text-blue-800 sm:w-auto">
      <X aria-hidden="true" className="h-4 w-4 shrink-0" />Cancelar consulta
    </Button>
  </section>;
}
