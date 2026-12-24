"use client";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { VehicleRegistration } from "@/components/vehicles/VehicleRegistration";
export default function VehicleRegistrationPage() {
  return (
    <ManagerPageBoundary scope="vehicle-registration-receipt">
      <VehicleRegistration />
    </ManagerPageBoundary>
  );
}
