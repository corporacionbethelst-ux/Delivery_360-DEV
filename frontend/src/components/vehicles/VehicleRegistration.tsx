"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ShieldCheck, Truck } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { useLocalReviewTask } from "@/hooks/useLocalReviewTask";
import {
  prepareVehicleCreate,
  type VehicleCreateDraft,
} from "@/lib/vehicle-create-outcome";
import {
  makeVehicleCreationKey,
  pendingVehicleCreation,
  reserveVehicleCreation,
  retireVehicleCreation,
  vehicleCreationInput,
  vehicleCreationStorage,
  type VehicleCreationKey,
  type VehicleCreationReceipt,
  type VehicleOriginal,
} from "@/lib/vehicle-creation-receipt";
import {
  registerVehicle,
  lookupVehicleCreation,
} from "@/services/vehicle-creation.service";
import {
  OperationsHeader,
  SectionHeading,
  operationStyles as styles,
} from "@/components/operations/OperationsUI";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { toast } from "@/lib/feedback";
import { VehicleCreationLocalCopy } from "./VehicleCreationLocalCopy";
import { VehicleRegistrationFiles } from "./VehicleRegistrationFiles";
const initial = (): VehicleCreateDraft => ({
  plate: "",
  type: "",
  model: "",
  color: "",
  year: String(new Date().getFullYear()),
  insurance_expiry: "",
  notes: "",
});
export function VehicleRegistration() {
  const user = useAuthStore((s) => s.user),
    begin = useLocalReviewTask(),
    sending = useRef(false),
    sequence = useRef(0),
    abort = useRef<AbortController | null>(null);
  const [draft, setDraft] = useState(initial),
    [pending, setPending] = useState<VehicleCreationKey | null>(null),
    [receipt, setReceipt] = useState<VehicleCreationReceipt | null>(null);
  const [review, setReview] = useState<VehicleOriginal | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [blocked, setBlocked] = useState(false),
    [retireOpen, setRetireOpen] = useState(false);
  const active = useRef<{
    pending: VehicleCreationKey | null;
    receipt: VehicleCreationReceipt | null;
  }>({ pending: null, receipt: null });
  const publishPending = (value: VehicleCreationKey | null) => {
    active.current.pending = value;
    setPending(value);
  };
  const publishReceipt = (value: VehicleCreationReceipt | null) => {
    active.current.receipt = value;
    setReceipt(value);
  };
  useEffect(() => {
    const controller = abort;
    try {
      begin()();
      publishPending(pendingVehicleCreation(user!.id));
    } catch {
      setBlocked(true);
      setError(
        "La clave local no se pudo verificar. Conserva sus archivos y solicita revisión; no se enviaron datos.",
      );
    }
    return () => {
      controller.current?.abort();
    };
  }, []); // Mounted owner is isolated by ManagerPageBoundary.
  const failure = (e: unknown) => {
    const v = e as { status?: number; response?: { status?: number } };
    const status = v?.response?.status ?? v?.status;
    if (status === 401 || status === 403) {
      setBlocked(true);
      setDraft(initial());
      publishReceipt(null);
      publishPending(null);
      setError(
        "El acceso cambió. Se retiraron los datos privados; la clave conservada sigue disponible para su cuenta.",
      );
    } else
      setError(
        status === 404
          ? "Aún no hay comprobante para esta cuenta y clave. El intento anterior podría seguir en curso. Consulta de nuevo o revisa expresamente un envío con la misma clave."
          : "No se pudo confirmar el registro. Conservamos la clave. Consulta el comprobante; cualquier reintento requiere revisión y usa la misma clave.",
      );
  };
  const prepare = (event: React.FormEvent) => {
    event.preventDefault();
    if (sending.current || blocked || receipt) return;
    try {
      begin()();
      const payload = vehicleCreationInput(prepareVehicleCreate(draft));
      setReview(payload);
    } catch {
      setError(
        "Revisa placa, tipo, modelo, color, año y fecha. Las notas admiten hasta 5.000 caracteres.",
      );
    }
  };
  const send = async () => {
    if (sending.current || !review || blocked || receipt) return;
    const payload = review;
    let guard: (() => void) | undefined;
    const ticket = ++sequence.current;
    try {
      const owner = begin();
      guard = () => {
        owner();
        if (ticket !== sequence.current) throw Error("Vista cambiada");
      };
      guard();
      sending.current = true;
      setBusy(true);
      setReview(null);
      publishReceipt(null);
      const record =
        pendingVehicleCreation(user!.id) ?? reserveVehicleCreation(user!.id);
      publishPending(record);
      const result = await registerVehicle(
        user!.id,
        record.request_key,
        payload,
      );
      guard();
      publishReceipt(result);
      toast.info(
        "Registro original verificado. Revisa y conserva el comprobante.",
      );
    } catch (e) {
      try {
        guard?.();
        failure(e);
      } catch {}
    } finally {
      sending.current = false;
      try {
        guard?.();
        setBusy(false);
      } catch {}
    }
  };
  const lookup = async () => {
    if (sending.current || blocked) return;
    let guard: (() => void) | undefined;
    const ticket = ++sequence.current;
    try {
      const owner = begin();
      guard = () => {
        owner();
        if (ticket !== sequence.current) throw Error("Vista cambiada");
      };
      guard();
      const record = pendingVehicleCreation(user!.id);
      if (!record) throw Error("Sin clave");
      sending.current = true;
      setBusy(true);
      publishReceipt(null);
      abort.current?.abort();
      abort.current = new AbortController();
      const result = await lookupVehicleCreation(
        user!.id,
        record.request_key,
        abort.current.signal,
      );
      guard();
      publishPending(record);
      publishReceipt(result);
      toast.info("Comprobante original consultado.");
    } catch (e) {
      try {
        guard?.();
        failure(e);
      } catch {}
    } finally {
      sending.current = false;
      try {
        guard?.();
        setBusy(false);
      } catch {}
    }
  };
  const applyKey = (key: VehicleCreationKey) => {
    const owner = begin();
    owner();
    const saved = pendingVehicleCreation(user!.id);
    if (saved && saved.request_key !== key.request_key)
      throw Error("Otro intento conservado");
    if (!saved) {
      const raw = JSON.stringify(key);
      sessionStorage.setItem(vehicleCreationStorage(user!.id), raw);
      if (sessionStorage.getItem(vehicleCreationStorage(user!.id)) !== raw)
        throw Error("No se conservó");
    }
    owner();
    sequence.current++;
    publishReceipt(null);
    publishPending(saved ?? key);
  };
  const retire = () => {
    try {
      begin()();
      if (!receipt || active.current.receipt !== receipt)
        throw Error("Comprobante cambiado");
      retireVehicleCreation(receipt);
      sequence.current++;
      publishReceipt(null);
      publishPending(null);
      setDraft(initial());
      setRetireOpen(false);
      toast.info(
        "Clave local retirada; el comprobante del servidor se conserva.",
      );
    } catch {
      setError(
        "No se pudo retirar la clave. Consulta el comprobante y revisa la sesión.",
      );
    }
  };
  return (
    <main className={styles.page}>
      <OperationsHeader
        icon={ShieldCheck}
        eyebrow="Flota · registro verificable"
        title="Registrar vehículo con comprobante"
        description="Conserva una clave por intento y recupera el resultado original sin deducirlo de una búsqueda de placa."
      />
      <Link href="/manager/fleet/vehicles" className={styles.link}>
        Volver al catálogo
      </Link>
      <p className="rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-950">
        El comprobante conserva el registro original. No acredita el estado,
        asignación o existencia actual del vehículo. La clave solo guarda cuenta
        e identidad del intento; el borrador no se conserva al recargar.
      </p>
      {pending && (
        <section
          className="rounded-2xl border border-amber-200 bg-amber-50 p-5 space-y-3"
          aria-label="Intento conservado"
        >
          <h2 className="font-semibold">Clave del intento conservado</h2>
          <p
            className="break-all font-mono text-sm"
            data-testid="vehicle-creation-key"
          >
            {pending.request_key}
          </p>
          <button
            type="button"
            className={styles.button}
            disabled={busy || blocked}
            onClick={() => void lookup()}
          >
            Consultar comprobante del vehículo
          </button>
          <p className="text-sm">
            No se envía otra creación al consultar. Un 404 no cancela un intento
            en curso. Para reenviar, revisa los datos originales y confirma
            abajo la misma clave.
          </p>
        </section>
      )}
      {busy && (
        <p role="status" className="rounded-xl bg-blue-50 p-4">
          Verificando el registro del vehículo…
        </p>
      )}
      {!receipt && !blocked && (
        <form onSubmit={prepare} className={`${styles.panel} space-y-5 p-5`}>
          <SectionHeading
            icon={Truck}
            title="Identificación del vehículo"
            description="La placa se normaliza como en el formulario anterior. Revisa los datos antes de confirmar."
          />
          <div className="grid gap-4 sm:grid-cols-2">
            {(
              ["plate", "model", "color", "year", "insurance_expiry"] as const
            ).map((field) => (
              <label key={field} className="block min-w-0 text-sm font-medium">
                {
                  {
                    plate: "Placa",
                    model: "Modelo",
                    color: "Color",
                    year: "Año",
                    insurance_expiry: "Vencimiento del seguro",
                  }[field]
                }
                <input
                  disabled={busy}
                  className={`${styles.field} mt-2`}
                  value={draft[field]}
                  onChange={(e) =>
                    setDraft((r) => ({ ...r, [field]: e.target.value }))
                  }
                  type={
                    field === "year"
                      ? "number"
                      : field === "insurance_expiry"
                        ? "date"
                        : "text"
                  }
                  maxLength={
                    field === "plate"
                      ? 20
                      : field === "model"
                        ? 100
                        : field === "color"
                          ? 50
                          : undefined
                  }
                  required={field !== "insurance_expiry"}
                />
              </label>
            ))}
            <label className="block min-w-0 text-sm font-medium">
              Tipo de vehículo
              <select
                aria-label="Tipo de vehículo"
                required
                disabled={busy}
                value={draft.type}
                className={`${styles.field} mt-2`}
                onChange={(e) =>
                  setDraft((r) => ({
                    ...r,
                    type: e.target.value as VehicleCreateDraft["type"],
                  }))
                }
              >
                <option value="">Seleccionar</option>
                {["MOTO", "AUTO", "BICICLETA", "FURGONETA"].map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="block text-sm font-medium">
            Notas
            <textarea
              disabled={busy}
              className={`${styles.field} mt-2`}
              value={draft.notes}
              maxLength={5000}
              onChange={(e) =>
                setDraft((r) => ({ ...r, notes: e.target.value }))
              }
              rows={3}
            />
          </label>
          <button
            type="submit"
            disabled={busy}
            className={styles.primaryButton}
          >
            {pending
              ? "Revisar envío con la clave conservada"
              : "Revisar registro con clave nueva"}
          </button>
        </form>
      )}
      {receipt && (
        <section
          className={`${styles.panel} space-y-4 p-5`}
          aria-label="Comprobante original del vehículo"
          data-testid="vehicle-creation-receipt"
        >
          <h2 className="text-xl font-bold text-blue-950">
            Registro original verificado
          </h2>
          <p className="font-semibold">
            {receipt.original.plate} · {receipt.original.model} ·{" "}
            {receipt.original.color}
          </p>
          <p className="text-sm">
            {receipt.original.type} · {receipt.original.year} · Seguro original:{" "}
            {receipt.original.insurance_expiry ?? "Sin fecha"}
          </p>
          <p className="break-all font-mono text-xs">
            Vehículo: {receipt.vehicle_id}
          </p>
          <p className="text-sm">Registrado UTC: {receipt.created_at}</p>
          <p className="whitespace-pre-wrap break-words text-sm">
            Notas originales: {receipt.original.notes ?? "Sin notas"}
          </p>
          <p className="rounded-xl bg-amber-50 p-3 text-sm">
            Esta identidad puede corresponder a un vehículo editado o eliminado
            después. El inventario actual se consulta por separado.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link
              href={"/manager/fleet/vehicles/" + receipt.vehicle_id}
              className={styles.link}
            >
              Consultar ficha actual
            </Link>
            <button
              type="button"
              className={styles.button}
              onClick={() => setRetireOpen(true)}
            >
              Preparar otro registro
            </button>
          </div>
        </section>
      )}
      <VehicleRegistrationFiles
        pending={pending}
        receipt={receipt}
        disabled={busy || blocked}
        current={() => active.current}
        apply={applyKey}
      />
      {user && !blocked && (
        <section
          className={`${styles.panel} space-y-4 border-violet-200 p-5`}
          aria-label="Continuidad local del registro de vehículos"
        >
          <SectionHeading
            icon={ShieldCheck}
            title="Clave entre sesiones del navegador"
            description="Copia opcional para esta cuenta. Guarda también su archivo privado: el navegador puede borrar sus datos."
          />
          <p className="rounded-xl bg-violet-50 p-3 text-sm text-violet-950">
            La copia local solo guarda cuenta y clave. Leerla y aplicarla son
            acciones separadas; después debes consultar el comprobante. No se
            copian borradores ni se envía otro registro.
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            {pending && (
              <VehicleCreationLocalCopy
                owner={user.id}
                mode="save"
                requestKey={pending.request_key}
                disabled={busy || blocked}
                scope={pending.request_key}
              />
            )}
            <VehicleCreationLocalCopy
              owner={user.id}
              mode="load"
              disabled={busy || blocked || !!receipt}
              scope={`${pending?.request_key ?? "none"}:${receipt?.request_key ?? "none"}`}
              onKey={(key) => {
                try {
                  applyKey(makeVehicleCreationKey(user.id, key));
                  return true;
                } catch {
                  return false;
                }
              }}
            />
            {receipt && (
              <VehicleCreationLocalCopy
                owner={user.id}
                mode="remove"
                receipt={receipt}
                disabled={busy || blocked}
                scope={receipt.request_key}
              />
            )}
          </div>
        </section>
      )}

      <Dialog
        open={!!review}
        onOpenChange={(open) => {
          if (!open) setReview(null);
        }}
      >
        <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl">
          <DialogHeader>
            <DialogTitle className="pr-6">
              Confirmar registro verificable
            </DialogTitle>
            <DialogDescription>
              {pending
                ? "Se enviará con la clave conservada. Puede registrar por primera vez si el intento anterior no llegó a confirmarse. Cambios frente a un registro ya confirmado se rechazan."
                : "Se conservará una clave antes de enviar. Vehículo, auditoría y comprobante deben confirmarse juntos."}
            </DialogDescription>
          </DialogHeader>
          {review && (
            <p className="break-words text-sm">
              {review.plate} · {review.type} · {review.model} · {review.color} ·{" "}
              {review.year}
            </p>
          )}
          <DialogFooter className="gap-2">
            <button className={styles.button} onClick={() => setReview(null)}>
              Revisar datos
            </button>
            <button
              className={styles.primaryButton}
              disabled={busy}
              onClick={() => void send()}
            >
              Confirmar envío del vehículo
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog
        open={!!error}
        onOpenChange={(open) => {
          if (!open) setError("");
        }}
      >
        <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl">
          <DialogHeader>
            <DialogTitle className="pr-6">
              Revisar registro del vehículo
            </DialogTitle>
            <DialogDescription>{error}</DialogDescription>
          </DialogHeader>
          <button className={styles.primaryButton} onClick={() => setError("")}>
            Entendido
          </button>
        </DialogContent>
      </Dialog>
      <Dialog open={retireOpen} onOpenChange={setRetireOpen}>
        <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl">
          <DialogHeader>
            <DialogTitle className="pr-6">¿Preparar otro registro?</DialogTitle>
            <DialogDescription>
              Conserva el comprobante y su clave antes de retirar el
              recordatorio de esta pestaña. El registro del servidor y el
              vehículo no se borrarán.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2">
            <button
              className={styles.button}
              onClick={() => setRetireOpen(false)}
            >
              Conservar recordatorio
            </button>
            <button className={styles.primaryButton} onClick={retire}>
              Retirar clave confirmada
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  );
}
