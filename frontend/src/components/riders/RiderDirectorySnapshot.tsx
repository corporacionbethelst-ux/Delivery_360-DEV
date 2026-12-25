"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { Users, Download, Filter } from "lucide-react";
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
  directoryStatuses,
  directoryQuery,
  directorySummary,
  directoryCSV,
  type DirectoryQuery,
  type DirectoryPage,
} from "@/lib/rider-directory";
import { fetchRiderDirectory } from "@/services/rider-directory.service";
const initial: DirectoryQuery = {
  status: null,
  online: null,
  account_active: null,
  search: "",
};
const labels = {
  total: "Perfiles de la selección",
  active: "Estado activo",
  pending: "Pendientes",
  inactive: "Inactivos",
  busy: "Ocupados",
  suspended: "Suspendidos",
  status_unknown: "Estado sin dato",
  online: "Marcados en línea",
  online_unknown: "Conexión sin dato",
  accounts_active: "Cuentas activas",
  accounts_unknown: "Cuenta sin dato",
  order_linked: "Con vínculo a orden",
  company_linked: "Con vínculo EMPRESA",
  undated: "Sin fecha de alta",
};
const flagText = (v: boolean | null, yes: string, no: string) =>
  v === null ? "Sin dato" : v ? yes : no;
export function RiderDirectorySnapshot() {
  const begin = useLocalReviewTask();
  const reads = useCancellableFleetRead();
  const { busy } = reads;
  const [draft, setDraft] = useState<DirectoryQuery>(initial),
    [page, setPage] = useState<DirectoryPage | null>(null),
    [history, setHistory] = useState<(string | null)[]>([null]),
    [index, setIndex] = useState(0),
    [error, setError] = useState("");
  const live = useRef({ page, draft, index, history });
  live.current = { page, draft, index, history };
  const change = (value: Partial<DirectoryQuery>) => {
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
        query = directoryQuery(live.current.draft),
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
        if (JSON.stringify(directoryQuery(live.current.draft)) !== bound)
          throw Error("Consulta cambiada");
      };
      guard();
      setPage(null);
      setError("");
      const value = await fetchRiderDirectory(query, position, current.signal);
      guard();
      setPage(value);
      setIndex(target);
      setHistory((old) => [...old.slice(0, target), position]);
      toast.info(
        "Directorio consultado. Cada página corresponde a su propio instante de lectura.",
      );
    } catch (error) {
      try {
        guard?.();
        setError(fleetReadFailure(error, "directorio"));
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
          ? JSON.stringify(directorySummary(value), null, 2) + "\n"
          : directoryCSV(value);
      downloadLocalEvidence(
        content,
        format === "json" ? "application/json" : "text/csv;charset=utf-8",
        "delivery360-resumen-directorio." + format,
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
        icon={Users}
        eyebrow="Flota · Directorio completo"
        title="Directorio operativo de repartidores"
        description="Totales completos y perfiles acotados para revisar estados y vínculos registrados, sin cargar saldos, contactos o GPS."
      />
      <Link href="/manager/fleet/riders" className={styles.link}>
        Volver a la gestión de repartidores
      </Link>
      <section
        className={`${styles.panel} space-y-4 p-5`}
        aria-label="Filtros del directorio"
      >
        <SectionHeading
          icon={Filter}
          title="Selecciona el directorio"
          description="Cambiar un filtro retira los resultados anteriores. Consultar no modifica repartidores ni asignaciones."
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm font-semibold">
            Buscar por nombre
            <input
              aria-label="Buscar por nombre"
              className={styles.field}
              maxLength={100}
              value={draft.search}
              disabled={busy}
              onChange={(e) => change({ search: e.target.value })}
            />
          </label>
          <label className="text-sm font-semibold">
            Estado registrado
            <select
              aria-label="Estado registrado"
              className={styles.field}
              value={draft.status ?? ""}
              disabled={busy}
              onChange={(e) => change({ status: e.target.value || null })}
            >
              <option value="">Todos los estados</option>
              {directoryStatuses.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label className="text-sm font-semibold">
            Conexión registrada
            <select
              aria-label="Conexión registrada"
              className={styles.field}
              value={draft.online === null ? "" : String(draft.online)}
              disabled={busy}
              onChange={(e) =>
                change({
                  online:
                    e.target.value === "" ? null : e.target.value === "true",
                })
              }
            >
              <option value="">Todos los registros</option>
              <option value="true">Marcados en línea</option>
              <option value="false">Marcados fuera de línea</option>
            </select>
          </label>
          <label className="text-sm font-semibold">
            Cuenta activa registrada
            <select
              aria-label="Cuenta activa registrada"
              className={styles.field}
              value={
                draft.account_active === null
                  ? ""
                  : String(draft.account_active)
              }
              disabled={busy}
              onChange={(e) =>
                change({
                  account_active:
                    e.target.value === "" ? null : e.target.value === "true",
                })
              }
            >
              <option value="">Todas las cuentas</option>
              <option value="true">Activas</option>
              <option value="false">Inactivas</option>
            </select>
          </label>
        </div>
        <button
          className={styles.primaryButton}
          disabled={busy}
          onClick={() => void read()}
        >
          Consultar directorio completo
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
        <section className="space-y-5" aria-label="Resultado del directorio">
          <p className="rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-950">
            Consultado UTC {page.generated_at}. Los totales abarcan todos los
            repartidores de la selección; las filas muestran una página. Cada
            consulta puede observar cambios posteriores. No es una foto
            congelada de todas las páginas.
          </p>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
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
                  data-testid={"directory-count-" + key}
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
              description="Incluye totales y alcance, sin nombres, IDs, contactos, saldos, GPS, texto de búsqueda ni cursores. No exporta un listado completo ni acredita elegibilidad o aceptación."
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
              Perfiles · página {index + 1}
            </h2>
            <p className="text-sm text-slate-600">
              {page.items.length} filas en esta página · {page.counts.total}{" "}
              repartidores en toda la selección.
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
                    <h3 className="break-words text-lg font-bold text-blue-950">
                      {v.full_name.trim() || "Sin nombre registrado"}
                    </h3>
                    <p className="text-sm">Estado: {v.status ?? "Sin dato"}</p>
                    <p className="text-sm">
                      Conexión:{" "}
                      {flagText(
                        v.is_online,
                        "marcada en línea",
                        "marcada fuera de línea",
                      )}
                    </p>
                    <p className="text-sm">
                      Cuenta: {flagText(v.account_active, "activa", "inactiva")}
                    </p>
                    <p className="text-sm">
                      {v.order_linked
                        ? "Con vínculo a orden registrado"
                        : "Sin vínculo a orden registrado"}{" "}
                      ·{" "}
                      {v.company_linked
                        ? "Con vínculo EMPRESA registrado"
                        : "Sin vínculo EMPRESA registrado"}
                    </p>
                    {v.undated && (
                      <p className="text-sm text-amber-900">
                        Sin fecha de alta registrada
                      </p>
                    )}
                    <Link
                      className={styles.link}
                      href={"/manager/fleet/riders/" + encodeURIComponent(v.id)}
                    >
                      Abrir perfil de{" "}
                      {v.full_name.trim() || "repartidor sin nombre"}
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
            <DialogTitle>Revisar consulta de directorio</DialogTitle>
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
