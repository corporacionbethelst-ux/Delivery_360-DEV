"use client";
import { UserCheck, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { operationStyles, SectionHeading } from "@/components/operations/OperationsUI";
import type { useOrderDetail } from "@/hooks/useOrderDetail";
import type { useOperatorOrderAccess } from "@/hooks/useOperatorOrderAccess";

export function OperatorAssignmentAccess({ read, access }: {
  read: ReturnType<typeof useOrderDetail>;
  access: ReturnType<typeof useOperatorOrderAccess>;
}) {
  const row = read.data;
  if (!row) return null;
  const blocked = read.loading || !!read.error;
  const state = access.entry(row.priceOrder, blocked);
  const unknown = !access.assignment.ready || !access.cancellation.ready || !!access.assignment.error || !!access.cancellation.error;
  const cancel = access.cancellation.entries.some(item => item.orderId === row.id);
  return <section aria-label="Acceso a asignación de la orden" className={`${operationStyles.panel} min-w-0 space-y-4 border-violet-200 bg-gradient-to-br from-violet-50 via-white to-blue-50 p-5`}>
    <SectionHeading icon={UserCheck} title="Asignación de la orden" tone="violet"
      description="Abre la gestión verificada para confirmar o revisar un envío; este acceso no asigna por sí mismo."/>
    <p role="status" className="text-sm leading-relaxed text-slate-700">
      {blocked ? "Actualiza la consulta de la orden antes de gestionar su asignación."
        : unknown ? "No se pudieron verificar los recordatorios de esta pestaña. Los nuevos envíos permanecen bloqueados."
        : cancel ? "Hay una cancelación pendiente de revisión. Solicita su revisión a Gerencia antes de asignar."
        : state === "review" ? "Hay un envío de asignación pendiente. Consulta su resultado y revísalo antes de cerrarlo; no se reenviará automáticamente."
        : state === "start" ? "La lectura permite revisar una asignación. El servidor comprobará de nuevo el estado, la entrega y el repartidor al confirmar."
        : "La asignación no está habilitada para el estado y la entrega consultados. Se conserva la consulta de la orden."}
    </p>
    {state && <Button type="button" className="h-auto min-h-11 w-full whitespace-normal bg-violet-700 hover:bg-violet-800 sm:w-auto"
      onClick={() => access.openAssignment(row.id, state === "review")}>
      {state === "review" ? "Revisar asignación pendiente" : "Gestionar asignación"}
    </Button>}
    {unknown && <Button type="button" variant="outline" className="h-auto min-h-11 whitespace-normal" onClick={access.refresh}>
      <RefreshCw aria-hidden="true" className="mr-2 h-4 w-4"/>Verificar recordatorios
    </Button>}
  </section>;
}
