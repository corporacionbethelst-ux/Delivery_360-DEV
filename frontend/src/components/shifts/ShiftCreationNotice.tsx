"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CalendarClock, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { readShiftIntent, rawShiftIntent } from "@/lib/shift-workflow";

export interface ShiftCreationSnapshot { ready: boolean; exists: boolean; valid: boolean; error: boolean }
const unknown = (): ShiftCreationSnapshot => ({ ready: false, exists: false, valid: false, error: false });
export function shiftCreationSnapshot(owner: string): ShiftCreationSnapshot {
  if (!owner || owner.length > 200 || /[\u0000-\u001f\u007f-\u009f]/u.test(owner)) return { ...unknown(), error: true };
  try {
    const value = readShiftIntent(owner);
    return { ready: true, exists: value.raw !== null, valid: !!value.intent, error: false };
  } catch {
    try { return { ready: true, exists: rawShiftIntent(owner) !== null, valid: false, error: false }; }
    catch { return { ...unknown(), error: true }; }
  }
}
/** Call after the scope guard in the same component; reads only existing local warnings. */
export function useShiftCreationNotice(current: () => boolean, owner: string) {
  const [snapshot, setSnapshot] = useState(unknown);
  const refresh = useCallback(() => {
    if (!current()) return unknown();
    const next = shiftCreationSnapshot(owner);
    if (current()) setSnapshot(next);
    return next;
  }, [current, owner]);
  useEffect(() => {
    refresh();
    const visibility = () => { if (document.visibilityState === "visible") refresh(); };
    const storage = (event: StorageEvent) => { if (event.key === null || event.key === "delivery360-shift-create-v1:" + owner) refresh(); };
    window.addEventListener("focus", refresh);
    window.addEventListener("storage", storage);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      window.removeEventListener("focus", refresh);
      window.removeEventListener("storage", storage);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [refresh, owner]);
  return { snapshot, refresh };
}
export function ShiftCreationNotice({ snapshot, refresh, allowed }: {
  snapshot: ShiftCreationSnapshot;
  refresh: () => unknown;
  allowed: () => boolean;
}) {
  if (snapshot.ready && !snapshot.exists) return null;
  return <section aria-label="Solicitud de turno pendiente" className="min-w-0 space-y-3 rounded-2xl border border-amber-200 bg-gradient-to-br from-amber-50 via-white to-violet-50 p-4 text-sm text-amber-950">
    <h2 className="flex items-start gap-2 font-semibold"><CalendarClock aria-hidden="true" className="h-5 w-5 shrink-0"/>Revisar programación de turno</h2>
    <p role="status">{!snapshot.ready ? snapshot.error ? "No se pudo comprobar el aviso de esta pestaña." : "Comprobando el aviso de esta pestaña…"
      : snapshot.valid ? "Hay una programación pendiente de revisión para esta cuenta."
      : "Hay un aviso no verificable; su contenido permanece oculto."}</p>
    <p>El aviso no depende del filtro o la página actual. Abrir la revisión no repite la programación; las coincidencias de horario no acreditan por sí solas el resultado.</p>
    <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
      {snapshot.ready && snapshot.exists && <Link href="/operator/shifts/new"
        className="inline-flex min-h-11 max-w-full items-center justify-center rounded-md border border-amber-300 bg-white px-4 py-2 text-center font-semibold whitespace-normal"
        onClick={event => { if (!allowed()) event.preventDefault(); }}>Revisar solicitud de turno</Link>}
      <Button type="button" variant="outline" className="h-auto min-h-11 whitespace-normal" onClick={() => { if (allowed()) refresh(); }}>
        <RefreshCw aria-hidden="true" className="mr-2 h-4 w-4"/>Verificar aviso de turno
      </Button>
    </div>
    <p className="text-xs">El aviso pertenece a esta cuenta y pestaña; no coordina escrituras entre dispositivos.</p>
  </section>;
}
