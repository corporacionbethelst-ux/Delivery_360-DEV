"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Download, FileUp } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { getCredentialGeneration, onCredentialsChanged } from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { readCreationReview } from "@/lib/order-creation-intent";
import { CREATION_LOOKUP_FILE_LIMIT, downloadCreationLookupFile, readCreationLookupFile } from "@/lib/order-creation-lookup-file";
import { toast } from "@/lib/feedback";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

function useFileAccess(owner: string) {
  const { user, isAuthenticated } = useAuthStore();
  const generation = useSyncExternalStore(onCredentialsChanged, getCredentialGeneration, () => 0);
  const identity = JSON.stringify([owner, user?.id, user?.role, isAuthenticated, generation]);
  const mounted = useRef({ owner, generation, role: user?.role });
  const permitted = isAuthenticated && user?.id === owner && !!user &&
    mounted.current.owner === owner && mounted.current.generation === generation && mounted.current.role === user.role &&
    ["GERENTE", "SUPERADMIN", "OPERADOR"].includes(user.role);
  const current = () => {
    const state = useAuthStore.getState();
    return permitted && state.isAuthenticated && state.user?.id === owner &&
      state.user.role === user?.role && generation === getCredentialGeneration();
  };
  return { identity, permitted, current };
}

/** Export only the exact v2 reminder still present when the user clicks. */
export function OrderCreationLookupFileExport({ owner, requestKey, expectedRaw }: {
  owner: string; requestKey: string; expectedRaw: string | null;
}) {
  const access = useFileAccess(owner);
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [access.identity, expectedRaw, requestKey]);
  const save = () => {
    setFailed(false);
    try {
      if (!access.current()) throw Error();
      const task = capturePrivateTask(); const review = readCreationReview(owner);
      if (!expectedRaw || review.raw !== expectedRaw || review.intent?.version !== 2 ||
        review.intent.request_key !== requestKey) throw Error();
      task.assertCurrent(); if (!access.current()) throw Error();
      downloadCreationLookupFile(owner, requestKey);
      toast.success("Archivo de clave preparado. No confirma que la orden se haya creado.");
    } catch { setFailed(true); }
  };
  if (!access.permitted) return null;
  return <div className="space-y-2">
    <p className="text-xs leading-relaxed text-slate-600">Guarda solo cuenta y clave para una consulta posterior. No contiene la orden ni acredita su creación. Conserva el archivo de forma privada.</p>
    <Button type="button" variant="outline" onClick={save} className="h-auto min-h-11 w-full whitespace-normal border-blue-200 bg-white text-blue-900 hover:bg-blue-50">
      <Download aria-hidden="true" className="mr-2 h-4 w-4 shrink-0" />Guardar clave para consultar
    </Button>
    <Dialog open={failed} onOpenChange={setFailed}>
      <DialogContent className="w-[calc(100vw-2rem)] rounded-2xl border-amber-200 sm:max-w-md">
        <DialogHeader><DialogTitle>No se pudo guardar la clave</DialogTitle><DialogDescription>Revisa tu sesión, el recordatorio conservado o las descargas del navegador. No se cambió el recordatorio ni se envió otra orden.</DialogDescription></DialogHeader>
        <DialogFooter><Button type="button" onClick={() => setFailed(false)} className="w-full">Entendido</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  </div>;
}

/** File selection and applying a key are separate; neither queries the server. */
export function OrderCreationLookupFileInput({ owner, scope, disabled, onKey }: {
  owner: string; scope: string; disabled: boolean; onKey: (key: string) => boolean;
}) {
  const access = useFileAccess(owner), context = JSON.stringify([access.identity, scope]);
  const latest = useRef(context), openedFor = useRef(context), sequence = useRef(0), alive = useRef(false);
  latest.current = context;
  const [open, setOpen] = useState(false), [reading, setReading] = useState(false);
  const [candidate, setCandidate] = useState<{ key: string; task: ReturnType<typeof capturePrivateTask>; context: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reset = () => { sequence.current++; setCandidate(null); setError(null); setReading(false); };
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => { sequence.current++; setOpen(false); setCandidate(null); setError(null); setReading(false); }, [context]);
  const changeOpen = (value: boolean) => { reset(); openedFor.current = context; setOpen(value && !disabled && access.current()); };
  const read = async (file?: File) => {
    reset(); if (!file || disabled || !access.current()) return;
    const ticket = sequence.current, bound = context;
    const current = () => alive.current && latest.current === bound && sequence.current === ticket;
    setReading(true);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      if (file.size < 1 || file.size > CREATION_LOOKUP_FILE_LIMIT) throw Error();
      const text = await file.text(); task.assertCurrent();
      if (!current() || !access.current()) return;
      setCandidate({ key: readCreationLookupFile(text, owner), task, context: bound });
    } catch {
      if (current() && access.current() && (!task || task.isCurrent())) setError("Archivo no verificable para esta cuenta. Usa el archivo de clave original de hasta 4 KB; no un comprobante ni un recordatorio antiguo.");
    } finally { if (current()) setReading(false); }
  };
  const apply = () => {
    try {
      if (!candidate || disabled || !access.current() || candidate.context !== context) throw Error();
      candidate.task.assertCurrent(); if (!onKey(candidate.key)) throw Error();
      changeOpen(false); toast.info("Clave cargada. Pulsa Consultar creación para verificarla en línea.");
    } catch { setError("No se pudo cargar la clave. Revisa tu sesión y consulta de nuevo cuando corresponda."); }
  };
  if (!access.permitted) return null;
  return <>
    <Button type="button" variant="outline" disabled={disabled} onClick={() => changeOpen(true)} className="h-auto min-h-10 w-full whitespace-normal border-violet-200 text-violet-900">
      <FileUp aria-hidden="true" className="mr-2 h-4 w-4 shrink-0" />Cargar archivo de clave
    </Button>
    <Dialog open={open && openedFor.current === context} onOpenChange={changeOpen}>
      <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-violet-200 sm:max-w-lg">
        <DialogHeader className="shrink-0"><DialogTitle>Usar archivo de clave</DialogTitle><DialogDescription>Lee solo la clave de tu cuenta. No confirma una creación ni modifica recordatorios; después debes consultar explícitamente el comprobante en línea.</DialogDescription></DialogHeader>
        <div className="min-h-0 space-y-3 overflow-y-auto">
          <label htmlFor="creation-lookup-file" className="text-sm font-semibold">Archivo de clave de creación</label>
          <Input id="creation-lookup-file" type="file" accept=".json,application/json" onChange={e => void read(e.target.files?.[0])} className="h-auto min-h-11 max-w-full text-xs" />
          {reading && <p role="status" className="text-sm text-blue-900">Leyendo archivo local…</p>}
          {candidate && <p role="status" aria-label="Clave de archivo leída" className="break-all rounded-xl border border-violet-200 bg-violet-50 p-3 font-mono text-xs text-violet-950">{candidate.key}</p>}
          {error && <p role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">{error}</p>}
        </div>
        <DialogFooter className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0">
          <Button type="button" disabled={!candidate || reading} onClick={apply} className="h-auto min-h-10 w-full whitespace-normal bg-violet-700 hover:bg-violet-800">Usar clave para consultar</Button>
          <Button type="button" variant="outline" onClick={() => changeOpen(false)} className="w-full">Cerrar archivo</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </>;
}
