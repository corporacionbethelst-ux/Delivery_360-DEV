"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { HardDrive, Loader2 } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import {
  getCredentialGeneration,
  onCredentialsChanged,
} from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { pendingVehicleCreation } from "@/lib/vehicle-creation-receipt";
import {
  loadVehicleLookupCopy,
  saveVehicleLookupCopy,
  removeVerifiedVehicleLookupCopy,
} from "@/lib/vehicle-local-copy";
import type { VehicleCreationReceipt } from "@/lib/vehicle-creation-receipt";
import { toast } from "@/lib/feedback";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";

type Props = {
  owner: string;
  disabled?: boolean;
  scope?: string;
  compact?: boolean;
} & (
  | { mode: "save"; requestKey: string }
  | { mode: "load"; onKey: (key: string) => boolean }
  | { mode: "remove"; receipt: VehicleCreationReceipt }
);
/** Explicit local identity only; no API, replay or writes to creation reminders. */
export function VehicleCreationLocalCopy(props: Props) {
  const user = useAuthStore((s) => s.user),
    isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const generation = useSyncExternalStore(
    onCredentialsChanged,
    getCredentialGeneration,
    () => 0,
  );
  const mounted = useRef({ owner: props.owner, role: user?.role, generation });
  const identity = JSON.stringify([
    props.owner,
    user?.id,
    user?.role,
    isAuthenticated,
    generation,
    props.mode,
    props.scope,
    props.disabled,
    props.mode === "save"
      ? props.requestKey
      : props.mode === "remove"
        ? props.receipt
        : null,
  ]);
  const latest = useRef(identity),
    openedFor = useRef(identity),
    alive = useRef(false),
    sequence = useRef(0),
    lock = useRef(false);
  latest.current = identity;
  const blocked = useRef(props.disabled);
  blocked.current = props.disabled;

  const [open, setOpen] = useState(false),
    [busy, setBusy] = useState(false);
  const [copy, setCopy] = useState<string | null>(null),
    [notice, setNotice] = useState<string | null>(null),
    [error, setError] = useState<string | null>(null);
  const permitted =
    isAuthenticated &&
    user?.id === props.owner &&
    !!user &&
    ["GERENTE", "SUPERADMIN"].includes(user.role) &&
    mounted.current.owner === props.owner &&
    mounted.current.role === user.role &&
    mounted.current.generation === generation;
  const authorizedNow = () => {
    const state = useAuthStore.getState();
    return (
      permitted &&
      state.isAuthenticated &&
      state.user?.id === props.owner &&
      state.user.role === user?.role &&
      generation === getCredentialGeneration()
    );
  };
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  useEffect(() => {
    sequence.current++;
    lock.current = false;
    setOpen(false);
    setBusy(false);
    setCopy(null);
    setNotice(null);
    setError(null);
  }, [identity]);
  const changeOpen = (value: boolean) => {
    sequence.current++;
    lock.current = false;
    setBusy(false);
    setCopy(null);
    setNotice(null);
    setError(null);
    openedFor.current = identity;
    setOpen(value && !props.disabled && authorizedNow());
  };
  const run = async (action: (guard: () => void) => Promise<void>) => {
    if (
      !open ||
      props.disabled ||
      !authorizedNow() ||
      lock.current ||
      openedFor.current !== identity
    )
      return;
    const bound = identity,
      ticket = ++sequence.current;
    const current = () =>
      alive.current && latest.current === bound && sequence.current === ticket;
    lock.current = true;
    setBusy(true);
    setError(null);
    setNotice(null);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      const guard = () => {
        task!.assertCurrent();
        if (!current() || blocked.current || !authorizedNow()) throw Error();
      };
      guard();
      await action(guard);
    } catch {
      if (current() && authorizedNow() && (!task || task.isCurrent()))
        setError(
          "No se pudo confirmar la acción. Revisa la copia conservada y tu sesión. No se reemplazan otras claves ni se reenvía un vehículo; el recordatorio de la pestaña se conserva.",
        );
    } finally {
      if (current()) {
        lock.current = false;
        setBusy(false);
      }
    }
  };
  const save = () =>
    run(async (guard) => {
      if (props.mode !== "save") return;
      const exact = () => {
        guard();
        const saved = pendingVehicleCreation(props.owner);
        if (!saved || saved.request_key !== props.requestKey) throw Error();
      };
      exact();
      await saveVehicleLookupCopy(props.owner, props.requestKey, exact);
      guard();
      setNotice(
        "Clave conservada en este navegador para esta cuenta. No confirma que el vehículo exista.",
      );
      toast.success(
        "Clave local conservada. Guarda también su archivo si necesitas trasladarla.",
      );
    });
  const load = () =>
    run(async (guard) => {
      setCopy(null);
      const key = await loadVehicleLookupCopy(props.owner, guard);
      guard();
      setCopy(key);
      setNotice(
        key
          ? "Clave local leída. Usarla solo prepara una consulta; no crea ni recupera un vehículo."
          : "No hay una clave conservada para esta cuenta en este navegador.",
      );
    });
  const apply = () =>
    run(async (guard) => {
      if (props.mode !== "load" || !copy) return;
      const current = await loadVehicleLookupCopy(props.owner, guard);
      guard();
      if (current !== copy || !props.onKey(copy)) throw Error();
      changeOpen(false);
      toast.info(
        "Clave local cargada. Pulsa Consultar comprobante del vehículo para verificarla en línea.",
      );
    });
  const remove = () =>
    run(async (guard) => {
      if (
        props.mode !== "remove" ||
        !copy ||
        copy !== props.receipt.request_key
      )
        throw Error();
      await removeVerifiedVehicleLookupCopy(
        props.owner,
        copy,
        props.receipt,
        guard,
      );
      guard();
      setCopy(null);
      setNotice(
        "Copia local retirada. El comprobante del servidor y el recordatorio de la pestaña se conservan.",
      );
      toast.success("Copia de clave verificada retirada de este navegador.");
    });
  if (!permitted) return null;
  return (
    <>
      <Button
        type="button"
        variant="outline"
        disabled={props.disabled}
        onClick={() => changeOpen(true)}
        className={`${props.compact ? "px-3 text-xs " : ""}h-auto min-h-10 w-full whitespace-normal border-violet-200 bg-white text-violet-900 hover:bg-violet-50`}
      >
        <HardDrive aria-hidden="true" className="mr-2 h-4 w-4 shrink-0" />
        {props.mode === "save"
          ? "Conservar clave del vehículo en este navegador"
          : props.mode === "load"
            ? "Recuperar clave del vehículo de este navegador"
            : "Revisar copia local del vehículo"}
      </Button>
      <Dialog
        open={open && openedFor.current === identity}
        onOpenChange={changeOpen}
      >
        <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-violet-200 sm:max-w-lg">
          <DialogHeader className="shrink-0">
            <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-100 to-cyan-100 text-violet-800">
              <HardDrive aria-hidden="true" />
            </div>
            <DialogTitle>Copia local de clave del vehículo</DialogTitle>
            <DialogDescription>
              Solo esta cuenta y este navegador. Sobrevive al cierre de la
              pestaña, pero el navegador puede borrarla. Conserva también el
              archivo privado.
            </DialogDescription>
          </DialogHeader>
          <div className="min-h-0 space-y-3 overflow-y-auto py-1">
            <p className="rounded-xl border border-cyan-100 bg-cyan-50 p-3 text-sm text-cyan-950">
              Guarda únicamente cuenta y clave. No es un respaldo de vehículos
              ni un comprobante, no guarda credenciales o borradores y no
              consulta ni reenvía automáticamente.
            </p>
            {props.mode === "save" && (
              <p className="break-all rounded-xl bg-violet-50 p-3 font-mono text-xs text-violet-950">
                {props.requestKey}
              </p>
            )}
            {copy && (
              <p
                role="status"
                aria-label="Clave local de vehículo leída"
                className="break-all rounded-xl border border-violet-200 bg-violet-50 p-3 font-mono text-xs text-violet-950"
              >
                {copy}
              </p>
            )}
            {copy &&
              props.mode === "remove" &&
              copy !== props.receipt.request_key && (
                <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-950">
                  Esta copia pertenece a otra creación. Se conserva; consulta su
                  propia clave para verificarla.
                </p>
              )}
            {notice && (
              <p
                role="status"
                className="rounded-xl border border-emerald-100 bg-emerald-50 p-3 text-sm text-emerald-950"
              >
                {notice}
              </p>
            )}
            {error && (
              <p
                role="alert"
                className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950"
              >
                {error}
              </p>
            )}
            {busy && (
              <p role="status" className="flex items-center gap-2 text-sm">
                <Loader2
                  aria-hidden="true"
                  className="h-4 w-4 animate-spin motion-reduce:animate-none"
                />
                Procesando clave local…
              </p>
            )}
          </div>
          <DialogFooter className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0">
            {props.mode === "save" ? (
              <Button
                type="button"
                disabled={busy || props.disabled}
                onClick={() => void save()}
              >
                Conservar clave local del vehículo
              </Button>
            ) : (
              <>
                <Button
                  type="button"
                  variant="outline"
                  disabled={busy || props.disabled}
                  onClick={() => void load()}
                >
                  Leer clave local del vehículo
                </Button>
                {copy && props.mode === "load" && (
                  <Button
                    type="button"
                    disabled={busy || props.disabled}
                    onClick={() => void apply()}
                  >
                    Aplicar clave local del vehículo
                  </Button>
                )}
                {copy && props.mode === "remove" && (
                  <Button
                    type="button"
                    disabled={
                      busy ||
                      props.disabled ||
                      copy !== props.receipt.request_key
                    }
                    onClick={() => void remove()}
                  >
                    Retirar copia local verificada del vehículo
                  </Button>
                )}
              </>
            )}
            <Button
              type="button"
              variant="outline"
              onClick={() => changeOpen(false)}
            >
              Cerrar copia del vehículo
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
