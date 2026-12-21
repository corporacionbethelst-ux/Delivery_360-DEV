"use client";
import { useEffect, useRef, useState } from "react";
import { HardDrive, Loader2 } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { capturePrivateTask } from "@/lib/private-task";
import { onCredentialsChanged } from "@/lib/auth-session";
import { importZoneDeletionRecovery, serializeZoneDeletionRecovery, type PendingZoneDeletion } from "@/lib/zone-deletion-journal";
import { loadZoneRecoveryCopy, saveZoneRecoveryCopy, removeVerifiedZoneRecoveryCopy } from "@/lib/zone-recovery-vault";
import { readZoneDeletionReceipt } from "@/lib/zone-deletion-receipt";
import { zoneService } from "@/services/zone.service";
import { toast } from "@/lib/feedback";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog";

/** Explicit browser copy, separate from the tab journal and business mutations. */
export function ZoneRecoveryVault({ pending, disabled = false }: {
  pending?: PendingZoneDeletion; disabled?: boolean;
}) {
  const { user, isAuthenticated } = useAuthStore();
  const identity = JSON.stringify([user?.id, user?.role, isAuthenticated, pending]);
  const latest = useRef(identity), owner = useRef(identity), alive = useRef(false);
  latest.current = identity;
  const blocked = useRef(disabled); blocked.current = disabled;
  const sequence = useRef(0), lock = useRef(false);
  const [open, setOpen] = useState(false), [busy, setBusy] = useState(false);
  const [copy, setCopy] = useState<PendingZoneDeletion | null>(null);
  const [verified, setVerified] = useState<ReturnType<typeof readZoneDeletionReceipt> | null>(null);
  const [notice, setNotice] = useState<string | null>(null), [error, setError] = useState<string | null>(null);
  const permitted = isAuthenticated && !!user && ["GERENTE", "SUPERADMIN"].includes(user.role) &&
    (!pending || pending.actorId.toLowerCase() === user.id.toLowerCase());
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => onCredentialsChanged(() => {
    sequence.current++; lock.current = false; setBusy(false); setOpen(false);
    setCopy(null); setVerified(null); setNotice(null); setError(null);
  }), []);
  useEffect(() => {
    sequence.current++; lock.current = false; setBusy(false); setOpen(false);
    setCopy(null); setVerified(null); setNotice(null); setError(null);
  }, [identity]);
  const changeOpen = (value: boolean) => {
    sequence.current++; lock.current = false; setBusy(false); setError(null); setNotice(null);
    setCopy(null); setVerified(null); owner.current = identity; setOpen(value);
  };
  const run = async (action: (guard: () => void) => Promise<void>) => {
    if (!permitted || disabled || lock.current || !open || owner.current !== identity) return;
    const actor = identity, job = ++sequence.current;
    const current = () => alive.current && latest.current === actor && sequence.current === job;
    lock.current = true; setBusy(true); setError(null); setNotice(null);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      const guard = () => { task!.assertCurrent(); if (!current() || blocked.current) throw new Error("Acción retirada"); };
      guard(); await action(guard);
    } catch (failure: unknown) {
      if (!current() || (task && !task.isCurrent())) return;
      setVerified(null);
      if (failure && typeof failure === "object" && "status" in failure && [401, 403].includes(Number(failure.status))) setCopy(null);
      setError("No se pudo completar la acción. Conserva la clave o el archivo; la copia existente no se reemplaza y la eliminación no se reenvía.");
    } finally { if (current()) { lock.current = false; setBusy(false); } }
  };
  const save = () => run(async guard => {
    if (!pending) return;
    await saveZoneRecoveryCopy({ ...pending, actorId: user!.id }, guard); guard();
    setNotice("Copia conservada en este navegador para esta cuenta. No confirma la eliminación.");
    toast.success("Copia local conservada. Guarda también el archivo si necesitas trasladarla.");
  });
  const load = () => run(async guard => {
    const value = await loadZoneRecoveryCopy(user!.id, guard); guard(); setCopy(value); setVerified(null);
    setNotice(value ? "Copia leída. Recuperarla no confirma ni repite la eliminación." : "No hay una copia conservada para esta cuenta en este navegador.");
  });
  const recover = () => run(async guard => {
    if (!copy) return;
    const saved = await loadZoneRecoveryCopy(user!.id, guard); guard();
    if (!saved || serializeZoneDeletionRecovery(saved) !== serializeZoneDeletionRecovery(copy)) throw new Error("Copia modificada");
    importZoneDeletionRecovery(serializeZoneDeletionRecovery(saved), user!.id);
    changeOpen(false); toast.success("Solicitud recuperada. Consulta el comprobante para confirmar el resultado.");
  });
  const verify = () => run(async guard => {
    if (!copy) return;
    setVerified(null);
    const result = await zoneService.getDeletionReceipt(copy.requestKey, user!.id); guard();
    const receipt = readZoneDeletionReceipt(result, { actorId: user!.id, requestKey: copy.requestKey,
      zoneId: copy.zoneId, metadataRevision: copy.metadataRevision });
    setVerified(receipt); setNotice("El comprobante confirma esta eliminación. Puedes retirar únicamente su copia local.");
  });
  const remove = () => run(async guard => {
    if (!copy || !verified) return;
    await removeVerifiedZoneRecoveryCopy(copy, verified, guard); guard();
    setCopy(null); setVerified(null); setNotice("Copia local retirada. El comprobante del servidor y el registro de la pestaña se conservan.");
    toast.success("Copia local verificada retirada.");
  });
  if (!permitted) return null;
  return <>
    <Button variant="outline" disabled={disabled} onClick={() => changeOpen(true)}
      className={`${pending ? "w-full " : ""}h-auto min-h-10 whitespace-normal border-violet-200 bg-white text-violet-900 hover:bg-violet-50`}>
      <HardDrive aria-hidden="true" className="mr-2 h-4 w-4 shrink-0" />
      <span className="min-w-0">{pending ? "Conservar copia en este navegador" : "Recuperar copia de este navegador"}</span>
    </Button>
    <Dialog open={open && owner.current === identity} onOpenChange={changeOpen}>
      <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-violet-200 sm:max-w-[520px]">
        <DialogHeader className="shrink-0">
          <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-100 to-cyan-100 text-violet-800"><HardDrive aria-hidden="true" /></div>
          <DialogTitle>Copia local de solicitud pendiente</DialogTitle>
          <DialogDescription>Solo esta cuenta y este navegador. La copia sobrevive al cierre de la pestaña, pero el navegador puede borrarla. Conserva también el archivo externo.</DialogDescription>
        </DialogHeader>
        <div className="min-h-0 space-y-3 overflow-y-auto py-1">
          <p className="rounded-xl border border-cyan-100 bg-cyan-50 p-3 text-sm text-cyan-950">No es una copia de seguridad ni un comprobante. No guarda credenciales, nombres ni borradores; no consulta ni reenvía eliminaciones automáticamente.</p>
          {(pending || copy) && <div className="space-y-2 rounded-xl bg-violet-50 p-3 text-xs text-violet-950">
            <p className="break-all">Zona: {(pending || copy)!.zoneId}</p>
            <p className="break-all">Clave: {(pending || copy)!.requestKey}</p>
          </div>}
          {notice && <p role="status" className="rounded-xl border border-emerald-100 bg-emerald-50 p-3 text-sm text-emerald-950">{notice}</p>}
          {error && <p role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">{error}</p>}
          {busy && <p role="status" className="flex items-center gap-2 text-sm"><Loader2 aria-hidden="true" className="h-4 w-4 animate-spin motion-reduce:animate-none" />Procesando la copia…</p>}
        </div>
        <DialogFooter className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0">
          {pending ? <Button disabled={busy || disabled} onClick={() => void save()}>Conservar copia local</Button> : <>
            <Button disabled={busy || disabled} variant="outline" onClick={() => void load()}>Leer copia local</Button>
            {copy && <>
              <Button disabled={busy || disabled} onClick={() => void recover()}>Recuperar en esta pestaña</Button>
              <Button disabled={busy || disabled} variant="outline" onClick={() => void verify()}>Verificar comprobante de la copia</Button>
              {verified && <Button disabled={busy || disabled} variant="outline" onClick={() => void remove()}>Retirar copia local verificada</Button>}
            </>}
          </>}
          <Button variant="outline" onClick={() => changeOpen(false)}>Cerrar copia local</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </>;
}
