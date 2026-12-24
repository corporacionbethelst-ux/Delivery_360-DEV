import { vehicleCreationUUID as uuid } from "@/lib/vehicle-creation-receipt";
export const administrativeFields = [
  "model",
  "color",
  "year",
  "insurance_expiry",
  "notes",
] as const;
export type AdministrativeField = (typeof administrativeFields)[number];
export type AdministrativeState = {
  model: string;
  color: string;
  year: number;
  insurance_expiry: string | null;
  notes: string | null;
};
export type AdministrativePatch = Partial<AdministrativeState>;
export type VehicleChangeIntent = {
  expected_revision: string;
  changes: AdministrativePatch;
};
export type VehicleChangeReceipt = {
  version: 1;
  actor_id: string;
  request_key: string;
  vehicle_id: string;
  created_at: string;
  original: VehicleChangeIntent & {
    result_revision: string;
    before: AdministrativeState;
    after: AdministrativeState;
  };
  current_state_verified: false;
};
const invalid = (): never => {
  throw Error("Comprobante de cambio no verificable.");
};
const exact = (v: unknown, keys: string[]): v is Record<string, unknown> =>
  !!v &&
  typeof v === "object" &&
  !Array.isArray(v) &&
  Object.keys(v).sort().join(",") === [...keys].sort().join(",");
export const changeRevision = (v: unknown): string =>
  typeof v === "string" && /^[a-f0-9]{64}$/.test(v) ? v : invalid();
const day = (v: unknown) =>
  typeof v === "string" &&
  /^\d{4}-\d\d-\d\d$/.test(v) &&
  Number.isFinite(Date.parse(v + "T00:00:00Z")) &&
  new Date(v + "T00:00:00Z").toISOString().slice(0, 10) === v;
function fieldValid(
  key: AdministrativeField,
  value: unknown,
  patch: boolean,
): boolean {
  if (key === "year")
    return (
      Number.isSafeInteger(value) &&
      (value as number) >= 1900 &&
      (value as number) <= 2100
    );
  if (key === "insurance_expiry") return value === null || day(value);
  if (key === "notes")
    return (
      value === null || (typeof value === "string" && value.length <= 5000)
    );
  return (
    typeof value === "string" &&
    value.length >= 1 &&
    value.length <= (key === "model" ? 100 : 50) &&
    (!patch || (value.trim() === value && !!value.trim()))
  );
}
export function readAdministrativeState(v: unknown): AdministrativeState {
  if (
    !exact(v, [...administrativeFields]) ||
    !administrativeFields.every((k) => fieldValid(k, v[k], false))
  )
    return invalid();
  return { ...v } as AdministrativeState;
}
export function readAdministrativePatch(v: unknown): AdministrativePatch {
  if (
    !v ||
    typeof v !== "object" ||
    Array.isArray(v) ||
    !Object.keys(v).length ||
    Object.entries(v).some(
      ([k, value]) =>
        !administrativeFields.includes(k as AdministrativeField) ||
        !fieldValid(k as AdministrativeField, value, true),
    )
  )
    return invalid();
  return { ...v } as AdministrativePatch;
}
export function readVehicleChangeReceipt(
  value: unknown,
  actor: string,
  key: string,
  vehicle: string,
  expected?: VehicleChangeIntent,
): VehicleChangeReceipt {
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
    uuid(value.actor_id) !== uuid(actor) ||
    uuid(value.request_key) !== uuid(key) ||
    uuid(value.vehicle_id) !== uuid(vehicle) ||
    typeof value.created_at !== "string" ||
    !/^\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?Z$/.test(
      value.created_at,
    ) ||
    !day(value.created_at.slice(0, 10)) ||
    !Number.isFinite(Date.parse(value.created_at))
  )
    return invalid();
  const o = value.original;
  if (
    !exact(o, [
      "expected_revision",
      "result_revision",
      "changes",
      "before",
      "after",
    ])
  )
    return invalid();
  const original = {
    expected_revision: changeRevision(o.expected_revision),
    result_revision: changeRevision(o.result_revision),
    changes: readAdministrativePatch(o.changes),
    before: readAdministrativeState(o.before),
    after: readAdministrativeState(o.after),
  };
  if (
    administrativeFields.some(
      (k) =>
        (Object.prototype.hasOwnProperty.call(original.changes, k)
          ? original.changes[k]
          : original.before[k]) !== original.after[k],
    )
  )
    return invalid();
  if (
    expected &&
    (original.expected_revision !== expected.expected_revision ||
      Object.keys(original.changes).sort().join(",") !==
        Object.keys(expected.changes).sort().join(",") ||
      Object.entries(expected.changes).some(
        ([k, v]) => original.changes[k as AdministrativeField] !== v,
      ))
  )
    return invalid();
  return {
    version: 1,
    actor_id: uuid(actor),
    request_key: uuid(key),
    vehicle_id: uuid(vehicle),
    created_at: value.created_at,
    original,
    current_state_verified: false,
  };
}
export type VehicleChangeKey = {
  schema: "delivery360.vehicle-change-key";
  version: 1;
  actor_id: string;
  request_key: string;
  vehicle_id: string;
  expected_revision: string;
};
export const changeKeyStorage = (actor: string, vehicle: string) =>
  "delivery360.vehicle-change.v1:" + uuid(actor) + ":" + uuid(vehicle);
