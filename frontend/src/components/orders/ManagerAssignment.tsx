"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { UserCheck, Wand2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { DeliveryReadDialog } from "@/components/operations/DeliveryReadDialog";
import {
  SectionHeading,
  operationStyles,
} from "@/components/operations/OperationsUI";
import { useAuthStore } from "@/stores/authStore";
import { capturePrivateTask } from "@/lib/private-task";
import { getCredentialGeneration, SessionChangedError } from "@/lib/auth-session";
import { useOrderCancellationGuard } from "@/hooks/useOrderCancellationGuard";
import { useOrderAssignmentGuard } from "@/hooks/useOrderAssignmentGuard";
import {
  checkedOperatorOrder,
  orderAccessDenied,
  type OperatorOrderRecord,
} from "@/lib/operator-order-detail";
import {
  mayAssign,
  mayAutoAssign,
  readAssignmentIntent,
  assignmentRaw,
  saveAssignmentIntent,
  clearAssignmentIntent,
  type AssignmentIntent,
} from "@/lib/manager-order-assignment";
import { riderService } from "@/services/rider.service";
import { orderService } from "@/services/order.service";
import { useOrderDetail } from "@/hooks/useOrderDetail";
import type { Rider } from "@/types/user";

type Pending = {
  raw: string | null;
  intent: AssignmentIntent | null;
  invalid: boolean;
};
export function ManagerAssignment({
  read,
  onBusy,
}: {
  read: ReturnType<typeof useOrderDetail>;
  onBusy: (busy: boolean) => void;
}) {
  const row = read.data!;
  const owner = useAuthStore().user!.id;
  const [generation] = useState(() => getCredentialGeneration());
  const cancellationGuard = useOrderCancellationGuard(owner);
  const assignmentGuard = useOrderAssignmentGuard(owner);
  const refreshAssignments = assignmentGuard.refresh, refreshCancellations = cancellationGuard.refresh;
  const [pending, setPending] = useState<Pending>({
      raw: null,
      intent: null,
      invalid: true,
    }),
    [checking, setChecking] = useState(true),
    [reviewed, setReviewed] = useState(false),
    [riders, setRiders] = useState<Rider[]>([]),
    [riderError, setRiderError] = useState(false),
    [riderLoading, setRiderLoading] = useState(true),
    [selected, setSelected] = useState(""),
    [error, setError] = useState<string | null>(null),
    [busy, setBusy] = useState(false),
    [proposal, setProposal] = useState<{
      mode: "manual" | "auto";
      snapshot: OperatorOrderRecord;
      rider: string | null;
    } | null>(null),
    [closing, setClosing] = useState(false);
  const alive = useRef(false),
    lock = useRef(false),
    pendingRef = useRef(pending),
    sequence = useRef(0);
  const update = useCallback((value: Pending) => {
    pendingRef.current = value;
    setPending(value);
    setReviewed(false);
  }, []);
  const inspect = useCallback(() => {
    let value: Pending;
    try {
      value = { ...readAssignmentIntent(owner, row.id), invalid: false };
    } catch {
      let raw: string | null = null;
      try {
        raw = assignmentRaw(owner, row.id);
      } catch {}
      value = { raw, intent: null, invalid: true };
    }
    update(value);
    refreshAssignments();
    refreshCancellations();
    setChecking(false);
    return value;
  }, [owner, row.id, update, refreshAssignments, refreshCancellations]);
  const current = (task: ReturnType<typeof capturePrivateTask>) =>
    alive.current && generation === getCredentialGeneration() && task.generation === generation && task.isCurrent();
  const captureBoundTask = useCallback(() => {
    const task = capturePrivateTask();
    if (!alive.current || task.generation !== generation || !task.isCurrent()) throw new SessionChangedError();
    return task;
  }, [generation]);
  const loadRiders = useCallback(async () => {
    const ticket = ++sequence.current;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    setRiderLoading(true);
    setRiderError(false);
    try {
      task = captureBoundTask();
      const rows = await riderService.listRiders({ status_filter: "ACTIVO" });
      if (alive.current && generation === getCredentialGeneration() && task.generation === generation && ticket === sequence.current && task.isCurrent()) {
        setRiders(rows);
      }
    } catch {
      if (
        alive.current && generation === getCredentialGeneration() &&
        ticket === sequence.current &&
        (!task || task.isCurrent())
      ) {
        setRiders([]);
        setRiderError(true);
        setError(
          "No se pudo consultar el catálogo de repartidores. La orden y sus precios se conservan.",
        );
      }
    } finally {
      if (
        alive.current && generation === getCredentialGeneration() &&
        ticket === sequence.current &&
        (!task || task.isCurrent())
      )
        setRiderLoading(false);
    }
  }, [captureBoundTask, generation]);
  useEffect(() => {
    alive.current = true;
    inspect();
    void loadRiders();
    return () => {
      alive.current = false;
      sequence.current++;
    };
  }, [inspect, loadRiders]);
  const cancellationBlocked = cancellationGuard.isBlocked(row.id);
  const blocked = pending.invalid || pending.raw !== null || assignmentGuard.isBlocked(row.id) || cancellationBlocked;
  useEffect(() => {
    onBusy(busy || blocked || checking);
    return () => onBusy(false);
  }, [busy, blocked, checking, onBusy]);
  const safe = () =>
    !checking &&
    !blocked &&
    !lock.current &&
    !read.loading &&
    !read.error &&
    mayAssign(row);
  function same(raw: string | null) {
    try {
      if (assignmentRaw(owner, row.id) === raw) return true;
    } catch {}
    const value = inspect();
    if (value.raw === null && !value.invalid)
      update({ ...value, invalid: true });
    return false;
  }
  async function query() {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setReviewed(false);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    const raw = pendingRef.current.raw;
    try {
      task = captureBoundTask();
      const value = await read.load();
      if (current(task) && value && same(raw)) {
        setReviewed(true);
        toast.info(
          "Asignación actual consultada. Revisa el resultado antes de cerrar el recordatorio.",
        );
      }
    } catch {
      if (alive.current && generation === getCredentialGeneration() && (!task || task.isCurrent()))
        setError("No se pudo comprobar la asignación. Consulta de nuevo.");
    } finally {
      lock.current = false;
      if (alive.current && generation === getCredentialGeneration()) setBusy(false);
    }
  }
  async function closeReminder() {
    if (lock.current || !reviewed) return;
    try {
      const task = captureBoundTask();
      clearAssignmentIntent(owner, row.id, pendingRef.current.raw);
      task.assertCurrent();
      inspect();
      setClosing(false);
      toast.info(
        "Recordatorio cerrado después de la revisión. No se ha reenviado la asignación.",
      );
    } catch {
      if (!alive.current || generation !== getCredentialGeneration()) return;
      inspect();
      setClosing(false);
      setError(
        "El recordatorio cambió o no está disponible. Consulta otra vez antes de cerrarlo.",
      );
    }
  }
  async function submit() {
    const chosen = proposal;
    if (
      !chosen ||
      !safe() ||
      chosen.snapshot !== row ||
      (chosen.mode === "auto" && !mayAutoAssign(row)) ||
      (chosen.mode === "manual" &&
        (riderLoading ||
          riderError ||
          chosen.rider === row.riderId ||
          !riders.some((r) => r.id === chosen.rider)))
    )
      return;
    lock.current = true;
    setBusy(true);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    let raw: string | null = null;
    try {
      task = captureBoundTask();
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      const key = Array.from(bytes, (b) =>
        b.toString(16).padStart(2, "0"),
      ).join("");
      const intent: AssignmentIntent = {
        version: 1,
        owner,
        order: row.id,
        key,
        mode: chosen.mode,
        rider: chosen.rider,
      };
      cancellationGuard.assertAllowed(row.id);
      assignmentGuard.assertAllowed(row.id);
      task.assertCurrent();
      raw = saveAssignmentIntent(intent);
      update({ raw, intent, invalid: false });
      task.assertCurrent();
      if (chosen.mode === "manual") {
        const result = await orderService.assignRider(row.id, chosen.rider!);
        task.assertCurrent();
        const value = checkedOperatorOrder(result, row.id);
        if (
          value.status !== "ASIGNADO" ||
          value.riderId !== chosen.rider ||
          value.priceOrder.delivery?.status !== "INICIADA"
        )
          throw Error("Confirmación no verificable");
        if (!current(task)) return;
        clearAssignmentIntent(owner, row.id, raw);
        task.assertCurrent();
        read.accept(value);
        inspect();
      } else {
        const result = await orderService.assignRiderAuto(row.id);
        task.assertCurrent();
        const value = await read.load();
        task.assertCurrent();
        if (
          !value ||
          value.status !== "ASIGNADO" ||
          value.riderId !== result.assigned_rider.id ||
          value.priceOrder.delivery?.status !== "INICIADA"
        )
          throw Error("Consulta de confirmación pendiente");
        if (!current(task)) return;
        clearAssignmentIntent(owner, row.id, raw);
        inspect();
      }
      if (current(task))
        toast.success("Asignación confirmada por el servidor.");
    } catch (error) {
      if (alive.current && generation === getCredentialGeneration() && (!task || task.isCurrent())) {
        inspect();
        if (orderAccessDenied(error)) {
          read.deny();
          return;
        }
        setError(
          raw
            ? "No se pudo confirmar el resultado del envío. La orden puede haberse asignado. Consulta el estado actual; no repitas la solicitud."
            : "No se pudo conservar el recordatorio. No se ha enviado la asignación.",
        );
      }
    } finally {
      lock.current = false;
      if (alive.current && generation === getCredentialGeneration()) {
        setProposal(null);
        setBusy(false);
      }
    }
  }
  return (
    <section
      className={`${operationStyles.panel} min-w-0 space-y-4 border-violet-200 bg-gradient-to-br from-violet-50 via-white to-blue-50 p-5`}
      aria-label="Gestión verificada de asignación"
    >
      <SectionHeading
        icon={UserCheck}
        title="Gestión de Repartidor"
        tone="violet"
        description="Confirmación explícita y resultado comprobado del servidor."
      />
      {checking ? (
        <p role="status">Comprobando envíos pendientes…</p>
      ) : cancellationBlocked ? (
        <div role="region" aria-label="Cancelación pendiente antes de asignar" className="space-y-3 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p className="font-semibold text-amber-950">Revisa la cancelación antes de asignar.</p>
          <p className="text-sm text-amber-900">No se pudo descartar un recordatorio de cancelación de esta cuenta. Vuelve al catálogo para consultar y revisar ese envío; no se enviará una asignación.</p>
          <Button variant="outline" className="h-auto min-h-10 whitespace-normal" onClick={inspect}>Verificar recordatorios</Button>
        </div>
      ) : assignmentGuard.blocked && !pending.invalid && pending.raw === null ? (
        <div role="region" aria-label="Almacenamiento de asignación por revisar" className="space-y-3 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p className="text-sm text-amber-950">{assignmentGuard.error ?? "No se pudo verificar el almacenamiento. Los nuevos envíos están bloqueados."}</p>
          <Button variant="outline" onClick={inspect}>Verificar recordatorios</Button>
        </div>
      ) : blocked ? (
        <div
          role="region"
          aria-label="Asignación pendiente de revisión"
          className="space-y-3 rounded-xl border border-amber-200 bg-amber-50 p-4"
        >
          <p className="font-semibold text-amber-950">
            Revisa el resultado antes de enviar otra asignación.
          </p>
          <p className="text-sm text-amber-900">
            {pending.invalid
              ? "El recordatorio local no se puede verificar."
              : pending.intent?.mode === "auto"
                ? "Hay una solicitud automática pendiente de revisión."
                : "Hay una solicitud manual pendiente de revisión."}{" "}
            La lectura muestra el estado actual; no prueba quién realizó la
            última asignación.
          </p>
          {pending.intent?.rider && (
            <p className="break-all text-xs text-amber-950">
              Repartidor solicitado: {pending.intent.rider}
            </p>
          )}
          <div className="flex flex-wrap gap-3">
            <Button
              className="h-auto min-h-10 whitespace-normal"
              disabled={busy || read.loading}
              onClick={() => void query()}
            >
              Consultar asignación actual
            </Button>
            <Button
              variant="outline"
              className="h-auto min-h-10 whitespace-normal"
              disabled={!reviewed || busy || !!read.error || read.loading}
              onClick={() => setClosing(true)}
            >
              Cerrar recordatorio tras revisar
            </Button>
          </div>
        </div>
      ) : (
        <>
          {read.error && (
            <p className="text-sm text-amber-900">
              Consulta de nuevo la orden antes de asignar.
            </p>
          )}
          {!mayAssign(row) && (
            <p className="text-sm text-slate-600">
              La asignación no está habilitada para el estado y la entrega
              consultados. Esto no significa que la orden haya terminado.
            </p>
          )}
          {riderLoading ? (
            <p role="status">Consultando repartidores activos…</p>
          ) : riderError ? (
            <div className="space-y-2">
              <p className="text-sm text-amber-900">
                El catálogo de repartidores no está disponible. La orden y sus
                precios se conservan.
              </p>
              <Button variant="outline" onClick={() => void loadRiders()}>
                Reintentar repartidores
              </Button>
            </div>
          ) : (
            <label className="block space-y-2 text-sm font-semibold">
              Seleccionar Repartidor
              <select
                className={operationStyles.field}
                value={selected}
                disabled={!safe() || busy}
                onChange={(e) => setSelected(e.target.value)}
              >
                <option value="">
                  {riders.length
                    ? "Selecciona un repartidor activo"
                    : "No hay repartidores activos en la consulta"}
                </option>
                {riders.map((r) => (
                  <option key={r.id} value={r.id}>
                    {[r.first_name, r.last_name].filter(Boolean).join(" ") ||
                      r.id}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div className="flex flex-wrap gap-3">
            <Button
              variant="outline"
              disabled={busy || riderLoading}
              onClick={() => void loadRiders()}
            >
              Actualizar repartidores
            </Button>
            <Button
              className="h-auto min-h-10 whitespace-normal"
              disabled={
                !safe() ||
                busy ||
                riderLoading ||
                riderError ||
                !selected ||
                !riders.some((r) => r.id === selected) ||
                selected === row.riderId
              }
              onClick={() =>
                setProposal({ mode: "manual", snapshot: row, rider: selected })
              }
            >
              {row.riderId ? "Revisar reasignación" : "Revisar asignación"}
            </Button>
            {mayAutoAssign(row) && (
              <Button
                variant="outline"
                className="h-auto min-h-10 whitespace-normal"
                disabled={!safe() || busy}
                onClick={() =>
                  setProposal({ mode: "auto", snapshot: row, rider: null })
                }
              >
                <Wand2 aria-hidden="true" className="mr-2 h-4 w-4" />
                Revisar asignación automática
              </Button>
            )}
          </div>
        </>
      )}
      <Dialog
        open={!!proposal}
        onOpenChange={(open) => {
          if (!open && !busy) setProposal(null);
        }}
      >
        <DialogContent className="max-h-[90dvh] w-[calc(100vw-2rem)] overflow-y-auto sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Confirmar asignación</DialogTitle>
            <DialogDescription className="break-words">
              {proposal?.mode === "auto"
                ? "El servidor buscará un repartidor elegible cercano. No se garantiza un candidato ni una distancia antes de consultar."
                : `Asignar esta orden al repartidor ${riders.find((r) => r.id === proposal?.rider)?.first_name || proposal?.rider || "seleccionado"}. Revisa la cuenta y el destino antes de confirmar.`}
            </DialogDescription>
          </DialogHeader>
          <dl className="space-y-3 rounded-xl border border-blue-100 bg-blue-50/50 p-4 text-sm">
            <div>
              <dt className="text-xs text-slate-500">Orden</dt>
              <dd className="break-words font-semibold">
                {row.reference || row.id}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Cliente</dt>
              <dd className="break-words">{row.customer || "No informado"}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Destino registrado</dt>
              <dd className="break-words">
                {row.destination || "No informado"}
              </dd>
            </div>
            {proposal?.mode === "manual" && (
              <div>
                <dt className="text-xs text-slate-500">
                  ID del repartidor seleccionado
                </dt>
                <dd className="break-all font-mono">{proposal.rider}</dd>
              </div>
            )}
          </dl>
          <DialogFooter className="gap-2">
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => setProposal(null)}
            >
              Volver
            </Button>
            <Button
              disabled={
                busy ||
                !safe() ||
                proposal?.snapshot !== row ||
                (proposal?.mode === "manual" &&
                  (riderLoading ||
                    riderError ||
                    !riders.some((r) => r.id === proposal.rider)))
              }
              onClick={() => void submit()}
            >
              {busy ? "Comprobando envío…" : "Confirmar asignación"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog
        open={closing}
        onOpenChange={(open) => {
          if (!busy) setClosing(open);
        }}
      >
        <DialogContent className="w-[calc(100vw-2rem)] sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Cerrar recordatorio de asignación</DialogTitle>
            <DialogDescription>
              Confirma que revisaste el estado consultado y cualquier historial
              necesario. Este cierre es local: no asigna, revierte ni reenvía la
              orden. No demuestra que la solicitud anterior falló y no cancela una petición ya iniciada; todavía podría completarse.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setClosing(false)}>
              Volver
            </Button>
            <Button
              disabled={busy || !reviewed || !!read.error}
              onClick={() => void closeReminder()}
            >
              Ya revisé; cerrar recordatorio
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <DeliveryReadDialog
        title="Revisa la asignación"
        message={error}
        close={() => setError(null)}
      />
    </section>
  );
}
