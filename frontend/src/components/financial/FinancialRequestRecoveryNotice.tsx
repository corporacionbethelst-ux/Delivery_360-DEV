"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ShieldCheck, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog";
import { toast } from "@/lib/feedback";
import {
  financialReminderKey, financialReminderSnapshot, unknownFinancialReminder,
  reserveFinancialReminder, clearFinancialReminder,
  type FinancialRequestReminder, type FinancialDomain, type FinancialRequestReference,
} from "@/lib/financial-request-reminder";
import { recoverFinancialRequest, type FinancialRecovery } from "@/services/financial-request-recovery.service";

export function useFinancialRequestRecovery(options: {
  owner: string; order: string; domain: FinancialDomain; current: () => boolean;
  readContext: () => Promise<boolean>;
  recovered: (value: FinancialRecovery) => void;
  retired: () => void; denied: () => void;
}) {
  const { owner, order, domain, current } = options;
  const callbacks = useRef(options); callbacks.current = options;
  const [snapshot, setSnapshot] = useState(unknownFinancialReminder);
  const [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null);
  const [reviewed, setReviewed] = useState<{ raw: string; reference: FinancialRequestReference | null } | null>(null);
  const sequence = useRef(0), working = useRef(false);
  const refresh = useCallback(() => {
    if (!current()) return unknownFinancialReminder();
    const next = financialReminderSnapshot(owner, order, domain);
    setSnapshot(next);
    setReviewed(old => old?.raw === next.raw ? old : null);
    return next;
  }, [owner, order, domain, current]);
  useEffect(() => {
    refresh();
    const storage = (event: StorageEvent) => {
      if (event.key === null || event.key === financialReminderKey(owner, order, domain)) refresh();
    };
    const visibility = () => { if (document.visibilityState === "visible") refresh(); };
    window.addEventListener("focus", refresh); window.addEventListener("storage", storage);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      sequence.current++;
      window.removeEventListener("focus", refresh); window.removeEventListener("storage", storage);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [refresh, owner, order, domain]);
  const reserve = (intent: FinancialRequestReminder) => {
    if (!current() || working.current) throw Error("Revisa la sesión y la consulta pendiente.");
    if (intent.owner !== owner || intent.order !== order || intent.domain !== domain) throw Error("Referencia de otra cuenta u orden.");
    const raw = reserveFinancialReminder(intent);
    setSnapshot(financialReminderSnapshot(owner, order, domain)); setReviewed(null);
    return raw;
  };
  const acknowledge = (raw: string) => {
    if (!current() || working.current) throw Error("La sesión cambió; revisa el aviso.");
    clearFinancialReminder(owner, order, domain, raw); refresh(); setReviewed(null);
  };
  const inspect = async (mode: "original" | "context") => {
    if (!current() || working.current) return;
    const before = refresh();
    if (!before.ready || before.raw === null || (mode === "original" && !before.intent)) return;
    const raw = before.raw, ticket = ++sequence.current;
    const valid = () => current() && ticket === sequence.current &&
      financialReminderSnapshot(owner, order, domain).raw === raw;
    working.current = true; setBusy(true); setError(null); setReviewed(null);
    try {
      if (mode === "original") {
        const result = await recoverFinancialRequest(before.intent!);
        if (!valid()) return;
        callbacks.current.recovered(result);
        if (!valid()) return;
        setReviewed({ raw, reference: result.reference });
      } else {
        const success = await callbacks.current.readContext();
        if (!success || !valid()) return;
        setReviewed({ raw, reference: null });
      }
    } catch (problem) {
      if (!valid()) return;
      const status = (problem as { response?: { status?: number } })?.response?.status;
      if (status === 401 || status === 403) { callbacks.current.denied(); return; }
      setError(status === 404
        ? "No se encontró la solicitud para esta cuenta y orden. Esto no demuestra que el envío haya fallado; conserva el aviso y revisa el estado actual."
        : status === 401 || status === 403
          ? "Acceso no confirmado. Revalida la sesión y los permisos antes de consultar."
          : "No se pudo comprobar la referencia financiera. Conserva el aviso y vuelve a consultar; no se repitió la solicitud.");
    } finally {
      working.current = false;
      if (current() && ticket === sequence.current) setBusy(false);
    }
  };
  const retire = () => {
    if (!current() || working.current || !reviewed) return false;
    try {
      clearFinancialReminder(owner, order, domain, reviewed.raw);
      callbacks.current.retired(); refresh(); setReviewed(null);
      toast.info("Aviso local retirado tras la revisión. No confirma rechazo ni cancela solicitudes iniciadas.");
      return true;
    } catch {
      if (current()) { refresh(); setReviewed(null); setError("El aviso cambió o no pudo retirarse. Consulta otra vez antes de continuar."); }
      return false;
    }
  };
  const invalidate = () => {
    sequence.current++; working.current = false; setBusy(false); setReviewed(null); setError(null);
  };
  return { snapshot, busy, reviewed, error, refresh, reserve, acknowledge, inspect, retire, invalidate,
    current, closeError: () => { if (current()) setError(null); },
    blocked: !snapshot.ready || snapshot.raw !== null };
}

export function FinancialRequestRecoveryNotice({ recovery, domain, disabled = false }: {
  recovery: ReturnType<typeof useFinancialRequestRecovery>;
  domain: FinancialDomain; disabled?: boolean;
}) {
  const [confirm, setConfirm] = useState(false);
  const name = domain === "collections" ? "cobro" : "devolución";
  useEffect(() => { if (!recovery.reviewed) setConfirm(false); }, [recovery.reviewed]);
  if (recovery.snapshot.ready && recovery.snapshot.raw === null) return null;
  return <section aria-label={"Recuperación de " + name} className="min-w-0 space-y-3 rounded-xl border border-amber-300 bg-gradient-to-br from-amber-50 via-white to-cyan-50 p-4">
    <div className="flex items-start gap-2"><ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" aria-hidden="true"/><h3 className="font-semibold text-amber-950">Revisa la solicitud anterior de {name}</h3></div>
    <p className="text-sm text-slate-700">{!recovery.snapshot.ready ? "No se pudo leer la memoria de esta pestaña. Verifica el aviso antes de enviar." : recovery.snapshot.invalid ? "El aviso no se puede interpretar. Su contenido permanece oculto y no se elimina al recargar." : "Se conservó una referencia local, sin importes, notas ni datos bancarios. Las acciones nuevas quedan pendientes de revisión; aquí solo se consultan datos."}</p>
    <p className="text-xs text-slate-600">Buscar la referencia consulta la cuenta, orden y clave originales; luego lee el comprobante vigente. Un 404 o retirar este aviso no demuestra un rechazo ni cancela el envío anterior. El listado reciente puede estar limitado.</p>
    {recovery.reviewed && <p role="status" className="rounded-lg bg-cyan-50 p-3 text-sm text-cyan-950">{recovery.reviewed.reference ? "Referencia original localizada. El comprobante mostrado es una lectura vigente separada y puede incluir decisiones posteriores." : "Estado actual consultado. Esto no acredita el resultado del envío anterior; contrasta los comprobantes e historial antes de retirar el aviso."}</p>}
    {recovery.reviewed?.reference && <p className="break-all font-mono text-xs text-slate-600">Registro original: {recovery.reviewed.reference.record_id}{recovery.reviewed.reference.revision !== null ? " · evento " + recovery.reviewed.reference.revision + " · " + recovery.reviewed.reference.action : ""}</p>}
    <div className="flex min-w-0 flex-col gap-2 sm:flex-row sm:flex-wrap">
      <Button type="button" variant="outline" className="h-auto min-h-11 whitespace-normal" disabled={disabled || recovery.busy || !recovery.snapshot.intent} onClick={() => void recovery.inspect("original")}>Consultar solicitud original de {name}</Button>
      <Button type="button" variant="outline" className="h-auto min-h-11 whitespace-normal" disabled={disabled || recovery.busy || !recovery.snapshot.ready || recovery.snapshot.raw === null} onClick={() => void recovery.inspect("context")}>Consultar estado actual de {name}</Button>
      <Button type="button" variant="outline" className="h-auto min-h-11 whitespace-normal" disabled={disabled || recovery.busy} onClick={() => recovery.refresh()}><RefreshCw className="mr-2 h-4 w-4 shrink-0" aria-hidden="true"/>Verificar aviso de {name}</Button>
      <Button type="button" variant="outline" className="h-auto min-h-11 whitespace-normal" disabled={disabled || recovery.busy || !recovery.reviewed} onClick={() => { if (recovery.current()) setConfirm(true); }}>Revisar retiro del aviso de {name}</Button>
    </div>
    {recovery.error && <Dialog open onOpenChange={open => { if (!open) recovery.closeError(); }}><DialogContent className="z-[1000000000] max-h-[90dvh] overflow-y-auto"><DialogHeader><DialogTitle>Revisa la recuperación de {name}</DialogTitle><DialogDescription>{recovery.error}</DialogDescription></DialogHeader><DialogFooter><Button type="button" onClick={recovery.closeError}>Cerrar</Button></DialogFooter></DialogContent></Dialog>}
    {confirm && <Dialog open onOpenChange={open => { if (!open) setConfirm(false); }}><DialogContent className="z-[1000000000] max-h-[90dvh] overflow-y-auto"><DialogHeader><DialogTitle>Retirar aviso de {name}</DialogTitle><DialogDescription>Retira únicamente la referencia de esta pestaña. No cancela solicitudes iniciadas, no confirma rechazo ni verifica un pago. Comprueba el estado y los comprobantes con el responsable antes de preparar otra acción.</DialogDescription></DialogHeader><DialogFooter className="gap-2"><Button type="button" variant="outline" onClick={() => setConfirm(false)}>Conservar aviso</Button><Button type="button" className="h-auto min-h-11 whitespace-normal" disabled={disabled || recovery.busy || !recovery.reviewed} onClick={() => { if (!disabled && recovery.retire()) setConfirm(false); }}>He revisado; retirar aviso local</Button></DialogFooter></DialogContent></Dialog>}
  </section>;
}
