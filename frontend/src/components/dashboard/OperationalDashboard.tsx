"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import DashboardCalendar from "./DashboardCalendar";
import {
  Activity,
  Download,
  AlertCircle,
  CheckCircle,
  Clock,
  Loader2,
  Package,
  RefreshCw,
  Users,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { operationStyles } from "@/components/operations/OperationsUI";
import { downloadDashboardReport } from "@/lib/dashboard-report";
import { dashboardActivityCSV } from "@/lib/dashboard-export";
import { downloadCSV } from "@/lib/csv-export";
import { useOperationalDashboard } from "@/hooks/useOperationalDashboard";
import type { DashboardMode } from "@/services/operational-dashboard.service";

const integer = (value: number) => value.toLocaleString("es-VE");
const measurement = (value: number | null, suffix: string) =>
  value === null
    ? "Sin datos"
    : `${value.toLocaleString("es-VE", { maximumFractionDigits: 1 })}${suffix}`;

export default function OperationalDashboard({
  mode,
}: {
  mode: DashboardMode;
}) {
  const [days, setDays] = useState(7);
  const { allowed, data, loading, error, refresh, currentSnapshot } = useOperationalDashboard(
    mode,
    days,
  );
  const [dismissedError, setDismissedError] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const panelError = error ?? downloadError;
  useEffect(() => setDismissedError(false), [panelError]);
  useEffect(() => setDownloadError(null), [data]);
  const exportActivity = () => {
    try {
      const snapshot = currentSnapshot();
      const rows = dashboardActivityCSV(snapshot);
      if (currentSnapshot() !== snapshot) throw Error("Consulta cambiada");
      downloadCSV(rows, `actividad_${mode}`);
      setDownloadError(null);
    } catch { setDownloadError("No se pudo preparar el CSV. Actualiza el panel y vuelve a intentarlo."); }
  };
  const exportReport = () => {
    try {
      const snapshot = currentSnapshot();
      downloadDashboardReport(snapshot, mode, () => currentSnapshot() === snapshot);
      setDownloadError(null);
    } catch { setDownloadError("No se pudo preparar el resumen. Actualiza el panel y vuelve a intentarlo."); }
  };
  if (!allowed)
    return (
      <div role="status" className="p-8">
        Este panel requiere acceso operativo autorizado.
      </div>
    );
  const summary = data?.summary;
  const cards = summary
    ? [
        {
          label: "Pedidos creados",
          value: integer(summary.orders_created),
          help: "En el período seleccionado",
          icon: Package,
        },
        {
          label: "Entregas completadas",
          value: integer(summary.completed_deliveries),
          help: "Por fecha de finalización",
          icon: CheckCircle,
        },
        {
          label: "SLA conocido",
          value: measurement(summary.sla_percent, "%"),
          help: `${integer(summary.sla_known_count)} resultados conocidos · ${integer(summary.sla_unknown_count)} sin dato`,
          icon: Activity,
        },
        {
          label: "Repartidores conectados",
          value: integer(summary.riders_online),
          help: "Estado actual reportado",
          icon: Users,
        },
        {
          label: "Pedidos pendientes",
          value: integer(summary.pending_orders),
          help: "Total actual, sin límite de lista",
          icon: Clock,
        },
        {
          label: "Alertas abiertas",
          value: integer(summary.open_alerts),
          help: "Abiertas o reconocidas",
          icon: AlertCircle,
        },
        {
          label: "Entregas en curso",
          value: integer(summary.active_deliveries),
          help: `${integer(summary.in_progress_orders)} pedidos en proceso`,
          icon: Package,
        },
        {
          label: "Repartidores disponibles",
          value: integer(summary.available_riders),
          help: "Conectados y con estado activo",
          icon: Users,
        },
        {
          label: "Turnos en curso",
          value: integer(summary.active_shifts),
          help: "Entrada registrada y sin salida",
          icon: Clock,
        },
      ]
    : [];
  const max = data
    ? Math.max(
        1,
        ...data.series.map((item) =>
          Math.max(item.orders_created, item.completed_deliveries),
        ),
      )
    : 1;

  return (
    <main className={operationStyles.page}>
      <header className="flex min-w-0 flex-wrap items-center justify-between gap-4 rounded-2xl bg-gradient-to-br from-slate-900 via-blue-950 to-indigo-900 p-6 text-white shadow-sm">
        <div>
          <h1 className="text-2xl font-bold text-white">
            {mode === "manager" ? "Panel General" : "Panel de Operador"}
          </h1>
          <p className="text-sm text-blue-100">
            Actividad operativa y resultados registrados
          </p>
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-3">
          <label className="text-sm">
            Período{" "}
            <select
              aria-label="Período"
              value={days}
              onChange={(event) => setDays(Number(event.target.value))}
              className="ml-2 rounded-lg border border-blue-100 bg-white p-2 text-slate-900"
            >
              <option value={1}>Hoy</option>
              <option value={7}>Últimos 7 días</option>
              <option value={30}>Últimos 30 días</option>
            </select>
          </label>
          <Button className="text-slate-900" variant="outline" onClick={refresh} disabled={loading}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Actualizar
          </Button>
          <Button className="bg-white text-blue-900 hover:bg-blue-50" onClick={exportActivity} disabled={!data || loading || !!error}>
            <Download aria-hidden="true" className="mr-2 h-4 w-4" />Descargar actividad CSV
          </Button>
          <Button className="bg-blue-100 text-blue-950 hover:bg-blue-50" onClick={exportReport} disabled={!data || loading || !!error}>
            <Download aria-hidden="true" className="mr-2 h-4 w-4" />Descargar resumen JSON
          </Button>
        </div>
      </header>
      {loading && (
        <div role="status" aria-live="polite" className="flex items-center gap-3 rounded-xl border border-blue-100 bg-blue-50 p-8 text-blue-900">
          <Loader2 className="h-5 w-5 animate-spin" />
          Consultando métricas...
        </div>
      )}
      {panelError && dismissedError && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-900">{panelError}<button type="button" className="ml-3 underline" onClick={() => setDismissedError(false)}>Ver aviso</button></div>}
      <Dialog open={!!panelError && !dismissedError} onOpenChange={open => { if (!open) setDismissedError(true); }}>
        <DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-xl sm:max-w-md">
          <DialogHeader><DialogTitle className="pr-6 leading-6">{downloadError ? "No se pudo preparar la descarga" : "No se pudo cargar el panel"}</DialogTitle><DialogDescription asChild><p role="alert">{panelError}</p></DialogDescription></DialogHeader>
          <DialogFooter className="gap-2"><Button variant="outline" onClick={() => setDismissedError(true)}>Volver</Button><Button onClick={refresh} disabled={loading}>Actualizar</Button></DialogFooter>
        </DialogContent>
      </Dialog>
      {data && summary && (
        <>
          <p className="text-sm text-slate-500">
            Última consulta:{" "}
            {new Date(data.generated_at).toLocaleString("es-VE", {
              timeZone: data.timezone,
            })}{" "}
            · Calendario: {data.timezone}
          </p>
          <DashboardCalendar period={data} />
          <p className="rounded-xl border border-blue-100 bg-blue-50 p-3 text-sm text-blue-950">El CSV incluye la actividad diaria del período consultado. Pedidos y entregas son cohortes distintas; no incluye importes, destinos ni ubicaciones.</p>
          <p className="rounded-xl border border-indigo-100 bg-indigo-50 p-3 text-sm text-indigo-950">El resumen JSON separa la actividad del período y el estado actual. Incluye solo agregados: sin identidades, destinos, ubicaciones ni importes. Puedes adjuntarlo a una revisión; no acredita aceptación.</p>
          <section
            aria-label="Indicadores operativos"
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
          >
            {cards.map(({ label, value, help, icon: Icon }, index) => (
              <Card key={label} className={`min-w-0 rounded-2xl shadow-sm ${["border-blue-200 bg-blue-50/60", "border-indigo-200 bg-indigo-50/60", "border-emerald-200 bg-emerald-50/60"][index % 3]}`}>
                <CardHeader className="flex flex-row items-center justify-between pb-2">
                  <CardTitle className="text-sm font-medium">{label}</CardTitle>
                  <Icon className="h-4 w-4 text-blue-600" />
                </CardHeader>
                <CardContent>
                  <p className="text-2xl font-bold" data-testid={label}>
                    {value}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">{help}</p>
                </CardContent>
              </Card>
            ))}
          </section>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Actividad diaria</CardTitle>
              <p className="text-sm text-slate-500">
                Pedidos por fecha de creación y entregas por fecha de
                finalización. Son cohortes distintas.
              </p>
            </CardHeader>
            <CardContent className="overflow-x-auto" tabIndex={0}>
              <table aria-label="Actividad diaria" className="w-full text-sm">
                <thead>
                  <tr className="border-b text-left">
                    <th className="py-2">Fecha</th>
                    <th>Pedidos creados</th>
                    <th>Entregas completadas</th>
                    <th aria-label="Comparación visual" />
                  </tr>
                </thead>
                <tbody>
                  {data.series.map((item) => (
                    <tr key={item.date} className="border-b last:border-0">
                      <td className="py-3">{item.date}</td>
                      <td>{integer(item.orders_created)}</td>
                      <td>{integer(item.completed_deliveries)}</td>
                      <td className="min-w-24 w-1/3 py-2" aria-hidden="true">
                        <div
                          className="mb-1 h-2 rounded bg-blue-500"
                          style={{
                            width: `${(item.orders_created / max) * 100}%`,
                          }}
                        />
                        <div
                          className="h-2 rounded bg-emerald-500"
                          style={{
                            width: `${(item.completed_deliveries / max) * 100}%`,
                          }}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
          <p className="text-sm text-slate-600">
            Duración media registrada:{" "}
            <strong>{measurement(summary.avg_delivery_minutes, " min")}</strong>{" "}
            · {integer(summary.valid_duration_count)} entregas con duración
            válida.
          </p>
          {mode === "operator" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">
                    Pendientes y asignados
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {data.pending_orders.length === 0 ? (
                    <p className="text-sm text-slate-500">
                      No hay pedidos en esta cola.
                    </p>
                  ) : (
                    <ul className="divide-y">
                      {data.pending_orders.map((order) => (
                        <li key={order.id} className="py-3">
                          <p className="font-medium">
                            {order.number || "Sin referencia externa"} ·{" "}
                            {order.status}
                          </p>
                          <p className="text-sm text-slate-600">
                            {order.address}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                  {data.queue_truncated && (
                    <p className="text-sm text-slate-500 mt-3">
                      Se muestran los primeros 20. Consulta la lista de pedidos
                      para ver más.
                    </p>
                  )}
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">
                    Ubicaciones recientes
                  </CardTitle>
                  <p className="text-sm text-slate-500">
                    Reportes válidos de los últimos cinco minutos
                  </p>
                </CardHeader>
                <CardContent>
                  <p className="text-2xl font-bold">
                    {data.riders_online.length}
                    {data.positions_truncated ? "+" : ""}
                  </p>
                  <p className="text-sm text-slate-500">
                    Ubicaciones disponibles en esta consulta
                  </p>
                </CardContent>
              </Card>
            </div>
          )}
          <nav
            aria-label="Accesos operativos"
            className="flex flex-wrap gap-4 text-sm text-blue-700"
          >
            <Link
              href={
                mode === "manager"
                  ? "/manager/operations/orders"
                  : "/operator/orders"
              }
            >
              Gestionar pedidos
            </Link>
            {mode === "manager" && (
              <>
                <Link href="/manager/operations/live-map">
                  Mapa de operaciones
                </Link>
                <Link href="/manager/financial/resumen">
                  Consultar Finanzas
                </Link>
                <Link href="/manager/fleet/riders">Repartidores</Link>
                <Link href="/manager/financial/reports">Reportes</Link>
              </>
            )}
            {mode === "operator" && (
              <>
                <Link href="/operator/deliveries">Gestionar entregas</Link>
                <Link href="/operator/live-map">Mapa de operaciones</Link>
                <Link href="/operator/alerts">Consultar alertas</Link>
              </>
            )}
          </nav>
        </>
      )}
    </main>
  );
}
