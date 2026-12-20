import type { Zone, ZoneCreateInput } from "@/types/zone";
import { prepareZoneCreate } from "@/lib/zone-create-outcome";
import { isZoneMetadataRevision } from "@/lib/zone-metadata-revision";

export type ZoneMetadata = Required<
  Pick<
    ZoneCreateInput,
    | "name"
    | "code"
    | "description"
    | "estimated_time_min"
    | "is_priority"
    | "is_active"
    | "color_hex"
    | "center_lat"
    | "center_lng"
  >
>;
const uuid =
  /^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
export function prepareZoneMetadata(draft: ZoneCreateInput): ZoneMetadata {
  const base = prepareZoneCreate({
    name: draft.name,
    code: draft.code,
    estimatedMinutes: String(draft.estimated_time_min),
    priority: draft.is_priority as boolean,
    color: draft.color_hex ?? "",
  });
  if (typeof draft.is_active !== "boolean")
    throw new Error("Revisa el estado activo de la zona.");
  if (draft.description != null && typeof draft.description !== "string")
    throw new Error("Revisa la descripción de la zona.");
  if (draft.description && draft.description.trim().length > 1000)
    throw new Error("La descripción admite hasta 1000 caracteres.");
  for (const [value, limit] of [
    [draft.center_lat, 90],
    [draft.center_lng, 180],
  ] as const)
    if (value != null && (!Number.isFinite(value) || Math.abs(value) > limit))
      throw new Error(
        "Comprueba las coordenadas: latitud entre -90 y 90, longitud entre -180 y 180.",
      );
  return {
    ...base,
    is_active: draft.is_active,
    description: draft.description?.trim() || null,
    center_lat: draft.center_lat ?? null,
    center_lng: draft.center_lng ?? null,
  };
}
/** A known identity and renderable operational fields; no monetary defaults or invented revision. */
export function readZoneMetadata(value: unknown, id: string): Zone {
  if (
    !uuid.test(id) ||
    !value ||
    typeof value !== "object" ||
    Array.isArray(value)
  )
    throw new Error("Ficha de zona no confirmada");
  const row = value as Record<string, unknown>;
  if (
    row.metadata_revision !== undefined &&
    !isZoneMetadataRevision(row.metadata_revision)
  )
    throw new Error("Revisión de zona no confirmada");
  if (
    typeof row.id !== "string" ||
    row.id.toLowerCase() !== id.toLowerCase() ||
    typeof row.name !== "string" ||
    !row.name.trim() ||
    typeof row.code !== "string" ||
    !row.code.trim() ||
    typeof row.color_hex !== "string" ||
    !/^#[a-f0-9]{6}$/i.test(row.color_hex) ||
    !Number.isFinite(row.estimated_time_min) ||
    typeof row.is_active !== "boolean" ||
    typeof row.is_priority !== "boolean" ||
    (row.description != null && typeof row.description !== "string")
  )
    throw new Error("Ficha de zona no confirmada");
  for (const [key, limit] of [
    ["center_lat", 90],
    ["center_lng", 180],
  ] as const) {
    const v = row[key];
    if (
      v != null &&
      (typeof v !== "number" || !Number.isFinite(v) || Math.abs(v) > limit)
    )
      throw new Error("Ficha de zona no confirmada");
  }
  return { ...row } as unknown as Zone;
}
export function readZoneUpdateAcknowledgement(
  value: unknown,
  id: string,
  payload: ZoneMetadata,
): Zone {
  const row = readZoneMetadata(value, id);
  if (!isZoneMetadataRevision(row.metadata_revision))
    throw new Error("Revisión de zona no confirmada");
  for (const [key, expected] of Object.entries(payload))
    if ((row as unknown as Record<string, unknown>)[key] !== expected)
      throw new Error("Actualización de zona no confirmada");
  return row;
}
export function readZoneDeletionAcknowledgement(
  value: unknown,
  id: string,
  expectedRevision?: string,
): void {
  if (
    !uuid.test(id) ||
    !value ||
    typeof value !== "object" ||
    Array.isArray(value)
  )
    throw new Error("Eliminación de zona no confirmada");
  const row = value as Record<string, unknown>;
  if (
    expectedRevision !== undefined &&
    (!isZoneMetadataRevision(expectedRevision) ||
      row.metadata_revision !== expectedRevision)
  )
    throw new Error("Revisión de eliminación no confirmada");
  if (
    typeof row.id !== "string" ||
    row.id.toLowerCase() !== id.toLowerCase() ||
    row.message !== "Zona eliminada exitosamente"
  )
    throw new Error("Eliminación de zona no confirmada");
}
