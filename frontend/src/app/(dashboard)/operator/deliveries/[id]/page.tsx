"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  MapPin,
  RefreshCw,
  Truck,
  Clock,
  Navigation,
  User,
  ShieldCheck,
} from "lucide-react";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { LinkedDeliveryOrderPrice } from "@/components/orders/OperationalOrderPrice";
import { DeliveryReadDialog } from "@/components/operations/DeliveryReadDialog";
import {
  OperationsHeader,
  OperationNotice,
  OperationPill,
  SectionHeading,
  operationStyles,
} from "@/components/operations/OperationsUI";
import { useDeliveryDetail } from "@/hooks/useDeliveryDetail";
import { deliveryDate } from "@/lib/delivery-detail";
import { deliveryDuration } from "@/lib/delivery-catalog";

export default function DeliveryDetailPage() {
  const params = useParams() as { id?: string };
  return (
    <ManagerPageBoundary
      scope={`operator-delivery:${params.id ?? ""}`}
      roles={["SUPERADMIN", "GERENTE", "OPERADOR"]}
    >
      <DeliveryDetailContent id={params.id ?? ""} />
    </ManagerPageBoundary>
  );
}
function DeliveryDetailContent({ id }: { id: string }) {
  const read = useDeliveryDetail(id),
    row = read.data;
  const [modal, setModal] = useState<string | null>(null);
  useEffect(() => {
    if (read.error) setModal(read.error);
  }, [read.error]);
  return (
    <main className={operationStyles.page}>
      <Link className={operationStyles.link} href="/operator/deliveries">
        <ArrowLeft aria-hidden="true" className="h-4 w-4" />
        Volver al listado
      </Link>
      <OperationsHeader
        title="Detalle de entrega"
        icon={Truck}
        description={
          <p>
            Lectura operativa consultada. Fechas de Venezuela; la asistencia y
            los pagos se verifican por separado.
          </p>
        }
        actions={
          <button
            className={operationStyles.button}
            disabled={read.loading}
            onClick={() => void read.load()}
          >
            <RefreshCw
              aria-hidden="true"
              className={`h-4 w-4 ${read.loading ? "animate-spin" : ""}`}
            />
            Actualizar entrega
          </button>
        }
      />
      {read.loading && (
        <OperationNotice role="status">Consultando entrega…</OperationNotice>
      )}
      {read.error && (
        <OperationNotice tone="warning">
          <p>
            {row
              ? "Se conserva la última lectura confirmada; puede haber cambiado."
              : "No hay una lectura disponible para mostrar. Un fallo de consulta no demuestra que la entrega no exista."}
          </p>
          <button
            className={operationStyles.button}
            disabled={read.loading}
            onClick={() => void read.load()}
          >
            Reintentar consulta
          </button>
        </OperationNotice>
      )}
      {row && (
        <section
          aria-label="Entrega consultada"
          aria-busy={read.loading}
          className="min-w-0 space-y-5"
        >
          <div
            className={`${operationStyles.panel} space-y-3 border-blue-200 bg-gradient-to-br from-blue-50 via-white to-emerald-50 p-5`}
          >
            <SectionHeading
              icon={ShieldCheck}
              title={row.reference || "Referencia no informada"}
              description="Identidad comprobada de la entrega consultada."
            />
            <p className="break-all text-xs text-slate-500">
              ID entrega: {row.id}
            </p>
            <p className="break-all text-xs text-slate-500">
              ID orden: {row.order}
            </p>
            <OperationPill
              tone={
                row.status === "COMPLETADA"
                  ? "emerald"
                  : row.status === "FALLIDA"
                    ? "rose"
                    : "blue"
              }
            >
              {row.status || "Estado no informado"}
            </OperationPill>
          </div>
          <div className="grid min-w-0 gap-5 lg:grid-cols-3">
            <div className="min-w-0 space-y-5 lg:col-span-2">
              <section
                className={`${operationStyles.panel} space-y-4 p-5`}
                aria-label="Cliente y asignación"
              >
                <SectionHeading icon={User} title="Cliente y repartidor" />
                <Field
                  label="Cliente"
                  value={row.customer || "Cliente no informado"}
                />
                <Field
                  label="Repartidor"
                  value={
                    row.riderId
                      ? row.riderName || "Nombre no informado"
                      : "Sin asignar"
                  }
                />
                {row.riderId && (
                  <p className="break-all text-xs text-slate-500">
                    ID repartidor: {row.riderId}
                  </p>
                )}
                <Field
                  label="Medio indicado en la orden"
                  value={row.paymentMethod || "No informado"}
                />
                <p className="text-xs text-slate-500">
                  El medio indicado no confirma un cobro.
                </p>
              </section>
              <section
                className={`${operationStyles.panel} space-y-4 p-5`}
                aria-label="Ruta consultada"
              >
                <SectionHeading icon={MapPin} title="Ruta registrada" />
                <Field
                  label="Origen"
                  value={row.pickup || "Origen no disponible"}
                />
                <Field
                  label="Destino"
                  value={row.destination || "Dirección no disponible"}
                />
                {row.position ? (
                  <>
                    <p className="text-sm text-slate-600">
                      Última ubicación informada: {row.position.lat},{" "}
                      {row.position.lng}
                    </p>
                    <p className="text-xs text-slate-500">
                      Fecha de ubicación: {deliveryDate(row.positionAt)}. No
                      acredita ubicación actual.
                    </p>
                    <a
                      className={operationStyles.link}
                      href={`https://www.google.com/maps?q=${row.position.lat},${row.position.lng}`}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      <Navigation aria-hidden="true" className="h-4 w-4" />
                      Abrir ubicación informada
                    </a>
                  </>
                ) : (
                  <p className="text-sm text-slate-500">
                    Ubicación no disponible o incompleta.
                  </p>
                )}
              </section>
              <section
                className={`${operationStyles.panel} space-y-4 p-5`}
                aria-label="Tiempos de la entrega"
              >
                <SectionHeading icon={Clock} title="Tiempos y servicio" />
                <Field
                  label="Inicio en Venezuela"
                  value={deliveryDate(row.started)}
                />
                <Field
                  label="Cierre en Venezuela"
                  value={deliveryDate(row.completed)}
                />
                <Field label="Duración" value={deliveryDuration(row)} />
                <Field
                  label="SLA"
                  value={
                    row.sla === null
                      ? "SLA no informado"
                      : row.sla
                        ? "Cumple SLA"
                        : "Fuera de SLA"
                  }
                />
              </section>
            </div>
            <div className="min-w-0 space-y-5">
              <LinkedDeliveryOrderPrice
                key={`${row.id}:${row.order}`}
                orderId={row.order}
                deliveryId={row.id}
              />
              <OperationNotice>
                El operador consulta y coordina. Los cambios operativos se
                realizan desde el flujo autorizado del repartidor.
              </OperationNotice>
            </div>
          </div>
        </section>
      )}
      <DeliveryReadDialog message={modal} close={() => setModal(null)} />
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
