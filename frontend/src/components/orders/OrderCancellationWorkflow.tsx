"use client";
import { useEffect, useRef, useState } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { capturePrivateTask } from "@/lib/private-task";
import { getCredentialGeneration } from "@/lib/auth-session";
import { isCancellationReasonValid } from "@/lib/delivery-status";
import { assertNoAssignmentIntent } from "@/lib/manager-order-assignment";
import { beginCancellationReminder, clearCancellationReminder, readCancellationReminder } from "@/lib/order-cancellation-reminder";
import { catalogHttpStatus } from "@/lib/manager-order-catalog";
import { toast } from "@/lib/feedback";
import { orderService, type Order } from "@/services/order.service";
import type { useOrderCancellationGuard } from "@/hooks/useOrderCancellationGuard";

export interface CancellationProposal { id: string; externalId: string; }
type Guard = ReturnType<typeof useOrderCancellationGuard>;
interface Props {
  owner: string | null | undefined;
  canCancel: boolean;
  proposal: CancellationProposal | null;
  guard: Guard;
  onClose: () => void;
  onBusy: (value: boolean) => void;
  onRefresh: () => Promise<unknown>;
  onDenied: (error: unknown) => void;
}
const denied = (error: unknown) => {
  const e = error as { status?: number; response?: { status?: number } } | null;
  return [401, 403].includes(e?.response?.status ?? e?.status ?? 0);
};

