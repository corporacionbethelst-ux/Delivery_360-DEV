import type { Vehicle, VehicleUpdateInput } from "@/services/vehicle.service";
import { readVehicleOutcome } from "@/lib/vehicle-outcome";

const uuid =
  /^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
const invalid = () => new Error("Ficha de vehículo no confirmada");
const nullableText = (value: unknown) =>
  value === undefined || value === null || typeof value === "string";

/** A complete editable record, bound to the requested vehicle; never a command receipt. */
export function readVehicleEditRecord(value: unknown, id: string): Vehicle {
  if (
    !uuid.test(id) ||
    !value ||
    typeof value !== "object" ||
    Array.isArray(value)
  )
    throw invalid();
  const row = value as Record<string, unknown>;
  if (
    typeof row.id !== "string" ||
    !uuid.test(row.id) ||
    row.id.toLowerCase() !== id.toLowerCase()
  )
    throw invalid();
  readVehicleOutcome(value, row.id);
  for (const [key, max] of [
    ["plate", 20],
    ["model", 100],
    ["color", 50],
  ] as const) {
    if (
      typeof row[key] !== "string" ||
      !row[key].trim() ||
      row[key].length > max
    )
      throw invalid();
  }
  if (
    !/^[A-Z0-9-]+$/.test(row.plate as string) ||
    !["MOTO", "AUTO", "FURGONETA", "BICICLETA"].includes(row.type as string)
  )
    throw invalid();
  if (
    !Number.isInteger(row.year) ||
    (row.year as number) < 1900 ||
    (row.year as number) > 2100
  )
    throw invalid();
  for (const field of ["notes", "insurance_expiry", "rider_name"])
    if (!nullableText(row[field])) throw invalid();
  if (row.insurance_expiry != null) {
    const date = row.insurance_expiry as string;
    const parsed = new Date(date + "T00:00:00Z");
    if (
      !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
      !Number.isFinite(parsed.getTime()) ||
      parsed.toISOString().slice(0, 10) !== date
    )
      throw invalid();
  }
  return { ...row } as unknown as Vehicle;
}

/** Only a matching HTTP acknowledgement can mark this submitted draft as saved. */
export function readVehicleEditAcknowledgement(
  value: unknown,
  id: string,
  payload: VehicleUpdateInput,
): Vehicle {
  const row = readVehicleEditRecord(value, id);
  const fields = [
    "plate",
    "type",
    "model",
    "color",
    "year",
    "status",
    "insurance_expiry",
    "notes",
  ];
  for (const [key, raw] of Object.entries(payload)) {
    if (!fields.includes(key) || raw === undefined) throw invalid();
    const expected =
      key === "plate" && typeof raw === "string"
        ? raw.trim().toUpperCase()
        : ["model", "color"].includes(key) && typeof raw === "string"
          ? raw.trim()
          : raw;
    const actual = row[key as keyof Vehicle] ?? null;
    if (actual !== expected) throw invalid();
  }
  return row;
}

/** Calendar classification follows the operating country, independently of device timezone. */
export function vehicleInsuranceDateLabel(
  value: string,
  now = new Date(),
): string {
  if (!value) return "Fecha no informada";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Caracas",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const field = (name: string) =>
    parts.find((part) => part.type === name)?.value;
  const today = `${field("year")}-${field("month")}-${field("day")}`;
  return value < today
    ? "Fecha de vencimiento pasada"
    : value === today
      ? "Vence hoy"
      : "Vencimiento futuro";
}
