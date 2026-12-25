"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { Download, Filter, MapPin } from "lucide-react";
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
import {
  zoneQuery,
  zoneCSV,
  zoneSummary,
  type ZoneQuery,
  type ZonePage,
} from "@/lib/zone-directory";
import { fetchZoneDirectory } from "@/services/zone-directory.service";
const initial: ZoneQuery = { active: null, priority: null, search: "" };
const labels = {
  total: "Zonas de la selección",
  active: "Activas",
  inactive: "Inactivas",
  priority: "Prioritarias",
  with_center: "Con centro geográfico válido",
};
export function ZoneDirectorySnapshot() {
  const begin = useLocalReviewTask(),
    reads = useCancellableFleetRead(),
    { busy } = reads;
  const [draft, setDraft] = useState<ZoneQuery>(initial),
    [page, setPage] = useState<ZonePage | null>(null),
    [error, setError] = useState("");
  const live = useRef({ draft, page });
  live.current = { draft, page };
  const change = (value: Partial<ZoneQuery>) => {
    reads.cancel();
    setDraft((v) => ({ ...v, ...value }));
    setPage(null);
  };
  const read = async (offset = 0) => {
    if (reads.isPending()) return;
    let guard: (() => void) | undefined,
      lease: FleetReadLease | null = null;
    try {
      const owner = begin(),
        query = zoneQuery(live.current.draft),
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
        if (JSON.stringify(zoneQuery(live.current.draft)) !== bound)
          throw Error("Consulta cambiada");
      };
      guard();
      setPage(null);
      setError("");
      const result = await fetchZoneDirectory(query, offset, current.signal);
      guard();
      setPage(result);
      toast.info(
        "Zonas consultadas. Cada página corresponde a su propio instante de lectura.",
      );
    } catch {
      try {
        guard?.();
        setError(
          "No se pudo verificar el directorio de zonas. Revisa los filtros y tu sesión antes de consultar de nuevo.",
        );
      } catch {}
    } finally {
      lease?.finish();
    }
  };
  const cancel = () => {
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
      downloadLocalEvidence(
        format === "json"
          ? JSON.stringify(zoneSummary(value), null, 2) + "\n"
          : zoneCSV(value),
        format === "json" ? "application/json" : "text/csv;charset=utf-8",
        "delivery360-resumen-zonas." + format,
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
        icon={MapPin}
        eyebrow="Flota · Zonas completas"
        title="Directorio completo de zonas"
        description="Totales de toda la selección, páginas acotadas y métricas consultadas juntas. La gestión y las tarifas permanecen en sus fichas habituales."
      />
      <Link href="/manager/fleet/zones" className={styles.link}>
        Volver a la gestión de zonas
      </Link>
      <section
        className={`${styles.panel} space-y-4 p-5`}
        aria-label="Filtros del directorio de zonas"
      >
        <SectionHeading
          icon={Filter}
          title="Selecciona las zonas"
          description="Cambiar un filtro retira los resultados anteriores. Consultar no modifica zonas, repartidores ni órdenes."
        />
        <div className="grid gap-4 sm:grid-cols-3">
          <label className="text-sm font-semibold">
            Buscar nombre o código
            <input
              className={styles.field}
              aria-label="Buscar nombre o código"
              value={draft.search}
              maxLength={100}
              disabled={busy}
              onChange={(e) => change({ search: e.target.value })}
            />
          </label>
          {(
            [
              ["active", "Estado de la zona"],
              ["priority", "Prioridad de la zona"],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="text-sm font-semibold">
              {label}
              <select
                className={styles.field}
                aria-label={label}
                disabled={busy}
                value={draft[key] === null ? "" : String(draft[key])}
                onChange={(e) =>
                  change({
                    [key]:
                      e.target.value === "" ? null : e.target.value === "true",
                  })
                }
              >
                <option value="">Todas</option>
                <option value="true">
                  {key === "active" ? "Activas" : "Prioritarias"}
                </option>
                <option value="false">
                  {key === "active" ? "Inactivas" : "Sin prioridad"}
                </option>
              </select>
            </label>
          ))}
        </div>
        <button
          className={styles.primaryButton}
          disabled={busy}
          onClick={() => void read()}
        >
          Consultar directorio completo
        </button>
        {busy && (
          <button className={styles.button} onClick={cancel}>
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
        <section
          className="space-y-5"
          aria-label="Resultado del directorio de zonas"
        >
          <p className="rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-950">
            Consultado UTC {page.generated_at}. Los totales abarcan todas las
            zonas de la selección; las filas muestran una página. Cada consulta
            puede observar cambios posteriores. No es una foto congelada de
            todas las páginas.
          </p>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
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
                  data-testid={"zone-count-" + key}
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
              description="Totales y alcance, sin nombres, códigos, identidades, búsqueda ni importes. No es un listado completo ni acredita aceptación."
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
              Zonas · página {Math.floor(page.offset / page.limit) + 1}
            </h2>
            <p className="text-sm text-slate-600">
              {page.items.length} filas en esta página · {page.counts.total}{" "}
              zonas en toda la selección.
            </p>
            <p className="text-sm text-slate-600">
              Las métricas muestran vínculos directos con la zona. Las
              referencias históricas por nombre o código se revisan en la ficha
              habitual. Un vínculo no acredita presencia física, disponibilidad
              ni capacidad de entrega.
            </p>
            {!page.items.length && (
              <p>
                No hay filas para esta página y selección. Puedes consultar
                desde el inicio.
              </p>
            )}
            <div className="grid gap-3 lg:grid-cols-2">
              {page.items.map((v) => (
                <article
                  key={v.id}
                  className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4"
                >
                  <h3 className="break-words text-lg font-bold text-blue-950">
                    {v.name}
                  </h3>
                  <p className="break-all text-sm">Código: {v.code}</p>
                  <p className="text-sm">
                    {v.is_active ? "Activa" : "Inactiva"} ·{" "}
                    {v.is_priority ? "Prioritaria" : "Sin prioridad"}
                  </p>
                  <p className="text-sm">
                    {v.has_center
                      ? "Centro válido registrado"
                      : "Sin centro geográfico válido"}
                  </p>
                  <p className="text-sm">
                    Repartidores con vínculo directo: {v.riders_count} · Órdenes
                    activas vinculadas: {v.active_orders_count}
                  </p>
                  <Link
                    className={styles.link}
                    href={"/manager/fleet/zones/" + encodeURIComponent(v.id)}
                  >
                    Abrir ficha de {v.name}
                  </Link>
                </article>
              ))}
            </div>
            <div className="flex flex-wrap gap-3">
              <button
                className={styles.button}
                disabled={busy || page.offset === 0}
                onClick={() => void read(Math.max(0, page.offset - page.limit))}
              >
                Página anterior
              </button>
              <button
                className={styles.primaryButton}
                disabled={busy || !page.has_more}
                onClick={() => void read(page.offset + page.limit)}
              >
                Página siguiente
              </button>
            </div>
          </div>
        </section>
      )}
      <Dialog
        open={!!error}
        onOpenChange={(open) => {
          if (!open) setError("");
        }}
      >
        <DialogContent className="max-h-[85dvh] overflow-y-auto rounded-2xl">
          <DialogHeader>
            <DialogTitle>Revisar consulta de zonas</DialogTitle>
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
