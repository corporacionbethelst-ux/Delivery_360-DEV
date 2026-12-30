"use client";
import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { FAILURE_CAUSES } from "@/lib/delivery-failure";
import type { FailureCause } from "@/services/delivery.service";

export function RiderFailureConfirmation({ open, busy, close, confirm }: {
  open: boolean;
  busy: boolean;
  close: () => void;
  confirm: (cause: FailureCause, notes: string) => void;
}) {
  const [cause, setCause] = useState<FailureCause | "">("");
  const [notes, setNotes] = useState("");
  useEffect(() => { if (!open) { setCause(""); setNotes(""); } }, [open]);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (busy || !FAILURE_CAUSES.some(item => item.value === cause)) return;
    const selected = cause as FailureCause, entered = notes;
    setCause(""); setNotes("");
    confirm(selected, entered);
  };
  return <Dialog open={open} onOpenChange={next => { if (!next && !busy) close(); }}>
    <DialogContent className="z-[1000000000] min-w-0 [&>button]:hidden w-[calc(100vw-2rem)] max-h-[90dvh] overflow-y-auto rounded-2xl border-red-100 p-5 sm:max-w-md sm:p-6"
      onEscapeKeyDown={event => { if (busy) event.preventDefault(); }}
      onInteractOutside={event => { if (busy) event.preventDefault(); }}>
      <form onSubmit={submit} className="grid min-w-0 gap-4">
        <DialogHeader>
          <AlertCircle aria-hidden="true" className="h-7 w-7 text-red-600"/>
          <DialogTitle>Reportar Entrega Fallida</DialogTitle>
          <DialogDescription>Selecciona el motivo exacto. El importe del bono se consulta desde el registro conservado después del cierre.</DialogDescription>
        </DialogHeader>
        <div className="rounded-xl border border-red-100 bg-gradient-to-br from-red-50 via-white to-orange-50 p-3 text-sm text-red-950">
          Confirma únicamente el motivo observado. Este reporte no confirma una devolución ni un cobro.
        </div>
        <div className="min-w-0 space-y-2">
          <label htmlFor="delivery-failure-cause" className="text-sm font-medium">Causa del fallo *</label>
          <select id="delivery-failure-cause" value={cause} disabled={busy} required
            onChange={event => setCause(event.target.value as FailureCause)}
            className="min-h-11 min-w-0 max-w-full w-full rounded-lg border border-red-200 bg-white p-3 text-sm">
            <option value="">-- Selecciona una opción --</option>
            {FAILURE_CAUSES.map(item => <option key={item.value} value={item.value}>{item.label} {item.bonificable ? "(✅ Aplica Bono)" : "(❌ Sin Bono)"}</option>)}
          </select>
        </div>
        <div className="min-w-0 space-y-2">
          <label htmlFor="delivery-failure-notes" className="text-sm font-medium">Notas adicionales (Opcional)</label>
          <textarea id="delivery-failure-notes" value={notes} disabled={busy}
            onChange={event => setNotes(event.target.value)}
            placeholder="Detalles extra que ayuden a la revisión..."
            className="min-h-24 w-full rounded-lg border border-red-200 p-3 text-sm"/>
        </div>
        <div className="grid gap-2">
          <Button type="submit" disabled={busy || !cause} className="h-auto min-h-11 whitespace-normal bg-red-700 hover:bg-red-800">
            {busy ? "Enviando reporte…" : "Confirmar Reporte"}
          </Button>
          <Button type="button" disabled={busy} variant="outline" className="h-auto min-h-11 whitespace-normal" onClick={close}>Cancelar</Button>
        </div>
      </form>
    </DialogContent>
  </Dialog>;
}
