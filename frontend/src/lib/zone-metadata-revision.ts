/** Opaque server metadata state. The client never fabricates or calculates it. */
export const isZoneMetadataRevision = (value: unknown): value is string =>
  typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
export function zoneMetadataIfMatch(value: unknown): string {
  if (!isZoneMetadataRevision(value))
    throw new Error(
      "Consulta una ficha actualizada antes de modificar o eliminar la zona.",
    );
  return `"${value}"`;
}
