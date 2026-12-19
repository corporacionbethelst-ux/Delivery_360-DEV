"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, RefreshCw, ShieldCheck, Truck } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import {
  vehicleService,
  type Vehicle,
  type VehicleStatus,
} from "@/services/vehicle.service";
import { capturePrivateTask } from "@/lib/private-task";
import { requireVehicleEditRevision } from "@/lib/vehicle-revision";
import { isAssignmentConflict } from "@/lib/assignment-revision";
import { readVehicleOutcome } from "@/lib/vehicle-outcome";
import { toast } from "@/lib/feedback";

type Props = {
  vehicle: Vehicle;
  initiallyUncertain: boolean;
  onUncertain: (id: string) => void;
  onConfirmed: (id: string) => void;
  onClose: () => void;
};
const labels: Record<VehicleStatus, string> = {
  ACTIVO: "Activo",
  MANTENIMIENTO: "Mantenimiento",
  BAJA: "Dado de baja",
};

export function VehicleDeactivationDialog({
  vehicle,
  initiallyUncertain,
  onUncertain,
  onConfirmed,
  onClose,
}: Props) {
  const [uncertain, setUncertain] = useState(initiallyUncertain);
  const [busy, setBusy] = useState<"saving" | "reading" | null>(null);
  const [observed, setObserved] = useState<VehicleStatus | null>(null);
  const [readFailed, setReadFailed] = useState(false);
  const [conflict, setConflict] = useState(false);
  const lock = useRef(false),
    alive = useRef(false);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const deactivate = async () => {
    if (lock.current || uncertain || observed) return;
    lock.current = true;
    setBusy("saving");
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      const revision = requireVehicleEditRevision(vehicle.edit_revision);
      // Remember uncertainty before dispatch, including when this modal is reopened.
      onUncertain(vehicle.id);
      setUncertain(true);
      const response = await vehicleService.deactivate(vehicle.id, revision);
      task.assertCurrent();
      if (!alive.current) return;
      if (readVehicleOutcome(response, vehicle.id) !== "BAJA")
        throw new Error("Acuse no confirmado");
      toast.success(`Vehículo ${vehicle.plate} dado de baja correctamente.`);
      onConfirmed(vehicle.id);
    } catch (error) {
      if (alive.current && (!task || task.isCurrent())) {
        setUncertain(true);
        setConflict(isAssignmentConflict(error));
      }
    } finally {
      lock.current = false;
      if (alive.current) setBusy(null);
    }
  };
  const consult = async () => {
    if (lock.current) return;
    lock.current = true;
    setBusy("reading");
    setReadFailed(false);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      const response = await vehicleService.getById(vehicle.id);
      task.assertCurrent();
      if (alive.current) setObserved(readVehicleOutcome(response, vehicle.id));
    } catch {
      if (alive.current && (!task || task.isCurrent())) setReadFailed(true);
    } finally {
      lock.current = false;
      if (alive.current) setBusy(null);
    }
  };
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !lock.current) onClose();
      }}
    >
      <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-amber-200 sm:max-w-[450px]">
        <DialogHeader className="shrink-0">
          <div className="mb-2 flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-50 text-amber-700">
            <Truck aria-hidden="true" className="h-6 w-6" />
          </div>
          <DialogTitle>
            {uncertain
              ? "Revisar resultado de la baja"
              : "Confirmar Baja de Vehículo"}
          </DialogTitle>
          <DialogDescription>
            Revisa el vehículo y su estado antes de continuar. La baja impide
            nuevas asignaciones.
          </DialogDescription>
        </DialogHeader>
        <div className="min-h-0 space-y-4 overflow-y-auto">
          <div className="rounded-xl border border-blue-100 bg-gradient-to-br from-blue-50 to-cyan-50 p-4">
            <p className="font-semibold text-slate-900">{vehicle.model}</p>
            <p className="mt-1 font-mono text-sm text-blue-800">
              {vehicle.plate}
            </p>
          </div>
          {!uncertain ? (
            <div className="rounded-xl border border-rose-100 bg-rose-50 p-4 text-sm text-rose-900">
              <p className="flex items-center gap-2 font-semibold">
                <AlertTriangle aria-hidden="true" className="h-4 w-4" />
                Consecuencias
              </p>
              <ul className="mt-2 list-inside list-disc space-y-2">
                <li>El vehículo no podrá asignarse a nuevos repartidores.</li>
                <li>
                  Si está asignado, revisa y libera primero su asignación.
                </li>
                <li>
                  La baja quedará registrada en el historial de auditoría.
                </li>
              </ul>
            </div>
          ) : (
            <div
              role="status"
              aria-live="polite"
              className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm leading-relaxed text-amber-950"
            >
              <p className="font-semibold">
                {busy === "saving"
                  ? "Solicitud en curso"
                  : "Resultado sin confirmar"}
              </p>
              <p className="mt-2">
                Consulta el estado actual antes de realizar otra acción. No se
                repetirá automáticamente la solicitud de baja.
              </p>
            </div>
          )}
          {observed && (
            <div
              role="status"
              className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-950"
            >
              <p className="flex items-center gap-2 font-semibold">
                <ShieldCheck aria-hidden="true" className="h-4 w-4" />
                Estado consultado: {labels[observed]}
              </p>
              <p className="mt-2">
                Esta lectura muestra el estado actual; no identifica quién lo
                cambió ni confirma la autoría de la solicitud anterior. Revisa
                la ficha para preparar una nueva acción.
              </p>
            </div>
          )}
          {readFailed && (
            <p
              role="alert"
              className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
            >
              No se pudo consultar un estado válido. Se conserva la revisión;
              puedes repetir únicamente la consulta.
            </p>
          )}
        </div>
        <DialogFooter className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0">
          {uncertain ? (
            <Button
              onClick={() => void consult()}
              disabled={!!busy}
              className="w-full"
            >
              <RefreshCw aria-hidden="true" className="mr-2 h-4 w-4" />
              {busy === "reading"
                ? "Consultando..."
                : "Consultar estado actual"}
            </Button>
          ) : (
            <Button
              variant="destructive"
              onClick={() => void deactivate()}
              disabled={!!busy}
              className="w-full"
            >
              Sí, dar de baja
            </Button>
          )}
          {conflict && (
            <Button variant="destructive" disabled className="w-full">
              Sí, dar de baja
            </Button>
          )}
          <Button
            variant="outline"
            onClick={() => {
              if (!lock.current) onClose();
            }}
            disabled={!!busy}
            className="w-full"
          >
            {conflict
              ? "Cerrar y actualizar"
              : uncertain
                ? "Volver al catálogo"
                : "Cancelar"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
