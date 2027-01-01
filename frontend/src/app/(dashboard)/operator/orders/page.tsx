"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { toast } from "sonner";
import {
  Package,
  Search,
  RefreshCw,
  AlertCircle,
  ArrowRight,
} from "lucide-react";
import {
  getCredentialGeneration,
  onCredentialsChanged,
} from "@/lib/auth-session";
import { ORDER_STATUSES } from "@/lib/operational-catalog";
import { deliveryDate } from "@/lib/delivery-detail";
import { orderInstant } from "@/lib/operator-order-detail";
import { useOperatorOrderPage } from "@/hooks/useOperatorOrderPage";
import { useOperatorOrderAccess } from "@/hooks/useOperatorOrderAccess";
import { AssignmentReminderNotice } from "@/components/orders/AssignmentReminderNotice";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { OrderReadControl } from "@/components/orders/OrderReadControl";
import { DeliveryReadDialog } from "@/components/operations/DeliveryReadDialog";
import { OrderPriceAmount } from "@/components/orders/OperationalOrderPrice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const ALLOWED_ROLES = ["SUPERADMIN", "GERENTE", "OPERADOR"];
const PAGE_SIZES = [20, 40, 50, 100];
const statusColor = (status: string) => {
  switch (status) {
    case "ENTREGADO":
      return "border-emerald-200 bg-emerald-50 text-emerald-800";
    case "ASIGNADO":
      return "border-indigo-200 bg-indigo-50 text-indigo-800";
    case "EN_RECOLECCION":
    case "RECOLECTADO":
      return "border-violet-200 bg-violet-50 text-violet-800";
    case "EN_RUTA":
      return "border-blue-200 bg-blue-50 text-blue-800";
    case "PENDIENTE":
      return "border-amber-200 bg-amber-50 text-amber-900";
    case "FALLIDO":
      return "border-rose-200 bg-rose-50 text-rose-800";
    default:
      return "border-slate-200 bg-slate-100 text-slate-700";
  }
};

export default function OperatorOrdersPage() {
  const generation = useSyncExternalStore(
    onCredentialsChanged,
    getCredentialGeneration,
    () => 0,
  );
  return (
    <ManagerPageBoundary scope="operator-order-catalog" roles={ALLOWED_ROLES}>
      <SessionOrdersPage key={generation} />
    </ManagerPageBoundary>
  );
}

