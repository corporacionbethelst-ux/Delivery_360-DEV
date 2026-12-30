"use client";
import { AlertCircle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { RiderTransitionDirectory } from "@/lib/rider-transition-reminder";

export function RiderTransitionDirectoryNotice({ snapshot, refresh, review }: {
  snapshot: RiderTransitionDirectory;
  refresh: () => unknown;
  review: (id: string) => unknown;
}) {
  if (snapshot.ready && !snapshot.error && !snapshot.entries.length) return null;
  return <section aria-label="Envíos de entrega pendientes" className="min-w-0 space-y-3 rounded-2xl border border-amber-200 bg-gradient-to-br from-amber-50 via-white to-orange-50 p-4 text-sm text-amber-950 sm:p-5">
    <h2 className="flex items-start gap-2 font-semibold"><AlertCircle aria-hidden="true" className="h-5 w-5 shrink-0"/>Envíos pendientes de revisión</h2>
    <p role="status">{!snapshot.ready ? snapshot.error ? "No se pudieron comprobar los avisos de esta pestaña." : "Comprobando los avisos de esta pestaña…"
      : snapshot.error ? "No se pudieron revisar todos los avisos. Se conservan sin borrarlos."
      : `${snapshot.entries.length} ${snapshot.entries.length === 1 ? "orden tiene" : "órdenes tienen"} un envío pendiente de revisión.`}</p>
    <p>Los avisos se conservan aunque la orden no esté en este filtro o página. Abrir su detalle permite consultar y revisar; no repite el envío ni confirma su resultado.</p>
    {snapshot.ready && <ul className="grid min-w-0 gap-2 md:grid-cols-2">{snapshot.entries.map(entry => <li key={entry.orderId} className="min-w-0 rounded-xl border border-amber-100 bg-white p-3">
      <p className="break-all font-mono text-xs">Orden: {entry.orderId}</p>
      <p className="mt-1 text-xs">{entry.valid ? "Aviso conservado en esta pestaña." : "Aviso no verificable; su contenido permanece oculto."}</p>
      <Button type="button" variant="outline" aria-label={`Revisar envío de ${entry.orderId}`}
        className="mt-2 h-auto min-h-11 max-w-full whitespace-normal" onClick={() => review(entry.orderId)}>Revisar en el detalle</Button>
    </li>)}</ul>}
    <Button type="button" variant="outline" className="h-auto min-h-11 max-w-full whitespace-normal" onClick={() => refresh()}>
      <RefreshCw aria-hidden="true" className="mr-2 h-4 w-4"/>Verificar avisos de entrega
    </Button>
    <p className="text-xs">Estos avisos pertenecen a esta cuenta y pestaña; no son comprobantes ni bloqueos entre dispositivos.</p>
  </section>;
}
