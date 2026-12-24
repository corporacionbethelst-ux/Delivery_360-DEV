import type {
  VehicleCreateInput,
  VehicleType,
} from "@/services/vehicle.service";
const fail = (): never => {
  throw Error("Comprobante de vehículo no verificable.");
};
export const vehicleCreationUUID = (v: unknown): string =>
  typeof v === "string" &&
  /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(v)
    ? v.toLowerCase()
    : fail();
const exact = (v: unknown, keys: string[]): v is Record<string, unknown> =>
  !!v &&
  typeof v === "object" &&
  !Array.isArray(v) &&
  Object.keys(v).sort().join(",") === [...keys].sort().join(",");
const fields = [
  "plate",
  "type",
  "model",
  "color",
  "year",
  "insurance_expiry",
  "notes",
];
export type VehicleOriginal = {
  plate: string;
  type: VehicleType;
  model: string;
  color: string;
  year: number;
  insurance_expiry: string | null;
  notes: string | null;
};
const day = (v: unknown) =>
  typeof v === "string" &&
  /^\d{4}-\d\d-\d\d$/.test(v) &&
  Number.isFinite(Date.parse(v + "T00:00:00Z")) &&
  new Date(v + "T00:00:00Z").toISOString().slice(0, 10) === v;
export function vehicleOriginal(value: unknown): VehicleOriginal {
  if (
    !exact(value, fields) ||
    typeof value.plate !== "string" ||
    !/^[A-Z0-9-]{1,20}$/.test(value.plate) ||
    !["MOTO", "AUTO", "BICICLETA", "FURGONETA"].includes(
      value.type as string,
    ) ||
    typeof value.model !== "string" ||
    !value.model.trim() ||
    value.model !== value.model.trim() ||
    value.model.length > 100 ||
    typeof value.color !== "string" ||
    !value.color.trim() ||
    value.color !== value.color.trim() ||
    value.color.length > 50 ||
    !Number.isSafeInteger(value.year) ||
    (value.year as number) < 1900 ||
    (value.year as number) > 2100 ||
    (value.insurance_expiry !== null && !day(value.insurance_expiry)) ||
    (value.notes !== null &&
      (typeof value.notes !== "string" || value.notes.length > 5000))
  )
    return fail();
  return { ...value } as VehicleOriginal;
}
export function vehicleCreationInput(
  input: VehicleCreateInput,
): VehicleOriginal {
  if (Object.keys(input).some((k) => !fields.includes(k))) return fail();
  return vehicleOriginal({
    ...input,
    insurance_expiry: input.insurance_expiry ?? null,
    notes: input.notes ?? null,
  });
}
export type VehicleCreationReceipt = {
  version: 1;
  actor_id: string;
  request_key: string;
  vehicle_id: string;
  created_at: string;
  original: VehicleOriginal;
  current_state_verified: false;
};
export function readVehicleCreationReceipt(
  value: unknown,
  actor: string,
  key: string,
  expected?: VehicleOriginal,
): VehicleCreationReceipt {
  if (
    !exact(value, [
      "version",
      "actor_id",
      "request_key",
      "vehicle_id",
      "created_at",
      "original",
      "current_state_verified",
    ]) ||
    value.version !== 1 ||
    value.current_state_verified !== false ||
    vehicleCreationUUID(value.actor_id) !== vehicleCreationUUID(actor) ||
    vehicleCreationUUID(value.request_key) !== vehicleCreationUUID(key) ||
    typeof value.created_at !== "string" ||
    !/^\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?Z$/.test(
      value.created_at,
    ) ||
    !day(value.created_at.slice(0, 10)) ||
    !Number.isFinite(Date.parse(value.created_at))
  )
    return fail();
  const original = vehicleOriginal(value.original);
  if (
    expected &&
    fields.some(
      (k) =>
        original[k as keyof VehicleOriginal] !==
        expected[k as keyof VehicleOriginal],
    )
  )
    return fail();
  return {
    version: 1,
    actor_id: vehicleCreationUUID(value.actor_id),
    request_key: vehicleCreationUUID(value.request_key),
    vehicle_id: vehicleCreationUUID(value.vehicle_id),
    created_at: value.created_at,
    original,
    current_state_verified: false,
  };
}
export type VehicleCreationKey = {
  schema: "delivery360.vehicle-creation-key";
  version: 1;
  actor_id: string;
  request_key: string;
};
export const makeVehicleCreationKey = (
  actor: string,
  key: string,
): VehicleCreationKey => ({
  schema: "delivery360.vehicle-creation-key",
  version: 1,
  actor_id: vehicleCreationUUID(actor),
  request_key: vehicleCreationUUID(key),
});
export function readVehicleCreationKey(
  value: unknown,
  actor: string,
): VehicleCreationKey {
  if (
    !exact(value, ["schema", "version", "actor_id", "request_key"]) ||
    value.schema !== "delivery360.vehicle-creation-key" ||
    value.version !== 1 ||
    vehicleCreationUUID(value.actor_id) !== vehicleCreationUUID(actor)
  )
    return fail();
  return makeVehicleCreationKey(actor, vehicleCreationUUID(value.request_key));
}
export const vehicleCreationStorage = (actor: string) =>
  "delivery360.vehicle-creation.v1:" + vehicleCreationUUID(actor);
export function pendingVehicleCreation(
  actor: string,
): VehicleCreationKey | null {
  const raw = sessionStorage.getItem(vehicleCreationStorage(actor));
  return raw === null ? null : readVehicleCreationKey(JSON.parse(raw), actor);
}
export function reserveVehicleCreation(actor: string): VehicleCreationKey {
  if (pendingVehicleCreation(actor))
    throw Error("Ya existe un intento conservado.");
  const value = makeVehicleCreationKey(actor, crypto.randomUUID()),
    raw = JSON.stringify(value);
  sessionStorage.setItem(vehicleCreationStorage(actor), raw);
  if (sessionStorage.getItem(vehicleCreationStorage(actor)) !== raw)
    throw Error("No se pudo conservar la clave.");
  return value;
}
export function retireVehicleCreation(receipt: VehicleCreationReceipt): void {
  const saved = pendingVehicleCreation(receipt.actor_id);
  if (!saved || saved.request_key !== receipt.request_key)
    throw Error("La clave local cambió.");
  sessionStorage.removeItem(vehicleCreationStorage(receipt.actor_id));
  if (sessionStorage.getItem(vehicleCreationStorage(receipt.actor_id)) !== null)
    throw Error("No se pudo retirar la clave.");
}
