import { serializeZoneDeletionRecovery, type PendingZoneDeletion } from "@/lib/zone-deletion-journal";
import { readZoneDeletionReceipt } from "@/lib/zone-deletion-receipt";

const database = "delivery360-zone-recovery-v1", storeName = "pending";
const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
type Guard = () => void;
const incompatible = () => new Error("Copia local no disponible");
function key(actor: string) {
  if (!uuid.test(actor)) throw incompatible();
  return actor.toLowerCase();
}
function decode(raw: unknown, actor: string): PendingZoneDeletion {
  if (typeof raw !== "string" || raw.length > 1024) throw incompatible();
  const value = JSON.parse(raw) as PendingZoneDeletion;
  serializeZoneDeletionRecovery(value);
  if (key(value.actorId) !== key(actor)) throw incompatible();
  return { ...value, actorId: actor };
}
function same(a: PendingZoneDeletion, b: PendingZoneDeletion) {
  return key(a.actorId) === key(b.actorId) && a.zoneId === b.zoneId &&
    a.requestKey === b.requestKey && a.metadataRevision === b.metadataRevision;
}
/** One bounded transaction per explicit action. No HTTP, credentials or form data. */
function transact<T>(actor: string, mode: IDBTransactionMode, guard: Guard,
  action: (raw: unknown, store: IDBObjectStore) => T): Promise<T> {
  const actorKey = key(actor);
  return new Promise((resolve, reject) => {
    let db: IDBDatabase | undefined, tx: IDBTransaction | undefined, finished = false;
    const finish = (error?: unknown, result?: T) => {
      if (finished) return;
      finished = true; window.clearTimeout(timer); db?.close();
      if (error) reject(incompatible()); else resolve(result as T);
    };
    const timer = window.setTimeout(() => { try { tx?.abort(); } catch {} finish(incompatible()); }, 4000);
    try {
      guard();
      const request = window.indexedDB.open(database, 1);
      request.onblocked = () => finish(incompatible());
      request.onerror = () => finish(incompatible());
      request.onupgradeneeded = () => {
        if (finished) { request.transaction?.abort(); return; }
        request.result.createObjectStore(storeName);
      };
      request.onsuccess = () => {
        db = request.result;
        if (finished) { db.close(); return; }
        db.onversionchange = () => db?.close();
        try {
          guard(); tx = db.transaction(storeName, mode);
          const store = tx.objectStore(storeName), read = store.get(actorKey);
          let result: T;
          read.onsuccess = () => {
            try { guard(); result = action(read.result, store); }
            catch { try { tx?.abort(); } catch {} finish(incompatible()); }
          };
          tx.oncomplete = () => finish(undefined, result);
          tx.onabort = tx.onerror = () => finish(incompatible());
        } catch { finish(incompatible()); }
      };
    } catch { finish(incompatible()); }
  });
}
/** add() and the occupied check share a readwrite transaction across tabs. */
export function saveZoneRecoveryCopy(value: PendingZoneDeletion, guard: Guard): Promise<void> {
  const raw = serializeZoneDeletionRecovery(value);
  return transact(value.actorId, "readwrite", guard, (existing, store) => {
    if (existing !== undefined) throw incompatible();
    store.add(raw, key(value.actorId));
  });
}
export function loadZoneRecoveryCopy(actor: string, guard: Guard): Promise<PendingZoneDeletion | null> {
  return transact(actor, "readonly", guard, raw => raw === undefined ? null : decode(raw, actor));
}
/** Remove only the exact saved identity after validating its complete receipt. */
export function removeVerifiedZoneRecoveryCopy(value: PendingZoneDeletion, receipt: unknown, guard: Guard): Promise<boolean> {
  serializeZoneDeletionRecovery(value);
  readZoneDeletionReceipt(receipt, { actorId: value.actorId, requestKey: value.requestKey,
    zoneId: value.zoneId, metadataRevision: value.metadataRevision });
  return transact(value.actorId, "readwrite", guard, (raw, store) => {
    if (raw === undefined) return false;
    if (!same(decode(raw, value.actorId), value)) throw incompatible();
    store.delete(key(value.actorId)); return true;
  });
}
