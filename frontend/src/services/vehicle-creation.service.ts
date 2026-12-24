import { api } from "@/lib/api";
import {
  readVehicleCreationReceipt,
  vehicleCreationUUID,
  type VehicleOriginal,
} from "@/lib/vehicle-creation-receipt";
export async function registerVehicle(
  actor: string,
  key: string,
  payload: VehicleOriginal,
) {
  vehicleCreationUUID(actor);
  vehicleCreationUUID(key);
  return readVehicleCreationReceipt(
    await api.post<unknown>("/vehicles/creation", payload, {
      headers: { "Idempotency-Key": key },
    }),
    actor,
    key,
    payload,
  );
}
export async function lookupVehicleCreation(
  actor: string,
  key: string,
  signal?: AbortSignal,
) {
  vehicleCreationUUID(actor);
  vehicleCreationUUID(key);
  return readVehicleCreationReceipt(
    await api.get<unknown>("/vehicles/creation/" + encodeURIComponent(key), {
      signal,
    }),
    actor,
    key,
  );
}
