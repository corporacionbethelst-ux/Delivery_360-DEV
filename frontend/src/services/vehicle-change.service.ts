import { readVehicleEditRecord } from "@/lib/vehicle-edit-outcome";
import { readAdministrativeState } from "@/lib/vehicle-change-receipt";
import { api } from "@/lib/api";
import { vehicleCreationUUID as uuid } from "@/lib/vehicle-creation-receipt";
import {
  changeRevision,
  readAdministrativePatch,
  readVehicleChangeReceipt,
  type VehicleChangeIntent,
} from "@/lib/vehicle-change-receipt";
export async function applyVehicleChange(
  actor: string,
  vehicle: string,
  key: string,
  payload: VehicleChangeIntent,
) {
  uuid(actor);
  uuid(vehicle);
  uuid(key);
  changeRevision(payload.expected_revision);
  readAdministrativePatch(payload.changes);
  return readVehicleChangeReceipt(
    await api.post<unknown>(
      `/vehicles/${encodeURIComponent(vehicle)}/changes`,
      payload,
      { headers: { "Idempotency-Key": key } },
    ),
    actor,
    key,
    vehicle,
    payload,
  );
}
export async function lookupVehicleChange(
  actor: string,
  vehicle: string,
  key: string,
  signal?: AbortSignal,
) {
  uuid(actor);
  uuid(vehicle);
  uuid(key);
  return readVehicleChangeReceipt(
    await api.get<unknown>("/vehicles/changes/" + encodeURIComponent(key), {
      signal,
    }),
    actor,
    key,
    vehicle,
  );
}

export async function readCurrentVehicleForChange(
  vehicle: string,
  signal?: AbortSignal,
) {
  uuid(vehicle);
  const row = readVehicleEditRecord(
    await api.get<unknown>("/vehicles/" + encodeURIComponent(vehicle), {
      signal,
    }),
    vehicle,
  );
  changeRevision(row.edit_revision);
  readAdministrativeState({
    model: row.model,
    color: row.color,
    year: row.year,
    insurance_expiry: row.insurance_expiry ?? null,
    notes: row.notes ?? null,
  });
  return { ...row, edit_revision: changeRevision(row.edit_revision) };
}
