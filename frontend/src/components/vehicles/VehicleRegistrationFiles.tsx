"use client";
import { useRef, useState } from "react";
import { useAuthStore } from "@/stores/authStore";
import { useLocalReviewTask } from "@/hooks/useLocalReviewTask";
import { readLocalEvidence } from "@/lib/local-evidence-file";
import { parseAcceptanceJson } from "@/lib/acceptance-file";
import { downloadLocalEvidence } from "@/lib/local-evidence-export";
import {
  makeVehicleCreationKey,
  readVehicleCreationKey,
  type VehicleCreationKey,
  type VehicleCreationReceipt,
} from "@/lib/vehicle-creation-receipt";
import { operationStyles as styles } from "@/components/operations/OperationsUI";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { toast } from "@/lib/feedback";
type Current = {
  pending: VehicleCreationKey | null;
  receipt: VehicleCreationReceipt | null;
};
export function VehicleRegistrationFiles({
  pending,
  receipt,
  disabled,
  current,
  apply,
}: {
  pending: VehicleCreationKey | null;
  receipt: VehicleCreationReceipt | null;
  disabled: boolean;
  current: () => Current;
  apply: (key: VehicleCreationKey) => void;
}) {
  const user = useAuthStore((s) => s.user),
    begin = useLocalReviewTask(),
    sequence = useRef(0);
  const [reading, setReading] = useState(false),
    [preview, setPreview] = useState<VehicleCreationKey | null>(null),
    [manual, setManual] = useState(""),
    [error, setError] = useState("");
  const download = (kind: "key" | "receipt") => {
    try {
      const owner = begin();
      const selected = kind === "key" ? pending : receipt;
      const guard = () => {
        owner();
        if (
          !selected ||
          (kind === "key" ? current().pending : current().receipt) !== selected
        )
          throw Error("Selección cambiada");
      };
      guard();
      const value =
        kind === "key"
          ? pending
          : {
              schema: "delivery360.vehicle-creation-evidence",
              version: 1,
              receipt,
              authenticity_verified: false,
              current_state_verified: false,
            };
      downloadLocalEvidence(
        JSON.stringify(value, null, 2) + "\n",
        "application/json",
        kind === "key"
          ? "delivery360-clave-vehiculo.json"
          : "delivery360-comprobante-vehiculo.json",
        guard,
      );
      toast.info(
        "Archivo preparado. Comprueba que lo guardaste en un lugar privado.",
      );
    } catch {
      setError(
        "No se pudo preparar el archivo. Revisa la sesión y la clave vigente.",
      );
    }
  };
  const importFile = async (file: File) => {
    const ticket = ++sequence.current,
      previous = current().pending?.request_key;
    let guard: (() => void) | undefined;
    try {
      const owner = begin();
      guard = () => {
        owner();
        if (
          ticket !== sequence.current ||
          previous !== current().pending?.request_key
        )
          throw Error("Selección cambiada");
      };
      guard();
      setReading(true);
      setPreview(null);
      const key = readVehicleCreationKey(
        parseAcceptanceJson(await readLocalEvidence(file, guard)),
        user!.id,
      );
      guard();
      setPreview(key);
    } catch {
      try {
        guard?.();
        setError(
          "No se pudo revisar la clave. Debe pertenecer a esta cuenta, tener formato válido y ocupar hasta 64 KiB. El contenido privado se omite.",
        );
      } catch {}
    } finally {
      try {
        guard?.();
        setReading(false);
      } catch {}
    }
  };
  const useKey = () => {
    try {
      begin()();
      if (!preview) throw Error("Sin clave");
      apply(preview);
      setPreview(null);
      setManual("");
      toast.info("Clave aplicada. Consulta el comprobante explícitamente.");
    } catch {
      setError(
        "No se pudo aplicar la clave. La sesión o el recordatorio cambió; se conserva la clave anterior.",
      );
    }
  };
  return (
    <section
      className={`${styles.panel} space-y-4 p-5`}
      aria-label="Archivos del registro verificable"
    >
      <h2 className="font-semibold text-indigo-950">
        Conservar o recuperar la clave
      </h2>
      <p className="text-sm text-slate-600">
        La copia de clave contiene solo cuenta e identidad del intento. No
        incluye borrador, placa, notas ni credenciales. El comprobante completo
        sí incluye datos originales del vehículo; consérvalo en privado.
      </p>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className={styles.button}
          disabled={disabled || !pending}
          onClick={() => download("key")}
        >
          Descargar clave del vehículo
        </button>
        <button
          type="button"
          className={styles.primaryButton}
          disabled={disabled || !receipt}
          onClick={() => download("receipt")}
        >
          Descargar comprobante original JSON
        </button>
      </div>
      {!receipt && (
        <>
          <label className="block text-sm font-medium">
            Archivo de clave del vehículo
            <input
              type="file"
              accept=".json,application/json"
              disabled={disabled || reading || !!preview}
              className="mt-2 block w-full min-w-0 text-sm"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (f) void importFile(f);
              }}
            />
          </label>
          <div className="flex flex-wrap gap-3">
            <label className="block min-w-0 flex-1 text-sm font-medium">
              Clave a recuperar
              <input
                className={`${styles.field} mt-2 font-mono`}
                value={manual}
                disabled={disabled || reading || !!preview}
                maxLength={36}
                autoComplete="off"
                onChange={(e) => setManual(e.target.value)}
              />
            </label>
            <button
              type="button"
              disabled={disabled || reading || !!preview}
              className={styles.button}
              onClick={() => {
                try {
                  begin()();
                  setPreview(makeVehicleCreationKey(user!.id, manual));
                } catch {
                  setError(
                    "La clave debe ser un UUID completo de un intento de esta cuenta.",
                  );
                }
              }}
            >
              Revisar clave escrita
            </button>
          </div>
        </>
      )}
      {reading && <p role="status">Revisando clave local…</p>}
      <Dialog
        open={!!preview}
        onOpenChange={(open) => {
          if (!open) setPreview(null);
        }}
      >
        <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl">
          <DialogHeader>
            <DialogTitle className="pr-6">
              Revisar clave de vehículo
            </DialogTitle>
            <DialogDescription>
              Aplicar no consulta ni crea vehículos. La clave se conservará para
              esta cuenta, sin sustituir otro intento. Consulta después el
              comprobante.
            </DialogDescription>
          </DialogHeader>
          <p className="break-all font-mono text-sm">{preview?.request_key}</p>
          <DialogFooter className="gap-2">
            <button className={styles.button} onClick={() => setPreview(null)}>
              Conservar selección actual
            </button>
            <button className={styles.primaryButton} onClick={useKey}>
              Aplicar clave revisada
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
              Revisar archivo del vehículo
            </DialogTitle>
            <DialogDescription>{error}</DialogDescription>
          </DialogHeader>
          <button className={styles.primaryButton} onClick={() => setError("")}>
            Entendido
          </button>
        </DialogContent>
      </Dialog>
    </section>
  );
}
