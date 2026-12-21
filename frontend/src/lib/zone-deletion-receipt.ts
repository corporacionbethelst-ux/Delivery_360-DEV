import type { ZoneDeletionReceipt } from "@/types/zone";
import { isZoneMetadataRevision } from "@/lib/zone-metadata-revision";
import { readZoneDeletionAcknowledgement } from "@/lib/zone-mutation-outcome";
const uuid =
  /^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
export function readZoneDeletionReceipt(
  value: unknown,
  expected: {
    requestKey: string;
    actorId: string;
    zoneId?: string;
    metadataRevision?: string;
  },
): ZoneDeletionReceipt {
  const fail = () => {
    throw new Error("Comprobante de eliminación no confirmado");
  };
  if (
    !uuid.test(expected.requestKey) ||
    !uuid.test(expected.actorId) ||
    !value ||
    typeof value !== "object" ||
    Array.isArray(value)
  )
    return fail();
  const row = value as Record<string, unknown>;
  if (
    row.version !== 1 ||
    Object.keys(row).sort().join(",") !==
      [
        "version",
        "request_key",
        "actor_id",
        "zone_id",
        "metadata_revision",
        "created_at",
        "result",
      ]
        .sort()
        .join(",")
  )
    return fail();
  for (const field of ["request_key", "actor_id", "zone_id"] as const)
    if (typeof row[field] !== "string" || !uuid.test(row[field] as string))
      return fail();
  if (
    (row.request_key as string).toLowerCase() !==
      expected.requestKey.toLowerCase() ||
    (row.actor_id as string).toLowerCase() !== expected.actorId.toLowerCase() ||
    !isZoneMetadataRevision(row.metadata_revision)
  )
    return fail();
  if (
    expected.zoneId !== undefined &&
    (typeof expected.zoneId !== "string" ||
      !uuid.test(expected.zoneId) ||
      expected.zoneId.toLowerCase() !== (row.zone_id as string).toLowerCase())
  )
    return fail();
  if (
    expected.metadataRevision !== undefined &&
    (!isZoneMetadataRevision(expected.metadataRevision) ||
      expected.metadataRevision !== row.metadata_revision)
  )
    return fail();
  if (
    typeof row.created_at !== "string" ||
    !/^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z$/.test(
      row.created_at,
    ) ||
    Number(row.created_at.slice(0, 4)) < 1 ||
    !Number.isFinite(Date.parse(row.created_at)) ||
    new Date(row.created_at).toISOString().slice(0, 19) !==
      row.created_at.slice(0, 19)
  )
    return fail();
  if (
    !row.result ||
    typeof row.result !== "object" ||
    Array.isArray(row.result) ||
    Object.keys(row.result).sort().join(",") !== "id,message,metadata_revision"
  )
    return fail();
  try {
    readZoneDeletionAcknowledgement(
      row.result,
      row.zone_id as string,
      row.metadata_revision,
    );
  } catch {
    return fail();
  }
  return row as unknown as ZoneDeletionReceipt;
}