function SessionOrdersPage() {
  const access = useOperatorOrderAccess();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("ALL");
  const [limit, setLimit] = useState(20);
  const read = useOperatorOrderPage({ search, status, limit });
  const data = read.snapshot;
  const total = data?.total ?? 0;
  const size = data?.limit ?? 20;
  const offset = data?.offset ?? 0;
  const rows = data?.items ?? [];
  const page = Math.floor(offset / size) + 1;
  const pages = Math.max(1, Math.ceil(total / size));
  const lastOffset = total ? Math.floor((total - 1) / size) * size : 0;
  useEffect(() => {
    if (read.notice) toast.info(read.notice, { position: "bottom-right" });
  }, [read.notice]);
  const go = (next: number) => {
    if (!read.blocked && data) void read.load({ ...data.query, offset: next });
  };
  return (
    <div className="min-h-screen bg-slate-50 p-4 sm:p-6">
      <DeliveryReadDialog
        title="Revisa la consulta de órdenes"
        message={read.message}
        close={read.closeMessage}
      />
      <div className="mx-auto max-w-7xl space-y-5">
        {!read.accessDenied && <AssignmentReminderNotice guard={access.assignment} onReview={id => access.openAssignment(id, true)}/>}
        {!read.accessDenied && (access.cancellation.error || access.cancellation.entries.length > 0) && <section aria-label="Cancelaciones pendientes del operador" className="space-y-3 rounded-2xl border border-amber-200 bg-gradient-to-br from-amber-50 to-white p-4 text-sm text-amber-950">
          <p>{access.cancellation.error ?? "Hay cancelaciones pendientes de revisión. Las órdenes afectadas no permiten iniciar otra asignación; solicita su revisión a Gerencia."}</p>
          <Button type="button" variant="outline" className="h-auto min-h-10 whitespace-normal" onClick={access.refresh}>Verificar cancelaciones</Button>
        </section>}
        <header className="flex flex-col gap-4 rounded-2xl border border-blue-200 bg-gradient-to-br from-blue-50 via-white to-cyan-50 p-5 shadow-sm md:flex-row md:items-center md:justify-between">
          <div className="min-w-0 space-y-2">
            <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-blue-700">
              <Package aria-hidden="true" className="h-4 w-4 shrink-0" />{" "}
              Operaciones · Pedidos
            </p>
            <h1 className="text-2xl font-bold text-slate-950">
              Gestión de Órdenes
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed text-slate-600">
              Consulta paginada del servidor. Precios registrados en USD y
              fechas de Venezuela; los cobros se verifican por separado.
            </p>
          </div>
          <Button
            variant="outline"
            className="w-full shrink-0 gap-2 bg-white sm:w-auto"
            disabled={read.loading || read.waiting}
            onClick={() => void read.refresh()}
          >
            <RefreshCw
              aria-hidden="true"
              className={`h-4 w-4 shrink-0 ${read.loading ? "animate-spin" : ""}`}
            />
            {read.loading ? "Consultando…" : "Actualizar"}
          </Button>
        </header>
        <OrderReadControl busy={read.loading} cancel={read.cancel} waitSeconds={read.waitSeconds} />
        <form
          aria-label="Filtros de órdenes"
          onSubmit={(e) => {
            e.preventDefault();
            if (!read.loading && !read.waiting) void read.apply();
          }}
          className="space-y-4 rounded-2xl border border-blue-100 border-l-4 border-l-blue-500 bg-white p-5 shadow-sm"
        >
          <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_12rem_10rem]">
            <label className="min-w-0 space-y-2 text-sm font-medium text-slate-700">
              <span>Búsqueda en el servidor</span>
              <div className="relative">
                <Search
                  aria-hidden="true"
                  className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400"
                />
                <Input
                  value={search}
                  maxLength={200}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="ID, referencia, cliente o dirección"
                  className="min-w-0 bg-white pl-9"
                  disabled={read.loading || read.waiting}
                />
              </div>
            </label>
            <label className="space-y-2 text-sm font-medium text-slate-700">
              <span>Estado en el servidor</span>
              <select
                aria-label="Estado en el servidor"
                className="h-10 w-full rounded-md border border-slate-200 bg-white px-3"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                disabled={read.loading || read.waiting}
              >
                <option value="ALL">Todos los estados</option>
                {ORDER_STATUSES.map((value) => (
                  <option key={value} value={value}>
                    {value.replaceAll("_", " ")}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-2 text-sm font-medium text-slate-700">
              <span>Filas por página</span>
              <select
                aria-label="Filas por página"
                className="h-10 w-full rounded-md border border-slate-200 bg-white px-3"
                value={limit}
                onChange={(e) => setLimit(Number(e.target.value))}
                disabled={read.loading || read.waiting}
              >
                {PAGE_SIZES.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <Button
              type="submit"
              className="bg-blue-600 hover:bg-blue-700"
              disabled={read.loading || read.waiting}
            >
              Consultar filtros
            </Button>
            <p className="text-sm text-slate-600">
              Los cambios se consultan al pulsar el botón. No se filtra solo la
              página visible.
            </p>
          </div>
        </form>
        <section
          aria-label="Consulta confirmada"
          aria-busy={read.loading}
          className="space-y-4"
        >
          <div className="space-y-2 rounded-2xl border border-blue-100 bg-gradient-to-r from-blue-50 to-emerald-50 p-5 text-sm text-blue-950">
            {data ? (
              <>
                <p className="font-bold">
                  {total} {total === 1 ? "orden" : "órdenes"} en la consulta ·{" "}
                  {rows.length} en esta página
                </p>
                <p>
                  Estado consultado:{" "}
                  {data.query.status === "ALL" ? "Todos" : data.query.status} ·
                  Búsqueda consultada: {data.query.search || "Sin búsqueda"} ·{" "}
                  {size} filas por página
                </p>
                <p>
                  {rows.length
                    ? `Mostrando ${offset + 1}–${offset + rows.length} de ${total}`
                    : "Sin filas en esta página"}{" "}
                  ·{" "}
                  {offset > lastOffset
                    ? "Página fuera de rango"
                    : `Página ${page} de ${pages}`}
                </p>
              </>
            ) : (
              <p className="font-semibold">
                {read.loading
                  ? "Consultando órdenes…"
                  : "Sin consulta confirmada"}
              </p>
            )}
            {read.dirty && (
              <p className="font-medium text-amber-900">
                Hay filtros sin consultar. La página visible corresponde a la
                consulta anterior.
              </p>
            )}
            {read.error && (
              <div className="space-y-2">
                <p className="font-medium text-amber-900">
                  {data
                    ? "La página visible es la última confirmada; no se pudo actualizar la consulta."
                    : "Consulta no disponible"}
                </p>
                <Button
                  variant="outline"
                  disabled={read.loading || read.waiting}
                  onClick={() => void read.retry()}
                >
                  Reintentar
                </Button>
              </div>
            )}
            <p className="text-xs text-slate-600">
              Cada página es una lectura independiente; las órdenes pueden
              cambiar entre consultas.
            </p>
          </div>
          <div
            className="hidden grid-cols-[1fr_1fr_1.2fr_1fr_1fr_9rem] gap-4 px-5 text-xs font-bold uppercase tracking-wide text-slate-500 lg:grid"
            aria-hidden="true"
          >
            <span>Orden</span>
            <span>Estado</span>
            <span>Cliente</span>
            <span>Precio registrado</span>
            <span>Fecha en Venezuela</span>
            <span>Acciones</span>
          </div>
          {rows.map((order) => {
            const reference = order.external_id || order.id.slice(0, 8);
            const assignmentEntry = access.entry(order, read.blocked);
            return (
              <article
                key={order.id}
                aria-label={`Orden ${reference}`}
                className="grid min-w-0 gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-shadow hover:shadow-md lg:grid-cols-[1fr_1fr_1.2fr_1fr_1fr_9rem] lg:items-center"
              >
                <div className="min-w-0">
                  <p className="text-xs font-medium uppercase text-blue-600 lg:hidden">
                    Orden
                  </p>
                  <p className="break-words font-mono text-sm font-bold text-slate-950">
                    #{reference}
                  </p>
                </div>
                <div className="min-w-0">
                  <Badge
                    className={`${statusColor(order.status)} whitespace-normal border text-xs`}
                  >
                    {order.status.replaceAll("_", " ")}
                  </Badge>
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium text-slate-500 lg:hidden">
                    Cliente
                  </p>
                  <p className="break-words text-sm font-medium text-slate-900">
                    {order.customer_name || "Sin nombre registrado"}
                  </p>
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium text-slate-500 lg:hidden">
                    Precio registrado · USD
                  </p>
                  <OrderPriceAmount order={order} />
                </div>
                <div className="min-w-0 text-sm text-slate-600">
                  <p className="text-xs font-medium text-slate-500 lg:hidden">
                    Fecha en Venezuela
                  </p>
                  {deliveryDate(orderInstant(order.created_at))}
                </div>
                <div className="flex min-w-0 flex-col gap-2">
                  <Button
                    variant="outline"
                    className="h-auto min-h-10 w-full gap-2 whitespace-normal border-blue-200 text-blue-700 hover:bg-blue-50"
                    disabled={read.blocked}
                    aria-label={`Ver detalle ${reference}`}
                    onClick={() => { if (!read.blocked) access.openDetail(order.id); }}
                  >
                    Ver detalle <ArrowRight aria-hidden="true" className="h-4 w-4 shrink-0"/>
                  </Button>
                  {assignmentEntry && <Button
                    variant="outline"
                    className="h-auto min-h-10 w-full whitespace-normal border-violet-200 text-violet-800 hover:bg-violet-50"
                    aria-label={`${assignmentEntry === "review" ? "Revisar asignación" : "Asignar orden"} ${reference}`}
                    onClick={() => { if (!read.blocked) access.openAssignment(order.id, assignmentEntry === "review"); }}
                  >
                    {assignmentEntry === "review" ? "Revisar asignación" : "Asignar"}
                  </Button>}
                </div>
                {order.assignment_review && (
                  <p className="flex min-w-0 items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950 lg:col-span-6">
                    <AlertCircle
                      aria-hidden="true"
                      className="mt-0.5 h-4 w-4 shrink-0"
                    />
                    {order.assignment_review}
                  </p>
                )}
              </article>
            );
          })}
          {!read.loading && data && !rows.length && (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-slate-600">
              <Package
                aria-hidden="true"
                className="mx-auto mb-3 h-10 w-10 text-blue-300"
              />
              <p className="font-semibold">
                {total === 0
                  ? "No se encontraron órdenes"
                  : "No hay filas en esta página"}
              </p>
              <p className="mt-2 text-sm">
                Puedes consultar otros filtros o volver a la primera página.
              </p>
            </div>
          )}
        </section>
        <nav
          aria-label="Páginas de órdenes"
          className="flex flex-wrap items-center gap-2 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <Button
            variant="outline"
            disabled={read.blocked || offset === 0}
            onClick={() => go(0)}
          >
            Primera
          </Button>
          <Button
            variant="outline"
            disabled={read.blocked || offset === 0}
            onClick={() => go(Math.max(0, offset - size))}
          >
            Anterior
          </Button>
          <Button
            variant="outline"
            disabled={read.blocked || offset + size >= total}
            onClick={() => go(offset + size)}
          >
            Siguiente
          </Button>
          <Button
            variant="outline"
            disabled={read.blocked || offset === lastOffset}
            onClick={() => go(lastOffset)}
          >
            Última
          </Button>
        </nav>
      </div>
    </div>
  );
}
