"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ShieldCheck, ClipboardCheck } from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { useLocalReviewTask } from "@/hooks/useLocalReviewTask";
import { vehicleCreationUUID as uuid } from "@/lib/vehicle-creation-receipt";
import {
  administrativeFields,
  readAdministrativePatch,
  pendingVehicleChange,
  reserveVehicleChange,
  retireVehicleChange,
  retireReviewedVehicleChange,
  type VehicleChangeKey,
  type VehicleChangeReceipt,
  type VehicleChangeIntent,
  type AdministrativeField,
} from "@/lib/vehicle-change-receipt";
import {
  applyVehicleChange,
  lookupVehicleChange,
  readCurrentVehicleForChange,
} from "@/services/vehicle-change.service";
import type { Vehicle } from "@/services/vehicle.service";
import { downloadLocalEvidence } from "@/lib/local-evidence-export";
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
const names: Record<AdministrativeField, string> = {
  model: "modelo",
  color: "color",
  year: "año",
  insurance_expiry: "seguro",
  notes: "notas",
};
const empty = () => ({
  model: "",
  color: "",
  year: "",
  insurance_expiry: "",
  notes: "",
});
export function VehicleAdministrativeEditor({
  vehicleId,
}: {
  vehicleId: string;
}) {
  const user = useAuthStore((s) => s.user),
    begin = useLocalReviewTask(),
    lock = useRef(false),
    sequence = useRef(0),
    abort = useRef<AbortController | null>(null);
  const [record, setRecord] = useState<
      (Vehicle & { edit_revision: string }) | null
    >(null),
    [draft, setDraft] = useState(empty),
    [selected, setSelected] = useState<
      Partial<Record<AdministrativeField, boolean>>
    >({});
  const [pending, setPending] = useState<VehicleChangeKey | null>(null),
    [receipt, setReceipt] = useState<VehicleChangeReceipt | null>(null),
    [review, setReview] = useState<VehicleChangeIntent | null>(null),
    [busy, setBusy] = useState(false),
    [blocked, setBlocked] = useState(false),
    [error, setError] = useState(""),
    [lookupKey, setLookupKey] = useState("");
  const [retireOpen, setRetireOpen] = useState(false),
    [archiveOpen, setArchiveOpen] = useState(false),
    [prepared, setPrepared] = useState(false),
    [reviewed, setReviewed] = useState(false);
  const active = useRef({ pending, receipt, record });
  active.current = { pending, receipt, record };
  useEffect(() => {
    const controller = abort;
    try {
      begin()();
      uuid(vehicleId);
      const value = pendingVehicleChange(user!.id, vehicleId);
      setPending(value);
      setLookupKey(value?.request_key ?? "");
    } catch {
      setBlocked(true);
      setError(
        "No se pudo verificar la clave local. Conserva sus archivos y solicita revisión; no se envió ningún cambio.",
      );
    }
    return () => {
      controller.current?.abort();
    };
  }, []);
  const fail = (e: unknown) => {
    const v = e as { status?: number; response?: { status?: number } };
    const status = v?.response?.status ?? v?.status;
    if (status === 401 || status === 403) {
      setBlocked(true);
      setRecord(null);
      setReceipt(null);
      setPending(null);
      setLookupKey("");
      setDraft(empty());
      setSelected({});
      setError(
        "El acceso cambió. Se retiraron los datos privados; la clave conservada permanece para su cuenta.",
      );
    } else
      setError(
        status === 404
          ? "No se encontró un comprobante para esta cuenta y clave. El intento podría seguir en curso; un404 no cancela el cambio."
          : "No se pudo confirmar el cambio. Conserva la clave, consulta el original y revisa los datos antes de cualquier reintento.",
      );
  };
  const run = async (action: (guard: () => void) => Promise<void>) => {
    if (lock.current || blocked) return;
    let guard: (() => void) | undefined;
    const ticket = ++sequence.current;
    try {
      const owner = begin();
      guard = () => {
        owner();
        if (ticket !== sequence.current) throw Error("Vista cambiada");
      };
      guard();
      lock.current = true;
      setBusy(true);
      await action(guard);
    } catch (e) {
      try {
        guard?.();
        fail(e);
      } catch {}
    } finally {
      lock.current = false;
      try {
        guard?.();
        setBusy(false);
      } catch {}
    }
  };
  const load = () =>
    run(async (guard) => {
      abort.current?.abort();
      abort.current = new AbortController();
      const row = await readCurrentVehicleForChange(
        vehicleId,
        abort.current.signal,
      );
      guard();
      setRecord(row);
      setDraft({
        model: row.model,
        color: row.color,
        year: String(row.year),
        insurance_expiry: row.insurance_expiry ?? "",
        notes: row.notes ?? "",
      });
      setSelected({});
      toast.info(
        "Ficha actual consultada. No confirma el resultado de un envío anterior.",
      );
    });
  const prepare = (event: React.FormEvent) => {
    event.preventDefault();
    if (lock.current || blocked || !record || receipt) return;
    try {
      begin()();
      const changes: Record<string, unknown> = {};
      for (const field of administrativeFields)
        if (selected[field])
          changes[field] =
            field === "year"
              ? Number(draft[field])
              : field === "insurance_expiry" || field === "notes"
                ? draft[field] || null
                : draft[field].trim();
      setReview({
        expected_revision: pending?.expected_revision ?? record.edit_revision,
        changes: readAdministrativePatch(changes),
      });
    } catch {
      setError(
        "Selecciona al menos un campo y revisa sus valores. Año1900–2100 y notas de hasta5.000caracteres.",
      );
    }
  };
  const send = () => {
    if (!review) return;
    const intent = review;
    void run(async (guard) => {
      guard();
      const saved = pendingVehicleChange(user!.id, vehicleId);
      if (
        saved
          ? !pending ||
            saved.request_key !== pending.request_key ||
            saved.expected_revision !== intent.expected_revision
          : !!pending
      )
        throw Error("Clave cambiada");
      if (
        !saved &&
        active.current.record?.edit_revision !== intent.expected_revision
      )
        throw Error("Ficha cambiada");
      const key =
        saved ??
        reserveVehicleChange(user!.id, vehicleId, intent.expected_revision);
      setPending(key);
      setLookupKey(key.request_key);
      setReview(null);
      setReceipt(null);
      const value = await applyVehicleChange(
        user!.id,
        vehicleId,
        key.request_key,
        intent,
      );
      guard();
      setReceipt(value);
      toast.info(
        "Comprobante original del cambio verificado. La ficha actual se consulta por separado.",
      );
    });
  };
  const lookup = () =>
    run(async (guard) => {
      const key = uuid(pending?.request_key ?? lookupKey.trim());
      abort.current?.abort();
      abort.current = new AbortController();
      setReceipt(null);
      const value = await lookupVehicleChange(
        user!.id,
        vehicleId,
        key,
        abort.current.signal,
      );
      guard();
      setReceipt(value);
      toast.info("Comprobante original consultado sin reenviar el cambio.");
    });
  const reset = () => {
    setPending(null);
    setReceipt(null);
    setRecord(null);
    setLookupKey("");
    setDraft(empty());
    setSelected({});
    setRetireOpen(false);
    setArchiveOpen(false);
    setPrepared(false);
    setReviewed(false);
  };
  const retire = () => {
    try {
      begin()();
      if (!receipt || active.current.receipt !== receipt) throw Error();
      if (pending) retireVehicleChange(receipt);
      sequence.current++;
      reset();
      toast.info(
        "Recordatorio local retirado. El historial del servidor se conserva.",
      );
    } catch {
      setError(
        "No se pudo retirar el recordatorio. Revisa el comprobante y la clave vigente.",
      );
    }
  };
  const download = () => {
    try {
      const owner = begin();
      const key = active.current.pending;
      if (!key) throw Error();
      const bound = JSON.stringify(key);
      const guard = () => {
        owner();
        if (
          JSON.stringify(pendingVehicleChange(user!.id, vehicleId)) !== bound ||
          JSON.stringify(active.current.pending) !== bound
        )
          throw Error("Clave cambiada");
      };
      guard();
      downloadLocalEvidence(
        JSON.stringify(key, null, 2) + "\n",
        "application/json",
        "delivery360-clave-cambio-vehiculo.json",
        guard,
      );
      setPrepared(true);
      toast.info("Archivo preparado. Comprueba que quedó guardado en privado.");
    } catch {
      setError(
        "No se pudo preparar el archivo de clave. Revisa tu sesión y conserva el original.",
      );
    }
  };
  const archive = () => {
    try {
      begin()();
      if (
        !pending ||
        !prepared ||
        !reviewed ||
        active.current.pending !== pending
      )
        throw Error();
      retireReviewedVehicleChange(pending, true);
      sequence.current++;
      reset();
      toast.info(
        "Referencia archivada solo en esta pestaña. No cancela ni demuestra el resultado del cambio.",
      );
    } catch {
      setError(
        "No se pudo archivar la referencia. Se conserva la clave anterior.",
      );
    }
  };
  return (
    <main className={styles.page}>
      <OperationsHeader
        icon={ShieldCheck}
        eyebrow="Flota · cambios con comprobante"
        title="Edición administrativa verificable"
        description="Selecciona campos, revisa la ficha y conserva una clave para consultar el resultado original cuando se pierda la respuesta."
      />
      <Link
        className={styles.link}
        href={`/manager/fleet/vehicles/${encodeURIComponent(vehicleId)}`}
      >
        Volver a la ficha habitual
      </Link>
      <p className="rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-950">
        Modelo, año y seguro requieren vehículo sin asignación. El servidor
        comprobará la revisión y las reglas de flota. El comprobante es
        histórico; no acredita estado actual. El borrador no se conserva al
        recargar.
      </p>
      <section
        className={`${styles.panel} space-y-4 p-5`}
        aria-label="Consulta del cambio"
      >
        <SectionHeading
          icon={ClipboardCheck}
          title={
            pending ? "Intento conservado" : "Consultar un comprobante original"
          }
          description="Cuenta, vehículo y clave deben corresponder. Consultar no modifica el inventario."
        />
        {pending ? (
          <>
            <p
              className="break-all font-mono text-sm"
              data-testid="vehicle-change-key"
            >
              {pending.request_key}
            </p>
            <p className="break-all text-xs">
              Revisión conservada: {pending.expected_revision}
            </p>
          </>
        ) : (
          <label className="block text-sm font-medium">
            Clave de cambio a consultar
            <input
              className={styles.field}
              value={lookupKey}
              disabled={busy || blocked}
              onChange={(e) => setLookupKey(e.target.value)}
            />
          </label>
        )}
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            className={styles.primaryButton}
            disabled={busy || blocked || !(pending || lookupKey.trim())}
            onClick={() => void lookup()}
          >
            Consultar comprobante del cambio
          </button>
          {pending && (
            <button
              type="button"
              className={styles.button}
              disabled={busy || blocked}
              onClick={download}
            >
              Descargar clave del cambio
            </button>
          )}
          {pending && !receipt && (
            <button
              type="button"
              className={styles.button}
              disabled={busy || blocked}
              onClick={() => {
                setPrepared(false);
                setReviewed(false);
                setArchiveOpen(true);
              }}
            >
              Revisar archivo de referencia local
            </button>
          )}
        </div>
        {pending && (
          <p className="text-sm text-amber-900">
            Un reintento conserva esta clave y revisión. Vuelve a seleccionar
            exactamente los campos y valores originales; no se reenvían al
            recargar o consultar.
          </p>
        )}
      </section>
      <button
        type="button"
        className={styles.button}
        disabled={busy || blocked}
        onClick={() => void load()}
      >
        Consultar ficha actual para edición
      </button>
      {record && (
        <section
          className={`${styles.panel} space-y-2 p-5`}
          aria-label="Ficha actual consultada"
        >
          <h2 className="font-semibold text-indigo-950">
            Ficha actual consultada
          </h2>
          <p>
            {record.plate} · {record.type} · {record.status}
          </p>
          <p className="break-all font-mono text-xs">
            Revisión: {record.edit_revision}
          </p>
          <p className="text-sm text-slate-600">
            Esta lectura es independiente del comprobante y puede cambiar
            después.
          </p>
        </section>
      )}
      {busy && (
        <p role="status" className="rounded-xl bg-blue-50 p-4">
          Verificando el cambio administrativo…
        </p>
      )}
      {record && !receipt && !blocked && (
        <form className={`${styles.panel} space-y-4 p-5`} onSubmit={prepare}>
          <SectionHeading
            icon={ShieldCheck}
            title="Campos administrativos"
            description="Solo se enviarán los campos seleccionados. No se cambian placa, tipo, estado ni asignaciones."
          />
          <div className="grid gap-4 sm:grid-cols-2">
            {administrativeFields.map((field) => (
              <div
                className="space-y-2 rounded-xl border border-violet-100 bg-violet-50/40 p-3"
                key={field}
              >
                <label className="flex items-center gap-2 text-sm font-semibold">
                  <input
                    type="checkbox"
                    checked={!!selected[field]}
                    disabled={busy}
                    onChange={(e) =>
                      setSelected((s) => ({ ...s, [field]: e.target.checked }))
                    }
                  />
                  Modificar {names[field]}
                </label>
                <label className="block text-sm">
                  Valor de {names[field]}
                  {field === "notes" ? (
                    <textarea
                      aria-label={`Valor de ${names[field]}`}
                      className={styles.field}
                      value={draft[field]}
                      maxLength={5000}
                      disabled={busy || !selected[field]}
                      onChange={(e) =>
                        setDraft((s) => ({ ...s, [field]: e.target.value }))
                      }
                    />
                  ) : (
                    <input
                      aria-label={`Valor de ${names[field]}`}
                      className={styles.field}
                      type={
                        field === "year"
                          ? "number"
                          : field === "insurance_expiry"
                            ? "date"
                            : "text"
                      }
                      step={field === "year" ? "any" : undefined}
                      value={draft[field]}
                      maxLength={
                        field === "model"
                          ? 100
                          : field === "color"
                            ? 50
                            : undefined
                      }
                      disabled={busy || !selected[field]}
                      onChange={(e) =>
                        setDraft((s) => ({ ...s, [field]: e.target.value }))
                      }
                    />
                  )}
                </label>
              </div>
            ))}
          </div>
          <button
            className={styles.primaryButton}
            disabled={busy}
            type="submit"
          >
            {pending
              ? "Revisar reintento del cambio"
              : "Revisar cambio con clave nueva"}
          </button>
        </form>
      )}
      {receipt && !blocked && (
        <section
          className={`${styles.panel} space-y-4 p-5`}
          data-testid="vehicle-change-receipt"
        >
          <h2 className="font-semibold text-indigo-950">
            Comprobante original del cambio
          </h2>
          <p className="break-all font-mono text-xs">
            {receipt.request_key} · UTC {receipt.created_at}
          </p>
          <div className="grid gap-4 sm:grid-cols-2">
            {(["before", "after"] as const).map((side) => (
              <div key={side} className="rounded-xl bg-slate-50 p-4">
                <h3 className="font-semibold">
                  {side === "before"
                    ? "Antes del cambio"
                    : "Después del cambio original"}
                </h3>
                <dl className="space-y-2 text-sm">
                  {administrativeFields.map((k) => (
                    <div key={k}>
                      <dt className="font-medium">{names[k]}</dt>
                      <dd className="break-words">
                        {receipt.original[side][k] ?? "Sin valor"}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            ))}
          </div>
          <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-950">
            Puede corresponder a un vehículo editado o eliminado después.
            Consultar la ficha actual es una lectura separada.
          </p>
          <button
            type="button"
            className={styles.button}
            disabled={busy}
            onClick={() => setRetireOpen(true)}
          >
            Preparar otro cambio administrativo
          </button>
        </section>
      )}
      <Dialog
        open={!!review}
        onOpenChange={(v) => {
          if (!v && !busy) setReview(null);
        }}
      >
        <DialogContent className="max-h-[90dvh] overflow-y-auto rounded-2xl sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Confirmar cambio administrativo</DialogTitle>
            <DialogDescription>
              La clave y revisión identifican esta solicitud. Se conservará el
              original, aunque el inventario cambie después.
            </DialogDescription>
          </DialogHeader>
          {review && (
            <>
              <p className="break-all text-xs">
                Revisión: {review.expected_revision}
              </p>
              <dl className="space-y-2 text-sm">
                {Object.entries(review.changes).map(([k, v]) => (
                  <div key={k}>
                    <dt className="font-semibold">
                      {names[k as AdministrativeField]}
                    </dt>
                    <dd className="break-words">{v ?? "Sin valor"}</dd>
                  </div>
                ))}
              </dl>
            </>
          )}
          <DialogFooter className="flex-col gap-2 sm:flex-col">
            <button
              className={styles.primaryButton}
              disabled={busy}
              onClick={send}
            >
              Confirmar envío del cambio
            </button>
            <button
              className={styles.button}
              disabled={busy}
              onClick={() => setReview(null)}
            >
              Volver a revisar
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={retireOpen} onOpenChange={setRetireOpen}>
        <DialogContent className="rounded-2xl">
          <DialogHeader>
            <DialogTitle>Retirar recordatorio confirmado</DialogTitle>
            <DialogDescription>
              Solo se retirará la clave de esta pestaña. El comprobante y los
              cambios del servidor se conservan. Para otro envío deberás
              consultar la ficha actual.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <button
              className={styles.button}
              onClick={() => setRetireOpen(false)}
            >
              Conservar recordatorio
            </button>
            <button className={styles.primaryButton} onClick={retire}>
              Retirar clave del cambio confirmado
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={archiveOpen} onOpenChange={setArchiveOpen}>
        <DialogContent className="max-h-[90dvh] overflow-y-auto rounded-2xl">
          <DialogHeader>
            <DialogTitle>Archivar referencia sin comprobante</DialogTitle>
            <DialogDescription>
              El intento podría confirmarse después. Archivar no cancela,
              revierte ni demuestra que haya fallado. Guarda su clave y revisa
              el resultado con un responsable antes de continuar.
            </DialogDescription>
          </DialogHeader>
          <button className={styles.button} onClick={download}>
            Preparar archivo privado de referencia
          </button>
          {prepared && (
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={reviewed}
                onChange={(e) => setReviewed(e.target.checked)}
              />
              <span>
                He guardado el archivo y revisado el resultado con un
                responsable.
              </span>
            </label>
          )}
          <DialogFooter>
            <button
              className={styles.button}
              onClick={() => setArchiveOpen(false)}
            >
              Conservar intento
            </button>
            <button
              className={styles.primaryButton}
              disabled={!prepared || !reviewed}
              onClick={archive}
            >
              Archivar solo referencia local
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog
        open={!!error}
        onOpenChange={(v) => {
          if (!v) setError("");
        }}
      >
        <DialogContent className="rounded-2xl">
          <DialogHeader>
            <DialogTitle>Revisar cambio administrativo</DialogTitle>
            <DialogDescription>{error}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <button
              className={styles.primaryButton}
              onClick={() => setError("")}
            >
              Entendido
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </main>
  );
}
