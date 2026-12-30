"use client";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { useOrderAssignmentGuard } from "@/hooks/useOrderAssignmentGuard";

export function AssignmentReminderNotice({ guard, onReview }: {
  guard: ReturnType<typeof useOrderAssignmentGuard>;
  onReview: (orderId: string) => void;
}) {
  if (guard.ready && !guard.error && guard.entries.length === 0) return null;
  return <section aria-label="Asignaciones por revisar" className="mb-5 min-w-0 rounded-2xl border border-violet-200 bg-gradient-to-br from-violet-50 via-white to-amber-50 p-4 shadow-sm">
    <h2 className="flex items-center gap-2 font-semibold text-violet-950">
      <AlertTriangle aria-hidden="true" className="h-5 w-5 shrink-0"/>Asignaciones por revisar
    </h2>
    <p role="status" className="mt-2 text-sm text-slate-700">{guard.error ?? (!guard.ready ? "Comprobando recordatorios de esta cuenta…" : "Consulta y revisa cada envío pendiente antes de enviar nuevos comandos sobre esa orden.")}</p>
    <p className="mt-2 text-xs text-slate-600">Estos avisos pertenecen a esta cuenta y pestaña. No acreditan el resultado del servidor ni cancelan una petición ya enviada.</p>
    <Button type="button" variant="outline" className="mt-3 h-auto min-h-10 whitespace-normal" onClick={() => guard.refresh()}>
      <RefreshCw aria-hidden="true" className="mr-2 h-4 w-4"/>Verificar recordatorios
    </Button>
    {guard.entries.length > 0 && <ul className="mt-3 space-y-2">
      {guard.entries.map(entry => <li key={entry.orderId} className="flex min-w-0 flex-col gap-2 rounded-xl border border-violet-100 bg-white/80 p-3 sm:flex-row sm:items-center sm:justify-between">
        <span className="min-w-0 break-all text-sm text-slate-700">Orden {entry.orderId}
          {!entry.valid && <span className="block text-xs text-amber-800">Recordatorio no verificable; se conserva para revisión.</span>}
        </span>
        <Button type="button" variant="outline" className="h-auto min-h-10 shrink-0 whitespace-normal" onClick={() => onReview(entry.orderId)}>Revisar asignación</Button>
      </li>)}
    </ul>}
  </section>;
}