export function readVehicleChangeKey(
  value: unknown,
  actor: string,
  vehicle: string,
): VehicleChangeKey {
  if (
    !exact(value, [
      "schema",
      "version",
      "actor_id",
      "request_key",
      "vehicle_id",
      "expected_revision",
    ]) ||
    value.schema !== "delivery360.vehicle-change-key" ||
    value.version !== 1 ||
    uuid(value.actor_id) !== uuid(actor) ||
    uuid(value.vehicle_id) !== uuid(vehicle)
  )
    return invalid();
  return {
    schema: "delivery360.vehicle-change-key",
    version: 1,
    actor_id: uuid(actor),
    request_key: uuid(value.request_key),
    vehicle_id: uuid(vehicle),
    expected_revision: changeRevision(value.expected_revision),
  };
}
export function pendingVehicleChange(
  actor: string,
  vehicle: string,
): VehicleChangeKey | null {
  const raw = sessionStorage.getItem(changeKeyStorage(actor, vehicle));
  return raw === null
    ? null
    : readVehicleChangeKey(JSON.parse(raw), actor, vehicle);
}
export function reserveVehicleChange(
  actor: string,
  vehicle: string,
  revision: string,
): VehicleChangeKey {
  if (pendingVehicleChange(actor, vehicle))
    throw Error("Existe otro intento conservado.");
  const value = readVehicleChangeKey(
      {
        schema: "delivery360.vehicle-change-key",
        version: 1,
        actor_id: actor,
        request_key: crypto.randomUUID(),
        vehicle_id: vehicle,
        expected_revision: revision,
      },
      actor,
      vehicle,
    ),
    raw = JSON.stringify(value);
  sessionStorage.setItem(changeKeyStorage(actor, vehicle), raw);
  if (sessionStorage.getItem(changeKeyStorage(actor, vehicle)) !== raw)
    throw Error("No se pudo conservar la clave.");
  return value;
}
export function retireVehicleChange(receipt: VehicleChangeReceipt): void {
  const r = readVehicleChangeReceipt(
      receipt,
      receipt.actor_id,
      receipt.request_key,
      receipt.vehicle_id,
    ),
    key = pendingVehicleChange(r.actor_id, r.vehicle_id);
  if (
    !key ||
    key.request_key !== r.request_key ||
    key.expected_revision !== r.original.expected_revision
  )
    throw Error("La clave local cambió.");
  sessionStorage.removeItem(changeKeyStorage(r.actor_id, r.vehicle_id));
  if (
    sessionStorage.getItem(changeKeyStorage(r.actor_id, r.vehicle_id)) !== null
  )
    throw Error("No se pudo retirar la clave.");
}
/** Only retires the reviewed reminder; no server cancellation or outcome is implied. */
export function retireReviewedVehicleChange(
  key: VehicleChangeKey,
  reviewed: boolean,
): void {
  if (reviewed !== true) throw Error("Revisión requerida.");
  const expected = readVehicleChangeKey(key, key.actor_id, key.vehicle_id),
    saved = pendingVehicleChange(key.actor_id, key.vehicle_id);
  if (!saved || JSON.stringify(saved) !== JSON.stringify(expected))
    throw Error("La clave local cambió.");
  sessionStorage.removeItem(changeKeyStorage(key.actor_id, key.vehicle_id));
  if (
    sessionStorage.getItem(changeKeyStorage(key.actor_id, key.vehicle_id)) !==
    null
  )
    throw Error("No se pudo retirar la referencia.");
}
