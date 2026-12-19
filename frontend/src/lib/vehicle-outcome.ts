import { requireVehicleEditRevision } from "@/lib/vehicle-revision";
import type { VehicleStatus } from "@/services/vehicle.service";

/** A point read identifies a record and state; it does not attribute a command. */
export function readVehicleOutcome(
  value: unknown,
  expectedId: string,
): VehicleStatus {
  if (!value || typeof value !== "object")
    throw new Error("Respuesta de vehículo inválida");
  const row = value as Record<string, unknown>;
  if (
    row.id !== expectedId ||
    typeof row.status !== "string" ||
    !["ACTIVO", "MANTENIMIENTO", "BAJA"].includes(row.status)
  ) {
    throw new Error("Estado de vehículo no confirmado");
  }
  requireVehicleEditRevision(row.edit_revision);
  return row.status as VehicleStatus;
}
