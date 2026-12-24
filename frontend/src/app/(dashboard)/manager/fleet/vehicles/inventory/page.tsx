"use client";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { VehicleInventorySnapshot } from "@/components/vehicles/VehicleInventorySnapshot";
export default function InventoryPage() {
  return (
    <ManagerPageBoundary scope="vehicle-inventory-snapshot">
      <VehicleInventorySnapshot />
    </ManagerPageBoundary>
  );
}
