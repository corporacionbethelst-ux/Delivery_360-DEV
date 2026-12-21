"use client";
import { useEffect, useRef, useState } from "react";
import { ZoneRecoveryVault } from "@/components/zones/ZoneRecoveryVault";
import { ZoneReceiptExport } from "@/components/zones/ZoneReceiptExport";
import { useRouter } from "next/navigation";
import { Loader2, ShieldAlert, CheckCircle, Trash2 } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { capturePrivateTask } from "@/lib/private-task";
import { zoneService } from "@/services/zone.service";
import {
  readZoneMetadata,
  readZoneUpdateAcknowledgement,
  type ZoneMetadata,
} from "@/lib/zone-mutation-outcome";
import { isZoneMetadataRevision } from "@/lib/zone-metadata-revision";
import { readZoneDeletionReceipt } from "@/lib/zone-deletion-receipt";
import { createZoneDeletionKey } from "@/lib/zone-deletion-request";
import { readPendingZoneDeletion, rememberZoneDeletion, forgetZoneDeletion,
  ZONE_DELETION_IMPORTED, type PendingZoneDeletion } from "@/lib/zone-deletion-journal";
import { downloadZoneDeletionRecovery } from "@/lib/zone-recovery-download";
import type { ZoneDeletionReceipt, Zone } from "@/types/zone";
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
  | "storage-blocked"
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
  requestKey?: string;
  actorId?: string;
  receipt?: ZoneDeletionReceipt;
  retryAvailable?: boolean;
  retryRequested?: boolean;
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
  const operationOwner = useRef(actorKey);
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
  useEffect(() => {
    current.current = null;
    setOperation(null);
    setOpen(false);
    if (permitted) restorePending();
    const imported = (event: Event) => {
      if (!permitted || !alive.current || actorIdentity.current !== actorKey ||
        (event as CustomEvent<unknown>).detail !== user?.id ||
        current.current?.phase === "sending" || readLock.current) return;
      restorePending();
    };
    window.addEventListener(ZONE_DELETION_IMPORTED, imported);
    return () => window.removeEventListener(ZONE_DELETION_IMPORTED, imported);
    // Only account/role transitions restore; never fetch or replay automatically.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [actorKey]);
  const replace = (next: ZoneMutation | null) => {
    operationOwner.current = actorIdentity.current;
    current.current = next;
    setOperation(next);
  };
  const restorePending = () => {
    try {
      const pending = readPendingZoneDeletion(user!.id);
      if (!pending) return false;
      replace({ kind: "delete", phase: "uncertain",
        actorId: pending.actorId, requestKey: pending.requestKey,
        target: { id: pending.zoneId, name: "Zona con eliminación pendiente",
          metadata_revision: pending.metadataRevision },
        message: "Se recuperó una solicitud pendiente de esta pestaña. Consulta su comprobante; no se repetirá la eliminación." });
    } catch {
      replace({ kind: "delete", phase: "storage-blocked",
        target: { id: "", name: "Revisar registro pendiente" },
        message: "No se pudo leer el registro de esta pestaña. Las escrituras de zonas permanecen bloqueadas. Conserva las claves disponibles y revisa el almacenamiento antes de continuar." });
    }
    setOpen(true);
    return true;
  };
  const available = () => {
    if (!permitted || readLock.current ||
      (current.current && current.current.phase !== "rejected")) return false;
    return !restorePending();
  };
  const journal = (op: ZoneMutation): PendingZoneDeletion => ({
    version: 1, actorId: op.actorId!, requestKey: op.requestKey!,
    zoneId: op.target.id, metadataRevision: op.target.metadata_revision!,
  });
  const clearJournal = (op: ZoneMutation) => {
    if (op.kind === "delete") forgetZoneDeletion(journal(op));
  };
  const retire = (op: ZoneMutation) => {
    callbacks.current.onRetire?.();
    replace({
      ...op,
      payload: undefined,
      phase: "denied",
      retryAvailable: false,
      retryRequested: false,
      requestKey: undefined,
      actorId: undefined,
      receipt: undefined,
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
    if (op.kind === "delete" && (!op.requestKey || op.actorId !== user?.id))
      return;
    if (op.kind === "delete") {
      try { rememberZoneDeletion(journal(op)); }
      catch {
        if (!restorePending()) {
          replace({ ...op, phase: "storage-blocked", message:
            "No se pudo conservar la solicitud en esta pestaña. No se envió la eliminación. Revisa el almacenamiento antes de continuar." });
          setOpen(true);
        }
        return;
      }
    }
    const actor = actorIdentity.current;
    let receipt: ZoneDeletionReceipt | undefined;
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
        const result = await zoneService.deleteWithReceipt(
          op.target.id,
          op.target.metadata_revision,
          op.requestKey!,
          op.actorId!,
        );
        task.assertCurrent();
        if (!alive.current || actorIdentity.current !== actor) return;
        receipt = readZoneDeletionReceipt(result, {
          requestKey: op.requestKey!,
          actorId: op.actorId!,
          zoneId: op.target.id,
          metadataRevision: op.target.metadata_revision,
        });
      }
      clearJournal(op);
      replace({
        ...op,
        phase: "confirmed",
        receipt,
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
      if (status === 400 || status === 422 || status === 428 ||
        (status === 409 && failure && typeof failure === "object" &&
          "code" in failure && failure.code === "ZONE_METADATA_CONFLICT")) clearJournal(op);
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
    try {
      const requestKey = createZoneDeletionKey();
      replace({
        kind: "delete",
        phase: "ready",
        target: { ...target },
        requestKey,
        actorId: user!.id,
      });
    } catch {
      replace({
        kind: "delete",
        phase: "incompatible",
        target: { ...target },
        message:
          "No se pudo preparar una clave segura. Usa un navegador compatible antes de eliminar; no se envió la solicitud.",
      });
    }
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
    else if (!value && current.current?.retryRequested) replace({ ...current.current, retryRequested: false });
    setOpen(value);
  };
  const read = async () => {
    const op = current.current;
    if (
      !permitted ||
      !op ||
      readLock.current ||
      op.retryRequested ||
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
  const readReceipt = async () => {
    const op = current.current;
    if (
      !permitted ||
      !op ||
      op.kind !== "delete" ||
      op.phase !== "uncertain" ||
      op.retryRequested ||
      !op.requestKey ||
      op.actorId !== user?.id ||
      readLock.current
    )
      return;
    const actor = actorIdentity.current;
    readLock.current = true;
    setReading(true);
    replace({ ...op, retryAvailable: false, retryRequested: false });
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      const value = await zoneService.getDeletionReceipt(
        op.requestKey,
        op.actorId,
      );
      task.assertCurrent();
      if (!alive.current || actorIdentity.current !== actor) return;
      const receipt = readZoneDeletionReceipt(value, {
        requestKey: op.requestKey,
        actorId: op.actorId,
        zoneId: op.target.id,
        metadataRevision: op.target.metadata_revision,
      });
      clearJournal(op);
      replace({
        ...op,
        receipt,
        phase: "confirmed",
        retryAvailable: false,
        retryRequested: false,
        message: "El comprobante confirma la eliminación de esta zona.",
        notice: undefined,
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
          retryAvailable: status === 404,
          retryRequested: false,
          notice:
            status === 404
              ? "No hay un comprobante disponible en esta consulta. La solicitud podría seguir en curso; se conserva el bloqueo y no se reenvía."
              : "No se pudo confirmar el comprobante. Conserva la clave; la operación sigue bloqueada y no se reenvía.",
        });
    } finally {
      readLock.current = false;
      if (alive.current) setReading(false);
    }
  };
  const samePending = (op: ZoneMutation) => {
    const saved = readPendingZoneDeletion(user!.id);
    return !!saved && saved.actorId === user!.id && saved.actorId === op.actorId &&
      saved.zoneId === op.target.id && saved.requestKey === op.requestKey &&
      saved.metadataRevision === op.target.metadata_revision;
  };
  const retryUnavailable = (op: ZoneMutation) => replace({ ...op,
    retryAvailable: false, retryRequested: false,
    notice: "El registro pendiente no permite preparar este reenvío. Conserva la clave; no se envió otra solicitud ni se reemplazó el registro." });
  const prepareRetry = () => {
    const op = current.current;
    if (!permitted || !op || op.kind !== "delete" || op.phase !== "uncertain" ||
      !op.retryAvailable || op.retryRequested || readLock.current || op.actorId !== user?.id) return;
    try {
      capturePrivateTask().assertCurrent();
      if (!samePending(op)) { retryUnavailable(op); return; }
      replace({ ...op, retryRequested: true, notice: undefined }); setOpen(true);
    } catch { retryUnavailable(op); }
  };
  const confirmRetry = async () => {
    const op = current.current;
    if (!permitted || !op || op.kind !== "delete" || op.phase !== "uncertain" ||
      !op.retryAvailable || !op.retryRequested || !op.requestKey ||
      op.actorId !== user?.id || readLock.current) return;
    const actor = actorIdentity.current;
    let task: ReturnType<typeof capturePrivateTask>;
    try {
      task = capturePrivateTask();
      if (!samePending(op)) { retryUnavailable(op); return; }
    } catch { retryUnavailable(op); return; }
    // Reserve synchronously. The existing key, actor, zone and revision never change.
    replace({ ...op, phase: "sending", retryAvailable: false, retryRequested: false, message: undefined, notice: undefined });
    try {
      const value = await zoneService.deleteWithReceipt(op.target.id,
        op.target.metadata_revision!, op.requestKey, op.actorId!);
      task.assertCurrent();
      if (!alive.current || actorIdentity.current !== actor) return;
      const receipt = readZoneDeletionReceipt(value, { requestKey: op.requestKey,
        actorId: op.actorId!, zoneId: op.target.id, metadataRevision: op.target.metadata_revision });
      clearJournal(op);
      replace({ ...op, phase: "confirmed", retryAvailable: false, retryRequested: false,
        receipt, message: "El comprobante confirma la eliminación de esta zona.", notice: undefined });
      toast.success("Eliminación confirmada por su comprobante.");
    } catch (failure: unknown) {
      if (!alive.current || actorIdentity.current !== actor || !task.isCurrent()) return;
      const status = failure && typeof failure === "object" && "status" in failure ? failure.status : undefined;
      if (status === 401 || status === 403) retire(op);
      else replace({ ...op, phase: "uncertain", retryAvailable: false, retryRequested: false,
        notice: "No se pudo confirmar el reenvío. Conserva la clave y consulta el comprobante antes de decidir otra acción; el registro pendiente se mantiene." });
    }
  };
  const exportRecovery = () => {
    const op = current.current;
    if (!permitted || !op || op.kind !== "delete" || op.phase !== "uncertain" || op.retryRequested ||
      !op.requestKey || op.actorId !== user?.id || readLock.current) return;
    try {
      capturePrivateTask().assertCurrent();
      downloadZoneDeletionRecovery(journal(op));
      toast.success("Archivo de recuperación preparado. No confirma la eliminación.");
    } catch {
      replace({ ...op, notice: "No se pudo preparar el archivo. Conserva la clave visible; el envío sigue bloqueado y no se repite." });
    }
  };
  return {
    prepareRetry,
    confirmRetry,
    exportRecovery,
    operation: operationOwner.current === actorKey ? operation : null,
    open: operationOwner.current === actorKey && open,
    reading,
    changeOpen,
    save,
    validate,
    beginDelete,
    confirmDelete,
    readReceipt,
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
    readReceipt,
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
            {op.retryRequested ? "Confirmar reenvío de solicitud" : op.phase === "ready"
              ? "Eliminar Zona"
              : op.phase === "sending"
                ? "Procesando zona"
                : op.phase === "confirmed"
                  ? "Resultado confirmado"
                  : op.phase === "storage-blocked"
                    ? "Revisar almacenamiento"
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
          {op.target.id && (
            <p className="break-all font-mono text-xs text-slate-600">
              ID zona: {op.target.id}
            </p>
          )}
          {op.kind === "delete" && op.requestKey && (
            <div className="space-y-2 rounded-xl border border-violet-200 bg-gradient-to-br from-violet-50 to-cyan-50 p-3">
              <label
                htmlFor="zone-deletion-key"
                className="text-sm font-semibold text-violet-950"
              >
                Clave del comprobante
              </label>
              <input
                id="zone-deletion-key"
                aria-label="Clave del comprobante"
                readOnly
                value={op.requestKey}
                className="w-full min-w-0 rounded-lg border border-violet-200 bg-white p-2 font-mono text-xs"
                autoComplete="off"
                spellCheck={false}
              />
              <p className="text-xs leading-relaxed text-slate-700">
                Esta pestaña conserva la clave antes del envío para recuperarla
                al recargar. Guarda también una copia si vas a cerrar la pestaña.
                Consultar el comprobante no repite la eliminación.
              </p>
              {op.receipt && (
                <p role="status" className="text-sm text-emerald-900">
                  Comprobante verificado para esta zona y solicitud.
                </p>
              )}
            </div>
          )}
          {op.retryRequested && <p className="rounded-xl border border-violet-200 bg-gradient-to-br from-violet-50 to-cyan-50 p-3 text-sm text-violet-950">
            Se reenviará la solicitud con su misma cuenta, clave y revisión originales.
            Si aún no se ejecutó, puede eliminar la zona y liberar a sus repartidores ahora.
            Si ya se confirmó, el servidor devolverá el mismo comprobante.
            Revisa el ID de la zona y la clave antes de confirmar.
          </p>}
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
              Consultar la ficha solo lee el estado actual. No confirma ni
              revierte el envío anterior y mantiene bloqueadas nuevas escrituras
              desde esta pantalla, incluso al cerrar y reabrir el diálogo.
              {op.kind === "delete" ? " La solicitud se conserva al recargar esta pestaña; otras pestañas y el cierre de la sesión del navegador requieren conservar la clave por separado." : " Recargar descarta la barrera local de edición."}
              Una consulta posterior no garantiza que un envío anterior haya terminado.
            </p>
          )}
        </div>
        <DialogFooter
          data-zone-mutation-actions
          className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0"
        >
          {op.kind === "delete" && op.phase === "confirmed" && op.receipt && op.actorId && op.requestKey && (
            <ZoneReceiptExport receipt={op.receipt} expected={{ actorId: op.actorId,
              requestKey: op.requestKey, zoneId: op.target.id, metadataRevision: op.target.metadata_revision }} />
          )}
          {op.kind === "delete" && op.phase === "uncertain" && !op.retryRequested && op.actorId && op.requestKey && op.target.metadata_revision && (
            <ZoneRecoveryVault disabled={pending} pending={{ version: 1, actorId: op.actorId,
              requestKey: op.requestKey, zoneId: op.target.id, metadataRevision: op.target.metadata_revision }} />
          )}
          {op.kind === "delete" && ["ready", "rejected"].includes(op.phase) && (
            <Button
              className="w-full"
              variant="destructive"
              onClick={confirmDelete}
            >
              {deleteLabel}
            </Button>
          )}
          {op.kind === "delete" &&
            op.phase === "uncertain" &&
            !op.retryRequested &&
            op.requestKey && (
              <Button
                className="w-full"
                variant="outline"
                disabled={pending}
                onClick={readReceipt}
              >
                {reading ? "Consultando…" : "Consultar comprobante"}
              </Button>
            )}
          {op.kind === "delete" && op.phase === "uncertain" && !op.retryRequested && op.requestKey && (
            <Button className="w-full border-violet-200 text-violet-900" variant="outline"
              disabled={pending} onClick={control.exportRecovery}>Guardar archivo de recuperación</Button>
          )}
          {!op.retryRequested && (["uncertain", "conflict", "incompatible"].includes(op.phase) ||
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
          {!op.retryRequested && ["confirmed", "uncertain"].includes(op.phase) &&
            !control.catalog && (
              <Button
                className="w-full"
                disabled={pending}
                onClick={() => router.push("/manager/fleet/zones")}
              >
                Volver al catálogo
              </Button>
            )}
          {op.kind === "delete" && op.phase === "uncertain" && op.retryAvailable && (
            <Button className="h-auto min-h-10 w-full whitespace-normal" disabled={pending}
              variant={op.retryRequested ? "destructive" : "outline"}
              onClick={() => op.retryRequested ? void control.confirmRetry() : control.prepareRetry()}>
              {op.retryRequested ? "Sí, reenviar con la misma clave" : "Revisar reenvío con la misma clave"}
            </Button>
          )}
          <Button
            className="w-full"
            variant="outline"
            disabled={pending}
            onClick={() => changeOpen(false)}
          >
            {op.retryRequested ? "Cancelar reenvío" : op.phase === "sending"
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
