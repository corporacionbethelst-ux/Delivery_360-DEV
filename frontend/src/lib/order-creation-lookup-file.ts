const uuid = (value: unknown): value is string => typeof value === "string" &&
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
export const CREATION_LOOKUP_FILE_LIMIT = 4096;
const invalid = (): never => { throw Error("Archivo de clave no verificable."); };

/** A lookup reference, never an order payload or proof of a server result. */
export function serializeCreationLookupFile(owner: string, requestKey: string) {
  if (!uuid(owner) || !uuid(requestKey)) return invalid();
  const key = requestKey.toLowerCase();
  return {
    filename: `delivery360-clave-creacion-${key}.json`,
    contents: JSON.stringify({ format: "delivery360.order-creation-lookup", version: 1,
      actor_id: owner, request_key: key }, null, 2) + "\n",
  };
}

/** Returns only a UUID for an explicit future GET. No storage, API or replay. */
export function readCreationLookupFile(text: string, owner: string): string {
  if (!uuid(owner) || typeof text !== "string" || !text.length || text.length > CREATION_LOOKUP_FILE_LIMIT) return invalid();
  let value: unknown;
  try { value = JSON.parse(text); } catch { return invalid(); }
  if (!value || typeof value !== "object" || Array.isArray(value)) return invalid();
  const row = value as Record<string, unknown>;
  if (Object.keys(row).sort().join(",") !== "actor_id,format,request_key,version" ||
    row.format !== "delivery360.order-creation-lookup" || row.version !== 1 ||
    row.actor_id !== owner || !uuid(row.request_key)) return invalid();
  return row.request_key.toLowerCase();
}

export function downloadCreationLookupFile(owner: string, requestKey: string): void {
  const file = serializeCreationLookupFile(owner, requestKey);
  const anchor = document.createElement("a");
  const url = URL.createObjectURL(new Blob([file.contents], { type: "application/json" }));
  try {
    anchor.href = url; anchor.download = file.filename; anchor.hidden = true;
    document.body.appendChild(anchor); anchor.click();
  } finally {
    anchor.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
