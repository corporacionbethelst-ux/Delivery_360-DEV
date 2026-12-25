"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { ClipboardList, Download, Filter } from "lucide-react";
import {
  OperationsHeader,
  SectionHeading,
  operationStyles as styles,
} from "@/components/operations/OperationsUI";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  useCancellableFleetRead,
  type FleetReadLease,
} from "@/hooks/useCancellableFleetRead";
import { useLocalReviewTask } from "@/hooks/useLocalReviewTask";
import { downloadLocalEvidence } from "@/lib/local-evidence-export";
import { toast } from "@/lib/feedback";
import { fleetReadFailure } from "@/lib/fleet-read-failure";
import {
  inventoryTypes,
  inventoryStatuses,
  inventoryQuery,
  inventorySummary,
  inventoryCSV,
  type InventoryQuery,
  type InventoryPage,
} from "@/lib/vehicle-inventory";
import { fetchInventory } from "@/services/vehicle-inventory-snapshot.service";
const initial: InventoryQuery = {
  type: null,
  status: null,
  search: "",
  available_only: false,
};
const labels = {
  total: "Vehículos de la selección",
  active: "Activos",
  maintenance: "En mantenimiento",
  inactive: "Dados de baja",
  available: "Disponibles",
  insurance_expired: "Seguro vencido",
  insurance_missing: "Sin fecha de seguro",
};
export function VehicleInventorySnapshot() {
  const begin = useLocalReviewTask();
  const reads = useCancellableFleetRead();
  const { busy } = reads;
  const [draft, setDraft] = useState<InventoryQuery>(initial),
    [page, setPage] = useState<InventoryPage | null>(null),
    [history, setHistory] = useState<(string | null)[]>([null]),
    [index, setIndex] = useState(0),
    [error, setError] = useState("");
  const live = useRef({ page, draft, index, history });
  live.current = { page, draft, index, history };
  const change = (value: Partial<InventoryQuery>) => {
    reads.cancel();
    setDraft((v) => ({ ...v, ...value }));
    setPage(null);
    setHistory([null]);
    setIndex(0);
  };
  const read = async (position: string | null = null, target = 0) => {
    if (reads.isPending()) return;
    let guard: (() => void) | undefined;
    let lease: FleetReadLease | null = null;
    try {
      const owner = begin(),
        query = inventoryQuery(live.current.draft),
        bound = JSON.stringify(query);
      owner();
      lease = reads.start(() => {
        try {
          owner();
          setError(
            "La consulta superó los 30 segundos. Puedes consultar de nuevo; no se reintentó automáticamente.",
          );
        } catch {}
      });
      if (!lease) return;
      const current = lease;
      guard = () => {
        owner();
        current.assertCurrent();
        if (JSON.stringify(inventoryQuery(live.current.draft)) !== bound)
          throw Error("Consulta cambiada");
      };
      guard();
      setPage(null);
      setError("");
      const value = await fetchInventory(query, position, current.signal);
      guard();
      setPage(value);
      setIndex(target);
      setHistory((old) => [...old.slice(0, target), position]);
      toast.info(
        "Inventario consultado. Cada página corresponde a su propio instante de lectura.",
      );
    } catch (error) {
      try {
        guard?.();
        setError(fleetReadFailure(error, "inventario"));
      } catch {}
    } finally {
      lease?.finish();
    }
  };
  const cancelRead = () => {
    if (reads.cancel())
      toast.info(
        "Consulta cancelada en esta pantalla. Puedes consultar de nuevo cuando quieras.",
      );
  };
  const save = (format: "json" | "csv") => {
    try {
      const owner = begin(),
        value = live.current.page;
      if (!value || busy) throw Error();
      const guard = () => {
        owner();
        if (live.current.page !== value || reads.isPending())
          throw Error("Consulta cambiada");
      };
      guard();
      const content =
        format === "json"
          ? JSON.stringify(inventorySummary(value), null, 2) + "\n"
          : inventoryCSV(value);
      downloadLocalEvidence(
        content,
        format === "json" ? "application/json" : "text/csv;charset=utf-8",
        "delivery360-resumen-inventario." + format,
        guard,
      );
      toast.info("Resumen preparado. Conserva el archivo en privado.");
    } catch {
      setError(
        "No se pudo preparar el resumen. Consulta de nuevo con tu sesión vigente.",
      );
    }
  };
  return (
    <main className={`${styles.page} pb-40 sm:pb-40`}>
      <OperationsHeader
        icon={ClipboardList}
        eyebrow="Flota · Inventario completo"
        title="Inventario de vehículos verificable"
        description="Totales de toda la selección y páginas acotadas, consultados juntos. Los cambios del inventario se gestionan desde la ficha habitual."
      />
      <Link href="/manager/fleet/vehicles" className={styles.link}>
        Volver a la gestión de vehículos
      </Link>
      <section
        className={`${styles.panel} space-y-4 p-5`}
        aria-label="Filtros del inventario"
      >
        <SectionHeading
          icon={Filter}
          title="Selecciona el inventario"
          description="Cambiar un filtro retira los resultados anteriores. Consultar no modifica vehículos ni asignaciones."
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm font-semibold">
            Buscar placa o modelo
            <input
              aria-label="Buscar placa o modelo"
              className={styles.field}
              maxLength={100}
              value={draft.search}
              disabled={busy}
              onChange={(e) => change({ search: e.target.value })}
            />
          </label>
          <label className="text-sm font-semibold">
            Tipo de vehículo
            <select
              aria-label="Tipo de vehículo"
              className={styles.field}
              value={draft.type ?? ""}
              disabled={busy}
              onChange={(e) => change({ type: e.target.value || null })}
            >
              <option value="">Todos los tipos</option>
              {inventoryTypes.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label className="text-sm font-semibold">
            Estado del vehículo
            <select
              aria-label="Estado del vehículo"
              className={styles.field}
              value={draft.status ?? ""}
              disabled={busy}
              onChange={(e) => change({ status: e.target.value || null })}
            >
              <option value="">Todos los estados</option>
              {inventoryStatuses.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm font-semibold">
            <input
              type="checkbox"
              checked={draft.available_only}
              disabled={busy}
              onChange={(e) => change({ available_only: e.target.checked })}
            />
            Solo disponibles según ambos vínculos
          </label>
        </div>
        <button
          className={styles.primaryButton}
          disabled={busy}
          onClick={() => void read()}
        >
          Consultar inventario completo
        </button>
        {busy && (
          <button type="button" className={styles.button} onClick={cancelRead}>
            Cancelar consulta
          </button>
        )}
      </section>
      {busy && (
        <p role="status" className="rounded-xl bg-blue-50 p-4">
          Consultando totales y página… Puedes cancelar la espera. Límite: 30
          segundos.
        </p>
      )}
      {page && (
        <section className="space-y-5" aria-label="Resultado del inventario">
          <p className="rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-950">
            Consultado UTC {page.generated_at}. Los totales abarcan todos los
            vehículos de la selección; las filas muestran una página. Cada
            consulta puede observar cambios posteriores. No es una foto
            congelada de todas las páginas.
          </p>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(page.counts).map(([key, value], i) => (
              <article
                key={key}
                className={`rounded-2xl border p-4 shadow-sm ${i % 3 === 0 ? "border-blue-200 bg-blue-50" : i % 3 === 1 ? "border-emerald-200 bg-emerald-50" : "border-amber-200 bg-amber-50"}`}
              >
                <h2 className="text-sm font-medium">
                  {labels[key as keyof typeof labels]}
                </h2>
                <p
                  className="mt-2 text-3xl font-bold text-slate-900"
                  data-testid={"count-" + key}
                >
                  {value}
                </p>
              </article>
            ))}
          </div>
          <div className={`${styles.panel} space-y-3 p-5`}>
            <SectionHeading
              icon={Download}
              title="Resumen privado de esta consulta"
              description="Incluye totales y alcance, sin placas, nombres, texto de búsqueda ni cursores. No exporta un listado completo ni acredita aceptación."
            />
            <div className="flex flex-wrap gap-3">
              <button
                className={styles.button}
                onClick={() => save("json")}
                disabled={busy}
              >
                Descargar resumen JSON
              </button>
              <button
                className={styles.button}
                onClick={() => save("csv")}
                disabled={busy}
              >
                Descargar resumen CSV
              </button>
            </div>
          </div>
          <div className={`${styles.panel} space-y-4 p-5`}>
            <h2 className="font-semibold text-indigo-950">
              Vehículos · página {index + 1}
            </h2>
            <p className="text-sm text-slate-600">
              {page.items.length} filas en esta página · {page.counts.total}{" "}
              vehículos en toda la selección.
            </p>
            {page.items.length === 0 ? (
              <p>No hay filas para esta página y selección.</p>
            ) : (
              <div className="grid gap-3 lg:grid-cols-2">
                {page.items.map((v) => (
                  <article
                    key={v.id}
                    className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4"
                  >
                    <h3 className="break-all text-lg font-bold text-blue-950">
                      {v.plate}
                    </h3>
                    <p className="break-words text-sm">
                      {v.type} · {v.model} · {v.color} · {v.year}
                    </p>
                    <p className="text-sm">
                      Estado: {v.status} ·{" "}
                      {v.available ? "Disponible" : "Sin disponibilidad"}
                    </p>
                    <p className="text-sm">
                      Seguro: {v.insurance_expiry ?? "Sin fecha registrada"}
                    </p>
                    <Link
                      className={styles.link}
                      href={
                        "/manager/fleet/vehicles/" + encodeURIComponent(v.id)
                      }
                    >
                      Abrir ficha de {v.plate}
                    </Link>
                  </article>
                ))}
              </div>
            )}
            <div className="flex flex-wrap gap-3">
              <button
                className={styles.button}
                disabled={busy || index === 0}
                onClick={() => void read(history[index - 1], index - 1)}
              >
                Página anterior
              </button>
              <button
                className={styles.primaryButton}
                disabled={busy || !page.next_cursor}
                onClick={() => void read(page.next_cursor, index + 1)}
              >
                Página siguiente
              </button>
            </div>
          </div>
        </section>
      )}
      <Dialog
        open={!!error}
        onOpenChange={(v) => {
          if (!v) setError("");
        }}
      >
        <DialogContent className="rounded-2xl">
          <DialogHeader>
            <DialogTitle>Revisar consulta de inventario</DialogTitle>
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
