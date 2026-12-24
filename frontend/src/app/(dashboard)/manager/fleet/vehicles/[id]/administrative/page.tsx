"use client";
import { useParams } from "next/navigation";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { VehicleAdministrativeEditor } from "@/components/vehicles/VehicleAdministrativeEditor";
export default function VehicleAdministrativePage() {
  const params = useParams();
  const id = typeof params.id === "string" ? params.id : "";
  return (
    <ManagerPageBoundary scope={"vehicle-administrative:" + id}>
      <VehicleAdministrativeEditor vehicleId={id} />
    </ManagerPageBoundary>
  );
}
