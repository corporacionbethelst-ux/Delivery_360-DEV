import { isZoneMetadataRevision } from "@/lib/zone-metadata-revision";

const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
export interface PendingZoneDeletion {
  version: 1;
  actorId: string;
  zoneId: string;
  metadataRevision: string;
  requestKey: string;
}
const prefix = "delivery360:pending-zone-deletion:v1:";
export const ZONE_DELETION_IMPORTED = "delivery360:zone-deletion-imported";
const storageKey = (actor: string) => {
  if (!uuid.test(actor)) throw new Error("Identidad de consulta incompatible");
  return prefix + actor.toLowerCase();
};
function parse(raw: string, actor: string): PendingZoneDeletion {
  if (raw.length > 1024) throw new Error("Registro pendiente incompatible");
  const value = JSON.parse(raw) as PendingZoneDeletion;
  if (
    !value || typeof value !== "object" || Array.isArray(value) ||
    Object.keys(value).sort().join(",") !== "actorId,metadataRevision,requestKey,version,zoneId" ||
    value.version !== 1 || typeof value.actorId !== "string" ||
    !uuid.test(value.actorId) || value.actorId.toLowerCase() !== actor.toLowerCase() ||
    typeof value.zoneId !== "string" || !uuid.test(value.zoneId) ||
    typeof value.requestKey !== "string" || !uuid.test(value.requestKey) ||
    !isZoneMetadataRevision(value.metadataRevision)
  ) throw new Error("Registro pendiente incompatible");
  return value;
}
/** Tab-scoped only. No tokens, form payloads or automatic network operations. */
export function readPendingZoneDeletion(actor: string): PendingZoneDeletion | null {
  const raw = window.sessionStorage.getItem(storageKey(actor));
  return raw === null ? null : parse(raw, actor);
}
/** Reserve synchronously and verify persistence before the first POST. */
export function rememberZoneDeletion(value: PendingZoneDeletion): void {
  const key = storageKey(value.actorId), raw = JSON.stringify(value);
  parse(raw, value.actorId);
  if (window.sessionStorage.getItem(key) !== null)
    throw new Error("Existe una eliminación pendiente");
  window.sessionStorage.setItem(key, raw);
  if (window.sessionStorage.getItem(key) !== raw)
    throw new Error("No se pudo conservar la solicitud");
}
/** Clear only the exact operation whose outcome was established. */
export function forgetZoneDeletion(value: PendingZoneDeletion): boolean {
  try {
    const saved = readPendingZoneDeletion(value.actorId);
    if (!saved) return true;
    if (saved.requestKey !== value.requestKey || saved.zoneId !== value.zoneId ||
      saved.metadataRevision !== value.metadataRevision) return false;
    window.sessionStorage.removeItem(storageKey(value.actorId));
    return readPendingZoneDeletion(value.actorId) === null;
  } catch { return false; }
}

/** A bounded portable identity; the server receipt remains the only proof. */
export function serializeZoneDeletionRecovery(value: PendingZoneDeletion): string {
  const raw = JSON.stringify(value);
  parse(raw, value.actorId);
  return raw;
}
/** Explicit offline import; refuses another account or an occupied tab journal. */
export function importZoneDeletionRecovery(raw: string, actor: string): void {
  const value = parse(raw, actor);
  // UUID comparison is case-insensitive; controller ownership uses the session ID.
  rememberZoneDeletion({ ...value, actorId: actor });
  window.dispatchEvent(new CustomEvent(ZONE_DELETION_IMPORTED, { detail: actor }));
}
