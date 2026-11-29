"use client";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { DeliveryCatalog } from "@/components/operations/DeliveryCatalog";
export default function ManagerDeliveriesPage() {
  return (
    <ManagerPageBoundary scope="delivery-catalog">
      <DeliveryCatalog />
    </ManagerPageBoundary>
  );
}
