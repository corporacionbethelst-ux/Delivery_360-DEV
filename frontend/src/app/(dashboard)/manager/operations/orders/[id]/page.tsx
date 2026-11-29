"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Edit, MapPin } from "lucide-react";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { OrderReadView } from "@/components/orders/OrderReadView";
import { ManagerAssignment } from "@/components/orders/ManagerAssignment";
import { CustomerRefundsPanel } from "@/components/orders/CustomerRefundsPanel";
import { CustomerCollectionsPanel } from "@/components/orders/CustomerCollectionsPanel";
import { OrderCurrencyQuotePanel } from "@/components/orders/OrderCurrencyQuotePanel";
import {
  operationStyles,
  SectionHeading,
} from "@/components/operations/OperationsUI";
import { useOrderDetail } from "@/hooks/useOrderDetail";
import { coordinates } from "@/lib/manager-order-assignment";
export default function OrderDetailManagerPage() {
  const params = useParams() as { id?: string };
  return (
    <ManagerPageBoundary scope={`manager-order:${params.id ?? ""}`}>
      <Content id={params.id ?? ""} />
    </ManagerPageBoundary>
  );
}
function Content({ id }: { id: string }) {
  const read = useOrderDetail(id),
    row = read.data;
  const [busy, setBusy] = useState(false);
  const canEdit =
    row &&
    !read.error &&
    !read.loading &&
    !busy &&
    ["PENDIENTE", "ASIGNADO"].includes(row.status ?? "");
  const pickup = row
      ? coordinates(row.priceOrder.pickup_lat, row.priceOrder.pickup_lng)
      : null,
    destination = row
      ? coordinates(row.priceOrder.delivery_lat, row.priceOrder.delivery_lng)
      : null;
  const assigned = row?.priceOrder.assigned_rider ?? row?.priceOrder.rider;
  const vehicle =
    assigned &&
    "vehicle_type" in assigned &&
    typeof assigned.vehicle_type === "string"
      ? assigned.vehicle_type.trim() || "No informado"
      : "No informado";
  return (
    <OrderReadView
      mode="manager"
      read={read}
      busy={busy}
      actions={
        canEdit ? (
          <Link
            className={operationStyles.button}
            href={`/manager/operations/orders/${encodeURIComponent(row.id)}/edit`}
          >
            <Edit aria-hidden="true" className="h-4 w-4" />
            Editar Orden
          </Link>
        ) : null
      }
    >
      {row && (
        <div className="min-w-0 space-y-5">
          <ManagerAssignment key={row.id} read={read} onBusy={setBusy} />
          <section
            className={`${operationStyles.panel} min-w-0 space-y-3 p-5`}
            aria-label="Datos adicionales de la orden"
          >
            <SectionHeading icon={MapPin} title="Referencias registradas" />
            <p className="break-words text-sm text-slate-600">
              Vehículo indicado del repartidor: {vehicle}
            </p>
            <p className="break-words text-sm text-slate-600">
              Coordenadas de recogida:{" "}
              {pickup
                ? `${pickup.lat}, ${pickup.lng}`
                : "No informadas o incompletas"}
            </p>
            <p className="break-words text-sm text-slate-600">
              Coordenadas de entrega:{" "}
              {destination
                ? `${destination.lat}, ${destination.lng}`
                : "No informadas o incompletas"}
            </p>
            {typeof row.priceOrder.customer_email === "string" &&
              row.priceOrder.customer_email && (
                <p className="break-all text-sm text-slate-600">
                  Correo indicado: {row.priceOrder.customer_email}
                </p>
              )}
          </section>
          <OrderCurrencyQuotePanel key={`quote:${row.id}`} orderId={row.id} />
          <CustomerCollectionsPanel
            key={`collections:${row.id}`}
            orderId={row.id}
          />
          <CustomerRefundsPanel
            key={`refunds:${row.id}`}
            orderId={row.id}
            orderStatus={row.status ?? ""}
          />
        </div>
      )}
    </OrderReadView>
  );
}
