"use client";
import { useEffect, useRef, useState } from "react";
import { FileCheck2, Search, Loader2 } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { capturePrivateTask } from "@/lib/private-task";
import { readZoneDeletionReceipt } from "@/lib/zone-deletion-receipt";
import { zoneService } from "@/services/zone.service";
import type { ZoneDeletionReceipt } from "@/types/zone";
import { Button } from "@/components/ui/button";
import { ZoneReceiptExport } from "@/components/zones/ZoneReceiptExport";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
const uuid =
  /^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
/** Explicit actor-owned lookup. It never creates or replays a deletion request. */
export function ZoneDeletionReceiptLookup() {
  const { user, isAuthenticated } = useAuthStore();
  const identity = JSON.stringify([user?.id, user?.role, isAuthenticated]);
  const latest = useRef(identity);
  latest.current = identity;
  const dialogIdentity = useRef(identity);
  const sequence = useRef(0),
    lock = useRef(false),
    alive = useRef(false);
  const [open, setOpen] = useState(false),
    [key, setKey] = useState("");
  const [receipt, setReceipt] = useState<ZoneDeletionReceipt | null>(null);
  const [error, setError] = useState<string | null>(null),
    [pending, setPending] = useState(false);
  const permitted =
    isAuthenticated && !!user && ["GERENTE", "SUPERADMIN"].includes(user.role);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const clear = () => {
    sequence.current++;
    lock.current = false;
    setPending(false);
    setReceipt(null);
    setError(null);
    setKey("");
  };
  useEffect(() => {
    sequence.current++;
    lock.current = false;
    setPending(false);
    setReceipt(null);
    setError(null);
    setKey("");
    setOpen(false);
  }, [identity]); // Clear another account's request identity and result.
  const changeOpen = (next: boolean) => {
    clear();
    dialogIdentity.current = identity;
    setOpen(next);
  };
  const lookup = async () => {
    if (!permitted || lock.current) return;
    const requestKey = key.trim();
    setReceipt(null);
    setError(null);
    if (!uuid.test(requestKey)) {
      setError("Introduce la clave UUID completa del comprobante.");
      return;
    }
    const actor = identity,
      actorId = user!.id,
      job = ++sequence.current;
    lock.current = true;
    setPending(true);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    const current = () =>
      alive.current && latest.current === actor && sequence.current === job;
    try {
      task = capturePrivateTask();
      const value = await zoneService.getDeletionReceipt(requestKey, actorId);
      task.assertCurrent();
      if (!current()) return;
      setReceipt(readZoneDeletionReceipt(value, { requestKey, actorId }));
    } catch (failure: unknown) {
      if (!current() || (task && !task.isCurrent())) return;
      const status =
        failure && typeof failure === "object" && "status" in failure
          ? failure.status
          : undefined;
      setError(
        status === 404
          ? "No hay un comprobante disponible para esta clave y tu cuenta. Esto no demuestra que una solicitud anterior no se ejecutó o haya terminado."
          : status === 401 || status === 403
            ? "El acceso no permite consultar el comprobante. Revisa tu sesión y permisos."
            : "No se pudo confirmar el comprobante. Conserva la clave y consulta de nuevo cuando corresponda.",
      );
    } finally {
      if (current()) {
        lock.current = false;
        setPending(false);
      }
    }
  };
  if (!permitted) return null;
  return (
    <>
      <Button
        variant="outline"
        onClick={() => changeOpen(true)}
        className="border-violet-200 bg-white text-violet-900 hover:bg-violet-50"
      >
        <FileCheck2 aria-hidden="true" className="mr-2 h-4 w-4" />
        Consultar comprobante de eliminación
      </Button>
      <Dialog
        open={open && dialogIdentity.current === identity}
        onOpenChange={changeOpen}
      >
        <DialogContent className="flex max-h-[90dvh] w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border-violet-200 sm:max-w-[520px]">
          <DialogHeader className="shrink-0">
            <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-100 to-cyan-100 text-violet-800">
              <FileCheck2 aria-hidden="true" />
            </div>
            <DialogTitle>Consultar comprobante de eliminación</DialogTitle>
            <DialogDescription>
              Consulta una clave conservada al eliminar una zona. Solo se
              muestran comprobantes de tu cuenta; esta consulta no elimina ni
              reenvía solicitudes.
            </DialogDescription>
          </DialogHeader>
          <div className="min-h-0 space-y-4 overflow-y-auto py-1">
            <label
              htmlFor="zone-receipt-search"
              className="text-sm font-semibold text-slate-900"
            >
              Clave a consultar
            </label>
            <Input
              id="zone-receipt-search"
              value={key}
              disabled={pending}
              onChange={(e) => {
                setKey(e.target.value);
                setReceipt(null);
                setError(null);
              }}
              placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
              autoComplete="off"
              spellCheck={false}
              className="font-mono text-xs"
            />
            {pending && (
              <p
                role="status"
                className="flex items-center gap-2 text-sm text-violet-900"
              >
                <Loader2
                  aria-hidden="true"
                  className="h-4 w-4 animate-spin motion-reduce:animate-none"
                />
                Consultando comprobante…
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
            {receipt && (
              <section
                role="status"
                aria-label="Comprobante de eliminación verificado"
                className="space-y-3 rounded-xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-cyan-50 p-4 text-sm text-emerald-950"
              >
                <h3 className="font-semibold">
                  Eliminación confirmada por comprobante
                </h3>
                <p>
                  Zona:{" "}
                  <span className="break-all font-mono text-xs">
                    {receipt.zone_id}
                  </span>
                </p>
                <p>
                  Clave:{" "}
                  <span className="break-all font-mono text-xs">
                    {receipt.request_key}
                  </span>
                </p>
                <p>
                  Fecha en Caracas:{" "}
                  {new Intl.DateTimeFormat("es-VE", {
                    timeZone: "America/Caracas",
                    dateStyle: "short",
                    timeStyle: "medium",
                  }).format(new Date(receipt.created_at))}
                </p>
                <p>
                  Este resultado corresponde a la zona y clave indicadas. No
                  autoriza otra eliminación.
                </p>
              </section>
            )}
          </div>
          <DialogFooter className="shrink-0 flex-col gap-2 sm:flex-col sm:space-x-0">
            {receipt && <ZoneReceiptExport receipt={receipt}
              expected={{ requestKey: key.trim(), actorId: user!.id }} />}
            <Button
              className="w-full bg-violet-700 hover:bg-violet-800"
              disabled={pending}
              onClick={() => void lookup()}
            >
              <Search aria-hidden="true" className="mr-2 h-4 w-4" />
              Buscar comprobante
            </Button>
            <Button
              className="w-full"
              variant="outline"
              onClick={() => changeOpen(false)}
            >
              Cerrar consulta
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
