"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, ShieldAlert, CheckCircle, Trash2 } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { capturePrivateTask } from "@/lib/private-task";
import { zoneService } from "@/services/zone.service";
import {
  readZoneMetadata,
  readZoneUpdateAcknowledgement,
  readZoneDeletionAcknowledgement,
  type ZoneMetadata,
} from "@/lib/zone-mutation-outcome";
import { isZoneMetadataRevision } from "@/lib/zone-metadata-revision";
import type { Zone } from "@/types/zone";
import { toast } from "@/lib/feedback";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";

type Target = Pick<Zone, "id" | "name" | "metadata_revision">;
type Phase =
  | "ready"
  | "sending"
  | "rejected"
  | "uncertain"
  | "confirmed"
  | "denied"
  | "conflict"
  | "incompatible";
export interface ZoneMutation {
  kind: "update" | "delete";
  phase: Phase;
  target: Target;
  payload?: ZoneMetadata;
  message?: string;
  notice?: string;
}
export function useZoneMutation({
  onRecord,
  onRetire,
  onRefresh,
}: {
  onRecord?: (zone: Zone) => void;
  onRetire?: () => void;
  onRefresh?: () => Promise<boolean>;
} = {}) {
  const { user, isAuthenticated } = useAuthStore();
  const actorKey = JSON.stringify([user?.id, user?.role, isAuthenticated]);
  const actorIdentity = useRef(actorKey);
  actorIdentity.current = actorKey;
  const permitted =
    isAuthenticated && !!user && ["GERENTE", "SUPERADMIN"].includes(user.role);
  const [operation, setOperation] = useState<ZoneMutation | null>(null),
    [open, setOpen] = useState(false),
    [reading, setReading] = useState(false);
  const current = useRef<ZoneMutation | null>(null),
    alive = useRef(false),
    readLock = useRef(false),
    callbacks = useRef({ onRecord, onRetire, onRefresh });
  callbacks.current = { onRecord, onRetire, onRefresh };
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const replace = (next: ZoneMutation | null) => {
    current.current = next;
    setOperation(next);
  };
  const available = () =>
    permitted &&
    !readLock.current &&
    (!current.current || current.current.phase === "rejected");
  const retire = (op: ZoneMutation) => {
    callbacks.current.onRetire?.();
    replace({
      ...op,
      payload: undefined,
      phase: "denied",
      message:
        "El acceso no permite continuar. Los cambios del borrador se retiraron.",
      notice: undefined,
    });
  };
  const send = async (op: ZoneMutation) => {
    if (!isZoneMetadataRevision(op.target.metadata_revision)) {
      replace({
        ...op,
        phase: "incompatible",
        payload: undefined,
        message:
          "La ficha no incluye una revisión válida. Consulta una versión actualizada antes de escribir.",
      });
      setOpen(true);
      return;
    }
    const actor = actorIdentity.current;
    replace({ ...op, phase: "sending", message: undefined, notice: undefined });
    setOpen(true);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      if (op.kind === "update") {
        const result = await zoneService.update(
          op.target.id,
          op.payload!,
          op.target.metadata_revision,
        );
        task.assertCurrent();
        if (!alive.current || actorIdentity.current !== actor) return;
        readZoneUpdateAcknowledgement(result, op.target.id, op.payload!);
      } else {
        const result = await zoneService.delete(
          op.target.id,
          op.target.metadata_revision,
        );
        task.assertCurrent();
        if (!alive.current || actorIdentity.current !== actor) return;
        readZoneDeletionAcknowledgement(
          result,
          op.target.id,
          op.target.metadata_revision,
        );
      }
      replace({
        ...op,
        phase: "confirmed",
        message:
          op.kind === "update"
            ? "Zona actualizada correctamente."
            : "Zona eliminada correctamente.",
      });
      toast.success(
        op.kind === "update"
          ? "Zona actualizada correctamente."
          : "Zona eliminada correctamente.",
      );
    } catch (failure: unknown) {
      if (
        !alive.current ||
        actorIdentity.current !== actor ||
        (task && !task.isCurrent())
      )
        return;
      const status =
        failure && typeof failure === "object" && "status" in failure
          ? failure.status
          : undefined;
      if (status === 401 || status === 403) retire(op);
      else if (
        status === 409 &&
        failure &&
        typeof failure === "object" &&
        "code" in failure &&
        failure.code === "ZONE_METADATA_CONFLICT"
      )
        replace({
          ...op,
          phase: "conflict",
          payload: undefined,
          message:
            "La zona cambió desde que cargaste la ficha. Consulta los datos actuales; se descartará el borrador y no se repetirá la operación.",
        });
      else if (status === 428)
        replace({
          ...op,
          phase: "incompatible",
          payload: undefined,
          message:
            "Consulta una ficha compatible antes de escribir. La operación no se reenvía.",
        });
      else if (status === 400 || status === 422)
        replace({
          ...op,
          phase: "rejected",
          message:
            op.kind === "update"
              ? "Revisa los datos de la zona; el código puede estar registrado. Corrige antes de guardar."
              : "La eliminación fue rechazada. Revisa los datos y permisos antes de decidir otra acción.",
        });
      else
        replace({
          ...op,
          phase: "uncertain",
          message:
            "No se pudo confirmar el resultado. El envío permanece bloqueado; consulta la ficha sin repetir la operación.",
        });
    }
  };
  const save = (target: Target, payload: ZoneMetadata) => {
    if (!available()) {
      setOpen(true);
      return;
    }
    void send({
      kind: "update",
      phase: "sending",
      target: { ...target },
      payload: { ...payload },
    });
  };
  const validate = (target: Target, message: string) => {
    if (!available()) return;
    replace({
      kind: "update",
      phase: "rejected",
      target: { ...target },
      message,
    });
    setOpen(true);
  };
  const beginDelete = (target: Target) => {
    if (!available()) {
      setOpen(true);
      return;
    }
    replace({ kind: "delete", phase: "ready", target: { ...target } });
    setOpen(true);
  };
  const confirmDelete = () => {
    const op = current.current;
    if (
      !permitted ||
      readLock.current ||
      !op ||
      op.kind !== "delete" ||
      !["ready", "rejected"].includes(op.phase)
    )
      return;
    void send(op);
  };
  const changeOpen = (value: boolean) => {
    if (current.current?.phase === "sending" || readLock.current) return;
    if (!value && current.current?.phase === "ready") replace(null);
    setOpen(value);
  };
  const read = async () => {
    const op = current.current;
    if (
      !permitted ||
      !op ||
      readLock.current ||
      !["uncertain", "confirmed", "conflict", "incompatible"].includes(op.phase)
    )
      return;
    const actor = actorIdentity.current;
    readLock.current = true;
    setReading(true);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      if (
        op.kind === "delete" &&
        op.phase === "confirmed" &&
        callbacks.current.onRefresh
      ) {
        const ok = await callbacks.current.onRefresh();
        task.assertCurrent();
        if (!alive.current || actorIdentity.current !== actor) return;
        if (ok) {
          replace(null);
          setOpen(false);
        } else
          replace({
            ...op,
            notice:
              "No se pudo confirmar el catálogo. La eliminación sigue confirmada y no se repite.",
          });
        return;
      }
      const value = await zoneService.getById(op.target.id);
      task.assertCurrent();
      if (!alive.current || actorIdentity.current !== actor) return;
      const record = readZoneMetadata(value, op.target.id);
      if (
        ["conflict", "incompatible"].includes(op.phase) ||
        (op.phase === "confirmed" && op.kind === "update")
      ) {
        if (!isZoneMetadataRevision(record.metadata_revision))
          throw new Error("Ficha incompatible");
      }
      callbacks.current.onRecord?.(record);
      if (["conflict", "incompatible"].includes(op.phase)) {
        replace(null);
        setOpen(false);
        return;
      }
      if (op.kind === "update" && op.phase === "confirmed") {
        replace(null);
        setOpen(false);
      } else
        replace({
          ...op,
          notice:
            "Ficha consultada. Lo observado no demuestra el desenlace del envío anterior ni quién modificó el registro. La operación sigue bloqueada.",
        });
    } catch (failure: unknown) {
      if (
        !alive.current ||
        actorIdentity.current !== actor ||
        (task && !task.isCurrent())
      )
        return;
      const status =
        failure && typeof failure === "object" && "status" in failure
          ? failure.status
          : undefined;
      if (status === 401 || status === 403) retire(op);
      else
        replace({
          ...op,
          notice:
            op.phase === "confirmed"
              ? "No se pudo confirmar la consulta. El resultado anterior sigue confirmado y no se repite el envío."
              : status === 404
                ? "La ficha no está disponible en esta consulta. Esto no atribuye su eliminación al envío anterior; la operación sigue bloqueada."
                : "No se pudo confirmar la ficha. Se conserva el bloqueo y no se repite el envío.",
        });
    } finally {
      readLock.current = false;
      if (alive.current) setReading(false);
    }
  };
  return {
    operation,
    open,
    reading,
    changeOpen,
    save,
    validate,
    beginDelete,
    confirmDelete,
    read,
    catalog: !!onRefresh,
    busy: !!operation && operation.phase !== "rejected",
    sending: operation?.phase === "sending",
  };
}
export type ZoneMutationController = ReturnType<typeof useZoneMutation>;
export function ZoneMutationDialog({
  control,
  deleteLabel = "Sí, eliminar zona",
}: {
  control: ZoneMutationController;
  deleteLabel?: string;
}) {
  const router = useRouter(),
    body = useRef<HTMLDivElement>(null);
  const {
    operation: op,
    open,
    reading,
    changeOpen,
    confirmDelete,
    read,
  } = control;
  useEffect(() => {
    if (body.current) body.current.scrollTop = 0;
  }, [op?.phase, op?.message, op?.notice]);
  if (!op) return null;
  const pending = op.phase === "sending" || reading;
  return (
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-violet-200 transition-none sm:max-w-[520px]">
        <DialogHeader className="shrink-0">
          <div
            className={`mb-2 flex h-10 w-10 items-center justify-center rounded-2xl ${op.phase === "confirmed" ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}
          >
            {op.phase === "confirmed" ? (
              <CheckCircle aria-hidden="true" />
            ) : op.phase === "ready" ? (
              <Trash2 aria-hidden="true" />
            ) : (
              <ShieldAlert aria-hidden="true" />
            )}
          </div>
          <DialogTitle>
            {op.phase === "ready"
              ? "Eliminar Zona"
              : op.phase === "sending"
                ? "Procesando zona"
                : op.phase === "confirmed"
                  ? "Resultado confirmado"
                  : op.phase === "denied"
                    ? "Revisar acceso"
                    : op.phase === "conflict"
                      ? "La zona cambió"
                      : op.phase === "incompatible"
                        ? "Consultar ficha compatible"
                        : op.phase === "uncertain"
                          ? "Revisar resultado pendiente"
                          : "Revisa los datos de la zona"}
          </DialogTitle>
          <DialogDescription>
            Metadatos operativos y eliminación de zonas. Tarifas y factores
            conservan sus controles independientes.
          </DialogDescription>
        </DialogHeader>
        <div ref={body} className="min-h-0 space-y-4 overflow-y-auto py-1">
          <p className="break-words font-semibold text-slate-950">
            <strong>{op.target.name}</strong>
          </p>
          <p className="break-all font-mono text-xs text-slate-600">
            ID zona: {op.target.id}
          </p>
          {op.phase === "ready" && (
            <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-950">
              Esta acción no se puede deshacer. El backend liberará a los
              repartidores asignados a esta zona. Confirma la identidad cargada
              antes de eliminar.
            </p>
          )}
          {op.phase === "sending" && (
            <p role="status" className="flex items-center gap-2 text-sm">
              <Loader2
                aria-hidden="true"
                className="h-4 w-4 animate-spin motion-reduce:animate-none"
              />
              Esperando la respuesta del servidor…
            </p>
          )}
          {op.message && (
            <p
              role={op.phase === "confirmed" ? "status" : "alert"}
              className={`rounded-xl border p-3 text-sm ${op.phase === "confirmed" ? "border-emerald-200 bg-emerald-50 text-emerald-950" : "border-amber-200 bg-amber-50 text-amber-950"}`}
            >
              {op.message}
            </p>
          )}
          {op.phase === "confirmed" && op.kind === "update" && op.payload && (
            <div className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-950">
              <p className="break-words font-semibold">{op.payload.name}</p>
              <p className="break-all font-mono">
                Código confirmado: {op.payload.code}
              </p>
            </div>
          )}
          {op.notice && (
            <p
              role="status"
              className="rounded-xl border border-blue-100 bg-blue-50 p-3 text-sm text-blue-950"
            >
              {op.notice}
            </p>
          )}
          {op.phase === "uncertain" && (
            <p className="rounded-xl bg-gradient-to-br from-violet-50 to-cyan-50 p-3 text-sm leading-relaxed text-blue-950">
              Consultar solo lee el estado actual. No confirma ni revierte el
              envío anterior y mantiene bloqueadas nuevas escrituras desde esta
              pantalla, incluso al cerrar y reabrir el diálogo. Salir o recargar
              descarta esta barrera local. Una consulta posterior no garantiza
              que un envío anterior haya terminado.
            </p>
          )}
        </div>
        <DialogFooter
          data-zone-mutation-actions
          className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0"
        >
          {op.kind === "delete" && ["ready", "rejected"].includes(op.phase) && (
            <Button
              className="w-full"
              variant="destructive"
              onClick={confirmDelete}
            >
              {deleteLabel}
            </Button>
          )}
          {(["uncertain", "conflict", "incompatible"].includes(op.phase) ||
            (op.phase === "confirmed" &&
              (op.kind === "update" || control.catalog))) && (
            <Button
              className="w-full"
              variant="outline"
              disabled={pending}
              onClick={read}
            >
              {reading
                ? "Consultando…"
                : op.phase === "confirmed"
                  ? op.kind === "delete"
                    ? "Actualizar catálogo"
                    : "Cargar ficha para otra edición"
                  : "Consultar ficha actual"}
            </Button>
          )}
          {["confirmed", "uncertain"].includes(op.phase) &&
            !control.catalog && (
              <Button
                className="w-full"
                disabled={pending}
                onClick={() => router.push("/manager/fleet/zones")}
              >
                Volver al catálogo
              </Button>
            )}
          <Button
            className="w-full"
            variant="outline"
            disabled={pending}
            onClick={() => changeOpen(false)}
          >
            {op.phase === "sending"
              ? op.kind === "update"
                ? "Guardando..."
                : "Eliminando..."
              : op.phase === "ready"
                ? "Cancelar"
                : "Entendido"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
