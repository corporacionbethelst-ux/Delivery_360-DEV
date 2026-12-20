import type {
  Vehicle,
  VehicleCreateInput,
  VehicleType,
} from "@/services/vehicle.service";
import { readVehicleEditAcknowledgement } from "@/lib/vehicle-edit-outcome";

export interface VehicleCreateDraft {
  plate: string;
  type: VehicleType | "";
  model: string;
  color: string;
  year: string;
  insurance_expiry: string;
  notes: string;
}

/** Local validation uses the same plate normalization already used by this form. */
export function prepareVehicleCreate(
  draft: VehicleCreateDraft,
): VehicleCreateInput {
  const plate = draft.plate.toUpperCase().replace(/\s/g, "");
  if (!plate) throw new Error("La placa es requerida");
  if (plate.length > 20 || !/^[A-Z0-9-]+$/.test(plate))
    throw new Error("La placa admite hasta 20 letras, números o guiones.");
  if (!["MOTO", "AUTO", "BICICLETA", "FURGONETA"].includes(draft.type))
    throw new Error("El tipo de vehículo es requerido");
  if (!draft.model.trim()) throw new Error("El modelo es requerido");
  if (!draft.color.trim()) throw new Error("El color es requerido");
  if (draft.model.trim().length > 100 || draft.color.trim().length > 50)
    throw new Error("Revisa la longitud del modelo (100) y del color (50).");
  const year = Number(draft.year);
  if (
    !draft.year.trim() ||
    !Number.isInteger(year) ||
    year < 1900 ||
    year > new Date().getFullYear() + 1
  )
    throw new Error("Año inválido (debe ser entre 1900 y el año siguiente)");
  if (draft.insurance_expiry) {
    const date = new Date(draft.insurance_expiry + "T00:00:00Z");
    if (
      !/^\d{4}-\d{2}-\d{2}$/.test(draft.insurance_expiry) ||
      !Number.isFinite(date.getTime()) ||
      date.toISOString().slice(0, 10) !== draft.insurance_expiry
    )
      throw new Error("La fecha del seguro no es válida.");
  }
  return {
    plate,
    type: draft.type as VehicleType,
    model: draft.model.trim(),
    color: draft.color.trim(),
    year,
    ...(draft.insurance_expiry
      ? { insurance_expiry: draft.insurance_expiry }
      : {}),
    ...(draft.notes ? { notes: draft.notes } : {}),
  };
}

/** Only the response to this POST can confirm its submitted values, never a plate search. */
export function readVehicleCreateAcknowledgement(
  value: unknown,
  payload: VehicleCreateInput,
): Vehicle {
  const id =
    value && typeof value === "object" && "id" in value ? value.id : undefined;
  if (typeof id !== "string")
    throw new Error("Registro de vehículo no confirmado");
  return readVehicleEditAcknowledgement(value, id, {
    ...payload,
    status: "ACTIVO",
    notes: payload.notes ?? null,
    insurance_expiry: payload.insurance_expiry ?? null,
  });
}
