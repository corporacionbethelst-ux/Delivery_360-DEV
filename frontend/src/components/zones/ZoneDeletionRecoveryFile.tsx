"use client";
import { useEffect, useRef, useState } from "react";
import { FileUp, Loader2 } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { capturePrivateTask } from "@/lib/private-task";
import { importZoneDeletionRecovery } from "@/lib/zone-deletion-journal";
import { toast } from "@/lib/feedback";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog";

export function ZoneDeletionRecoveryFile({ disabled = false }: { disabled?: boolean }) {
  const { user, isAuthenticated } = useAuthStore();
  const identity = JSON.stringify([user?.id, user?.role, isAuthenticated]);
  const latest = useRef(identity), owner = useRef(identity), alive = useRef(false);
  latest.current = identity;
  const blocked = useRef(disabled); blocked.current = disabled;
  const sequence = useRef(0), lock = useRef(false), input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false), [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const permitted = isAuthenticated && !!user && ["GERENTE", "SUPERADMIN"].includes(user.role);
  useEffect(() => { alive.current = true; return () => { alive.current = false; sequence.current++; }; }, []);
  useEffect(() => {
    sequence.current++; lock.current = false; setPending(false); setError(null); setOpen(false);
    if (input.current) input.current.value = "";
  }, [identity]);
  const changeOpen = (value: boolean) => {
    sequence.current++; lock.current = false; setPending(false); setError(null);
    if (input.current) input.current.value = "";
    owner.current = identity; setOpen(value);
  };
  const load = async (file?: File) => {
    if (!file || !permitted || disabled || lock.current) return;
    setError(null);
    if (!file.size || file.size > 1024) {
      setError("El archivo debe ser un registro de recuperación de hasta 1 KB.");
      if (input.current) input.current.value = "";
      return;
    }
    const actor = identity, actorId = user!.id, job = ++sequence.current;
    const current = () => alive.current && latest.current === actor && sequence.current === job;
    lock.current = true; setPending(true);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      const raw = await file.text();
      task.assertCurrent();
      if (!current()) return;
      if (blocked.current) throw new Error("La pantalla tiene una operación en curso");
      importZoneDeletionRecovery(raw, actorId);
      changeOpen(false);
      toast.success("Solicitud recuperada. Consulta el comprobante para confirmar el resultado.");
    } catch {
      if (!current() || (task && !task.isCurrent())) return;
      setError("No se pudo recuperar el archivo para esta cuenta. Comprueba su formato y conserva cualquier solicitud pendiente; no se reemplaza ni reenvía.");
    } finally {
      if (current()) { lock.current = false; setPending(false); if (input.current) input.current.value = ""; }
    }
  };
  if (!permitted) return null;
  return <>
    <Button variant="outline" disabled={disabled} onClick={() => changeOpen(true)} className="border-violet-200 bg-white text-violet-900 hover:bg-violet-50">
      <FileUp aria-hidden="true" className="mr-2 h-4 w-4" />Recuperar solicitud desde archivo
    </Button>
    <Dialog open={open && owner.current === identity} onOpenChange={changeOpen}>
      <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-violet-200 sm:max-w-[520px]">
        <DialogHeader className="shrink-0">
          <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-100 to-cyan-100 text-violet-800"><FileUp aria-hidden="true" /></div>
          <DialogTitle>Recuperar solicitud desde archivo</DialogTitle>
          <DialogDescription>Carga el archivo guardado con esta misma cuenta antes de cerrar la pestaña. Recuperar la solicitud no confirma ni repite su eliminación.</DialogDescription>
        </DialogHeader>
        <div className="min-h-0 space-y-4 overflow-y-auto py-1">
          <label htmlFor="zone-recovery-file" className="text-sm font-semibold text-slate-900">Archivo de recuperación</label>
          <input ref={input} id="zone-recovery-file" type="file" accept="application/json,.json" disabled={pending || disabled}
            onChange={event => void load(event.target.files?.[0])}
            className="block w-full min-w-0 rounded-xl border border-violet-200 bg-violet-50 p-3 text-xs text-violet-950 file:mr-2 file:rounded-lg file:border-0 file:bg-white file:p-2 file:text-violet-900" />
          <p className="rounded-xl border border-cyan-100 bg-cyan-50 p-3 text-sm text-cyan-950">El archivo conserva solo la identidad de la solicitud. Después de cargarlo podrás consultar el comprobante con tu cuenta; un resultado ausente mantiene el bloqueo.</p>
          {pending && <p role="status" className="flex items-center gap-2 text-sm text-violet-900"><Loader2 aria-hidden="true" className="h-4 w-4 animate-spin motion-reduce:animate-none" />Leyendo archivo…</p>}
          {error && <p role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">{error}</p>}
        </div>
        <DialogFooter className="shrink-0"><Button className="w-full" variant="outline" onClick={() => changeOpen(false)}>Cerrar recuperación</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  </>;
}
