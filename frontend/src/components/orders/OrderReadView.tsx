"use client";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowLeft,
  Package,
  RefreshCw,
  User,
  MapPin,
  Bike,
  Clock,
  ArrowRight,
  Phone,
} from "lucide-react";
import {
  OperationsHeader,
  OperationNotice,
  OperationPill,
  SectionHeading,
  operationStyles,
} from "@/components/operations/OperationsUI";
import { DeliveryReadDialog } from "@/components/operations/DeliveryReadDialog";
import {
  OrderPriceSummary,
  OrderPriceItems,
} from "@/components/orders/OperationalOrderPrice";
import { useOrderDetail } from "@/hooks/useOrderDetail";
import { orderPhase } from "@/lib/operator-order-detail";
import { deliveryDate } from "@/lib/delivery-detail";
export function OrderReadView({
  read,
  mode = "operator",
  children,
  actions,
  busy = false,
}: {
  read: ReturnType<typeof useOrderDetail>;
  mode?: "operator" | "manager";
  children?: ReactNode;
  actions?: ReactNode;
  busy?: boolean;
}) {
  const row = read.data;
  const [modal, setModal] = useState<string | null>(null);
  useEffect(() => {
    if (read.error) setModal(read.error);
  }, [read.error]);
  return (
    <main className={operationStyles.page}>
      <Link
        className={operationStyles.link}
        href={
          mode === "manager" ? "/manager/operations/orders" : "/operator/orders"
        }
      >
        <ArrowLeft aria-hidden="true" className="h-4 w-4" />
        Volver al listado
      </Link>
      <OperationsHeader
        title="Detalle de Orden"
        eyebrow="Operaciones · Órdenes"
        icon={Package}
        description={
          <p>
            Consulta operativa verificada. Fechas de Venezuela; precios, cobros
            y ganancias se revisan por separado.
          </p>
        }
        actions={
          <>
            {actions}
            <button
              className={operationStyles.button}
              disabled={read.loading || busy}
              onClick={() => void read.load()}
            >
              <RefreshCw
                aria-hidden="true"
                className={`h-4 w-4 ${read.loading ? "animate-spin" : ""}`}
              />
              Actualizar orden
            </button>
          </>
        }
      />
      {read.loading && (
        <OperationNotice role="status">Consultando orden…</OperationNotice>
      )}
      {read.error && (
        <OperationNotice tone="warning">
          <p>
            {row
              ? "Se conserva la última lectura confirmada; la orden puede haber cambiado."
              : "No hay una lectura disponible. Un fallo de consulta no demuestra que la orden no exista."}
          </p>
          <button
            className={operationStyles.button}
            disabled={read.loading || busy}
            onClick={() => void read.load()}
          >
            Reintentar
          </button>
        </OperationNotice>
      )}
      {row && (
        <section
          aria-label="Orden consultada"
          aria-busy={read.loading}
          className="min-w-0 space-y-5"
        >
          <div
            className={`${operationStyles.panel} space-y-3 border-blue-200 bg-gradient-to-br from-blue-50 via-white to-emerald-50 p-5`}
          >
            <SectionHeading
              icon={Package}
              title={row.reference || "Referencia no informada"}
            />
            <p className="break-all text-xs text-slate-500">
              ID orden: {row.id}
            </p>
            <OperationPill
              tone={
                row.status === "ENTREGADO"
                  ? "emerald"
                  : row.status === "FALLIDO"
                    ? "rose"
                    : "blue"
              }
            >
              {row.status || "Estado no informado"}
            </OperationPill>
            <p className="text-sm text-slate-600">
              {orderPhase(row.status ?? "")}
            </p>
          </div>
          <div className="grid min-w-0 gap-5 lg:grid-cols-3">
            <div className="min-w-0 space-y-5 lg:col-span-2">
              <section
                aria-label="Cliente de la orden"
                className={`${operationStyles.panel} space-y-4 p-5`}
              >
                <SectionHeading icon={User} title="Cliente" />
                <Field
                  label="Nombre"
                  value={row.customer || "Cliente no disponible"}
                />
                <Field
                  label="Medio indicado en la orden"
                  value={row.payment || "No informado"}
                />
                <p className="text-xs text-slate-500">
                  El medio indicado no acredita cobro.
                </p>
                {row.phone && /^[+\d(). -]{3,30}$/.test(row.phone) && (
                  <a className={operationStyles.link} href={`tel:${row.phone}`}>
                    <Phone aria-hidden="true" className="h-4 w-4" />
                    Llamar al cliente
                  </a>
                )}
              </section>
              <section
                aria-label="Ruta de la orden"
                className={`${operationStyles.panel} space-y-4 p-5`}
              >
                <SectionHeading icon={MapPin} title="Ruta de Entrega" />
                <Field
                  label="Recogida"
                  value={row.pickup || "Dirección de recogida no disponible"}
                />
                <Field
                  label="Entrega"
                  value={row.destination || "Dirección no disponible"}
                />
              </section>
              <OrderPriceItems order={row.priceOrder} />
            </div>
            <div className="min-w-0 space-y-5">
              <OrderPriceSummary order={row.priceOrder} />
              <section
                aria-label="Asignación consultada"
                className={`${operationStyles.panel} space-y-4 border-emerald-200 bg-gradient-to-br from-emerald-50 to-white p-5`}
              >
                <SectionHeading icon={Bike} title="Repartidor" tone="emerald" />
                <Field
                  label="Asignación registrada"
                  value={
                    row.riderId
                      ? row.riderName || "Repartidor sin nombre informado"
                      : "Sin asignar"
                  }
                />
                {row.riderId && (
                  <>
                    <p className="break-all text-xs text-slate-500">
                      ID repartidor: {row.riderId}
                    </p>
                    <Link
                      className={operationStyles.link}
                      href={
                        mode === "manager"
                          ? "/manager/operations/live-map"
                          : "/operator/live-map"
                      }
                    >
                      Consultar mapa operativo
                      <ArrowRight aria-hidden="true" className="h-4 w-4" />
                    </Link>
                    <p className="text-xs text-slate-500">
                      El mapa muestra las posiciones informadas disponibles, sin
                      confirmar presencia actual.
                    </p>
                  </>
                )}
                {row.deliveryId && (
                  <Link
                    className={operationStyles.link}
                    href={`/operator/deliveries/${encodeURIComponent(row.deliveryId)}`}
                  >
                    Ver entrega vinculada
                    <ArrowRight aria-hidden="true" className="h-4 w-4" />
                  </Link>
                )}
              </section>
              <section
                className={`${operationStyles.panel} space-y-4 p-5`}
                aria-label="Fechas registradas"
              >
                <SectionHeading icon={Clock} title="Historial" />
                <Field
                  label="Creada en Venezuela"
                  value={deliveryDate(row.created)}
                />
                <Field
                  label="Actualizada en Venezuela"
                  value={deliveryDate(row.updated)}
                />
                <p className="text-xs text-slate-500">
                  Fechas registradas de la orden; no representan un historial
                  completo de eventos.
                </p>
              </section>
            </div>
          </div>
        </section>
      )}
      {row && children}
      <DeliveryReadDialog
        title="Revisa la consulta de órdenes"
        message={modal}
        close={() => setModal(null)}
      />
    </main>
  );
}
function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0 space-y-1">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="break-words text-sm font-semibold text-slate-900">
        {value}
      </p>
    </div>
  );
}