export function OrderCancellationWorkflow(props: Props) {
  const { owner, canCancel, proposal, guard } = props;
  const callbacks = useRef(props); callbacks.current = props;
  const alive = useRef(false), busy = useRef(false), sequence = useRef(0);
  const [generation] = useState(() => getCredentialGeneration());
  const [selected, setSelected] = useState<string | null>(null);
  const [storageNotice, setStorageNotice] = useState(false);
  const [reason, setReason] = useState("");
  const [phase, setPhase] = useState<"idle" | "saving" | "reading">("idle");
  const [notice, setNotice] = useState<string | null>(null);
  const [uncertain, setUncertain] = useState(false);
  const [retiring, setRetiring] = useState(false);
  const [review, setReview] = useState<{ order: Order; raw: string | null } | null>(null);
  const target = canCancel ? proposal ?? (selected ? { id: selected, externalId: selected } : null) : null;
  const targetRef = useRef(target); targetRef.current = target;
  const entry = target ? guard.entries.find(item => item.orderId === target.id) : undefined;
  const pending = !!entry || uncertain || !!selected || guard.blocked;

  useEffect(() => {
    const requests = sequence;
    alive.current = true;
    return () => { alive.current = false; requests.current++; busy.current = false; callbacks.current.onBusy(false); };
  }, []);
  useEffect(() => {
    setReason(""); setNotice(null); setUncertain(false); setRetiring(false); setReview(null);
  }, [target?.id]);

  function task() {
    if (!owner || !canCancel || !alive.current || generation !== getCredentialGeneration()) return null;
    try {
      const captured = capturePrivateTask();
      return captured.generation === generation && captured.isCurrent() ? captured : null;
    } catch { return null; }
  }
  function close() {
    setSelected(null); setStorageNotice(false); setReview(null); setRetiring(false);
    callbacks.current.onClose();
  }
  function openReminder(id: string) {
    if (!busy.current && task()) { callbacks.current.onClose(); setSelected(id); setStorageNotice(false); }
  }
  function retryStorage() {
    const state = callbacks.current.guard.refresh();
    setStorageNotice(!!state.error);
    if (!state.error && state.ready) toast.info("Se comprobó el almacenamiento de esta pestaña.");
  }

  async function confirmCancellation() {
    const order = targetRef.current, captured = task();
    if (!order || !captured || busy.current || pending || !isCancellationReasonValid(reason)) return;
    const ticket = ++sequence.current;
    const current = () => alive.current && sequence.current === ticket && captured.isCurrent() && generation === getCredentialGeneration();
    busy.current = true; setPhase("saving"); callbacks.current.onBusy(true); setNotice(null); setReview(null);
    let raw: string;
    try {
      callbacks.current.guard.assertAllowed(order.id);
      assertNoAssignmentIntent(owner, order.id);
      captured.assertCurrent();
      raw = beginCancellationReminder(owner!, order.id);
      setUncertain(true); callbacks.current.guard.refresh();
    } catch {
      if (current()) {
        setUncertain(true); setNotice("No se inició una nueva cancelación: no se pudo conservar el recordatorio o ya existe uno. Consulta el estado actual antes de continuar.");
        callbacks.current.guard.refresh(); busy.current = false; setPhase("idle"); callbacks.current.onBusy(false);
      }
      return;
    }
    try {
      captured.assertCurrent(); if (!current()) return;
      await orderService.cancel(order.id, reason.trim());
      captured.assertCurrent(); if (!current()) return;
      let cleared = true;
      try { clearCancellationReminder(owner!, order.id, raw); }
      catch { cleared = false; }
      callbacks.current.guard.refresh();
      if (cleared) {
        if (targetRef.current?.id === order.id) close();
        toast.success("El servidor confirmó la cancelación solicitada.");
      } else if (targetRef.current?.id === order.id) {
        setNotice("El servidor confirmó la cancelación, pero no se pudo retirar el recordatorio local. Consulta la versión actual antes de continuar.");
      }
      await callbacks.current.onRefresh();
    } catch (error) {
      if (!current()) return;
      if (denied(error)) { callbacks.current.onDenied(error); return; }
      callbacks.current.guard.refresh();
      if (targetRef.current?.id === order.id) setNotice("No se pudo confirmar el resultado. No se repetirá la cancelación automáticamente. Consulta la versión actual; el recordatorio no demuestra que el servidor rechazara la solicitud.");
    } finally {
      if (current()) { busy.current = false; setPhase("idle"); callbacks.current.onBusy(false); }
    }
  }

  async function consult() {
    const order = targetRef.current, captured = task();
    if (!order || !captured || busy.current) return;
    const ticket = ++sequence.current;
    const current = () => alive.current && sequence.current === ticket && captured.isCurrent() && generation === getCredentialGeneration();
    busy.current = true; setPhase("reading"); callbacks.current.onBusy(true);
    setReview(null); setRetiring(false); setNotice(null);
    try {
      const raw = readCancellationReminder(owner!, order.id)?.raw ?? null;
      captured.assertCurrent(); if (!current()) return;
      const result = await orderService.getById(order.id);
      captured.assertCurrent(); if (!current() || targetRef.current?.id !== order.id) return;
      if ((readCancellationReminder(owner!, order.id)?.raw ?? null) !== raw) {
        setNotice("El recordatorio cambió durante la consulta. Consulta de nuevo antes de retirarlo.");
        callbacks.current.guard.refresh(); return;
      }
      setReview({ order: result, raw });
    } catch (error) {
      if (!current()) return;
      if (denied(error)) { callbacks.current.onDenied(error); return; }
      if (targetRef.current?.id === order.id) setNotice("No se pudo verificar la consulta." + catalogHttpStatus(error) + " No se retiró el recordatorio ni se envió otra cancelación.");
    } finally {
      if (current()) { busy.current = false; setPhase("idle"); callbacks.current.onBusy(false); }
    }
  }
  async function retire() {
    const order = targetRef.current, captured = task(), snapshot = review;
    if (!order || !captured || !snapshot || snapshot.order.id !== order.id || busy.current) return;
    try {
      clearCancellationReminder(owner!, order.id, snapshot.raw);
      captured.assertCurrent();
      callbacks.current.guard.refresh(); setUncertain(false); close();
      toast.info("Se retiró el recordatorio de esta pestaña tras la revisión.");
      await callbacks.current.onRefresh();
    } catch {
      if (!captured.isCurrent() || !alive.current || generation !== getCredentialGeneration()) return;
      setReview(null); setRetiring(false);
      setNotice("No se pudo retirar el recordatorio o cambió desde la consulta. Consulta otra vez; no se envió ninguna cancelación.");
      callbacks.current.guard.refresh();
    }
  }

  const reasonRead = review?.order.cancellation_reason;
  const reasonLabel = typeof reasonRead === "string" && reasonRead.length <= 2000 ? reasonRead : "No informado";
  return <>
    {(!guard.ready || guard.error || guard.entries.length > 0) && <section aria-label="Cancelaciones por revisar" className="mb-5 min-w-0 rounded-2xl border border-amber-200 bg-gradient-to-br from-amber-50 via-white to-orange-50 p-4 shadow-sm">
      <h2 className="flex items-center gap-2 font-semibold text-amber-950"><AlertTriangle aria-hidden="true" className="h-5 w-5 shrink-0"/>Cancelaciones por revisar</h2>
      <p role="status" className="mt-2 text-sm text-amber-950">{guard.error ?? (!guard.ready ? "Verificando los recordatorios de esta cuenta…" : canCancel ? "Estas órdenes tienen nuevos comandos bloqueados hasta consultar y retirar explícitamente su recordatorio." : "Hay recordatorios de cancelación que requieren revisión de Gerencia.")}</p>
      <p className="mt-2 text-xs text-slate-600">El recordatorio pertenece a esta cuenta y pestaña. No acredita el resultado del servidor ni cancela una solicitud que ya se haya iniciado.</p>
      {guard.error && <Button type="button" variant="outline" className="mt-3" onClick={retryStorage} disabled={phase !== "idle"}>Reintentar almacenamiento</Button>}
      {canCancel && guard.entries.length > 0 && <ul className="mt-3 space-y-2">{guard.entries.map(item => <li key={item.orderId} className="flex min-w-0 flex-col gap-2 rounded-xl border border-amber-100 bg-white/80 p-3 sm:flex-row sm:items-center sm:justify-between"><span className="min-w-0 break-all text-sm text-slate-700">Orden {item.orderId}{!item.valid && <span className="block text-xs text-amber-800">Recordatorio no verificable; se conserva para revisión.</span>}</span><Button type="button" variant="outline" className="shrink-0" disabled={phase !== "idle"} onClick={() => openReminder(item.orderId)}>Consultar orden</Button></li>)}</ul>}
    </section>}

    <Dialog open={!!target || storageNotice} onOpenChange={open => { if (!open) close(); }}>
      <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl sm:max-w-xl">
        <DialogHeader className="min-w-0">
          <DialogTitle className="break-words pr-6">{!target ? "Almacenamiento por revisar" : retiring ? "Retirar recordatorio de cancelación" : pending ? "Cancelación por revisar" : `¿Cancelar Orden #${target.externalId}?`}</DialogTitle>
          <DialogDescription>{!target ? "No se pudo verificar el almacenamiento de esta pestaña. Los cambios permanecen bloqueados mientras no pueda comprobarse." : retiring ? "Retirar este aviso solo modifica esta pestaña. No cancela una solicitud previa, no prueba que fallara y no atribuye la versión consultada a tu intento. Si aquella solicitud seguía en curso, todavía puede completarse." : pending ? "Consulta la versión actual de la orden. No se enviará otra cancelación y el motivo del borrador no se guarda al recargar." : "Esta acción cambiará el estado a CANCELADO. Revisa la orden y el motivo antes de confirmar."}</DialogDescription>
        </DialogHeader>
        {notice && <p role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">{notice}</p>}
        {target && !retiring && <>
          {!pending && <div className="space-y-2"><Label htmlFor="catalog-cancel-reason">Motivo obligatorio (8 a 500 caracteres)</Label><Textarea id="catalog-cancel-reason" value={reason} onChange={event => setReason(event.target.value)} placeholder="..." rows={4} disabled={phase !== "idle"}/></div>}
          {pending && reason && <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm"><p className="font-medium">Borrador del motivo conservado en esta sesión</p><p className="mt-1 whitespace-pre-wrap break-words">{reason}</p></div>}
          {review && <section aria-label="Versión de cancelación consultada" className="min-w-0 rounded-xl border border-sky-200 bg-gradient-to-br from-sky-50 to-indigo-50 p-4 text-sm">
            <p className="break-all">Orden: {review.order.external_id || review.order.id}</p><p className="mt-2 font-semibold">Estado consultado: {review.order.status}</p>
            {review.order.status === "CANCELADO" && <p className="mt-2 whitespace-pre-wrap break-words">Motivo registrado: {reasonLabel}</p>}
            <p className="mt-2 text-xs text-slate-600">Esta lectura no es el comprobante de la solicitud incierta.</p>
          </section>}
        </>}
        <DialogFooter className="gap-2 sm:flex-wrap sm:space-x-0">
          <Button type="button" variant="outline" onClick={retiring ? () => setRetiring(false) : close}>{retiring ? "Conservar recordatorio" : "Volver"}</Button>
          {!target ? <Button type="button" onClick={retryStorage}>Reintentar almacenamiento</Button> : retiring ? <Button type="button" disabled={phase !== "idle" || !review} onClick={() => void retire()}>Ya revisé; retirar recordatorio</Button> : pending ? <>
            <Button type="button" variant="outline" disabled={phase !== "idle"} onClick={() => void consult()}><RefreshCw aria-hidden="true" className="mr-2 h-4 w-4"/>{phase === "reading" ? "Consultando…" : "Consultar estado actual"}</Button>
            <Button type="button" disabled={!review || phase !== "idle"} onClick={() => setRetiring(true)}>Retirar recordatorio tras revisar</Button>
          </> : <Button type="button" variant="destructive" onClick={() => void confirmCancellation()} disabled={phase !== "idle" || !isCancellationReasonValid(reason)}>{phase === "saving" ? "Cancelando..." : "Confirmar"}</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </>;
}
