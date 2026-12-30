"use client";
import { useEffect, useState } from "react";
import { AlertCircle, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import type { RiderTransitionSnapshot } from "@/lib/rider-transition-reminder";

export interface RiderTransitionReviewProof {
  raw: string | null;
  sequence: number;
  delivery: string | null;
  status: string;
}
export function RiderTransitionRecovery({ snapshot, proof, needsReview, busy, review, refresh, retire }: {
  snapshot: RiderTransitionSnapshot;
  proof: RiderTransitionReviewProof | null;
  needsReview: boolean;
  busy: boolean;
  review: () => void;
  refresh: () => void;
  retire: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  useEffect(() => { setConfirming(false); }, [proof, snapshot.raw, snapshot.ready]);
  if (snapshot.ready && snapshot.raw === null && !needsReview) return null;
  return <section aria-label="Revisión del envío de entrega"
    className="min-w-0 space-y-3 rounded-2xl border border-amber-200 bg-gradient-to-br from-amber-50 via-white to-orange-50 p-4 text-sm text-amber-950 sm:p-5">
    <h3 className="flex items-start gap-2 font-semibold"><AlertCircle aria-hidden="true" className="h-5 w-5 shrink-0"/>Revisa el envío de la entrega</h3>
    <p role="status">{!snapshot.ready
      ? "No se pudo verificar el almacenamiento de esta pestaña. Los nuevos envíos permanecen bloqueados."
      : snapshot.raw === null
        ? "El envío requiere revisión aunque el recordatorio ya no esté disponible. Consulta el estado antes de continuar."
      : snapshot.invalid
        ? "El recordatorio no es verificable. Se conserva sin mostrar su contenido; consulta la orden antes de revisar su retiro local."
        : "Hay un envío pendiente de revisión para esta orden. No se repetirá automáticamente, incluso después de recargar."}</p>
    {snapshot.intent && <p>Estado solicitado: <strong>{snapshot.intent.target}</strong>.</p>}
    <p>El recordatorio no confirma ni rechaza el cambio y no detiene una petición iniciada.</p>
    {proof && <div className="min-w-0 space-y-1 rounded-xl border border-blue-100 bg-blue-50 p-3 text-blue-950">
      <p className="font-semibold">Consulta explícita confirmada</p>
      <p className="break-all">Entrega consultada: {proof.delivery ?? "Sin entrega informada"}</p>
      <p>Estado consultado: {proof.status}.</p>
      <p>Esta lectura no atribuye el resultado al envío anterior.</p>
    </div>}
    <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
      <Button type="button" variant="outline" className="h-auto min-h-11 whitespace-normal" disabled={busy} onClick={snapshot.ready ? review : refresh}>
        {snapshot.ready ? "Consultar estado actual" : "Verificar recordatorio"}
      </Button>
      {snapshot.ready && proof && <Button type="button"
        className="h-auto min-h-11 whitespace-normal bg-amber-800 hover:bg-amber-900" disabled={busy} onClick={() => setConfirming(true)}>
        Revisar retiro del recordatorio
      </Button>}
    </div>
    <Dialog open={confirming && !!proof && snapshot.ready} onOpenChange={setConfirming}>
      <DialogContent className="z-[1000000000] w-[calc(100vw-2rem)] max-h-[90dvh] overflow-y-auto rounded-2xl p-5 sm:max-w-md">
        <DialogHeader>
          <ShieldCheck aria-hidden="true" className="h-7 w-7 text-amber-700"/>
          <DialogTitle>Retirar recordatorio local</DialogTitle>
          <DialogDescription>Revisa la consulta antes de cerrar este aviso de la pestaña.</DialogDescription>
        </DialogHeader>
        <p className="text-sm leading-relaxed">Retirar el aviso permite preparar otro envío explícito. No confirma que el anterior haya fallado, no modifica la entrega y no cancela una solicitud que siga en curso. Si aún tienes dudas, conserva el recordatorio.</p>
        <div className="grid gap-2">
          <Button type="button" disabled={busy} className="h-auto min-h-11 whitespace-normal bg-amber-800 hover:bg-amber-900"
            onClick={() => { setConfirming(false); retire(); }}>Retirar solo este recordatorio</Button>
          <Button type="button" variant="outline" disabled={busy} className="h-auto min-h-11 whitespace-normal"
            onClick={() => setConfirming(false)}>Conservar recordatorio</Button>
        </div>
      </DialogContent>
    </Dialog>
  </section>;
}
