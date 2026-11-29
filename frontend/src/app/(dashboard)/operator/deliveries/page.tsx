"use client";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { DeliveryCatalog } from "@/components/operations/DeliveryCatalog";
export default function OperatorDeliveriesPage() {
  return (
    <ManagerPageBoundary
      scope="operator-delivery-catalog"
      roles={["SUPERADMIN", "GERENTE", "OPERADOR"]}
    >
      <DeliveryCatalog mode="operator" />
    </ManagerPageBoundary>
  );
}
