import { readCreationLookupFile, serializeCreationLookupFile } from "@/lib/order-creation-lookup-file";
import { validateCreationReceipt } from "@/services/order-creation.service";

const database = "delivery360-creation-lookup-v1", storeName = "keys";
type Guard = () => void;
const incompatible = () => new Error("Copia de clave no disponible");
function account(owner: string) {
  serializeCreationLookupFile(owner, owner);
  return owner;
}
function decode(raw: unknown, owner: string): string {
  if (typeof raw !== "string") throw incompatible();
  return readCreationLookupFile(raw, owner);
}
/** One bounded transaction per explicit action. No HTTP, credentials or form data. */
function transact<T>(actor: string, mode: IDBTransactionMode, guard: Guard,
  action: (raw: unknown, store: IDBObjectStore) => T): Promise<T> {
  const actorKey = account(actor);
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
/** One slot per account; an occupied or damaged copy is never overwritten. */
export function saveCreationLookupCopy(owner: string, requestKey: string, guard: Guard): Promise<void> {
  const raw = serializeCreationLookupFile(owner, requestKey).contents;
  return transact(owner, "readwrite", guard, (existing, store) => {
    if (existing !== undefined) throw incompatible();
    store.add(raw, account(owner));
  });
}
/** Explicit read only. It does not reserve a creation or alter a tab reminder. */
export function loadCreationLookupCopy(owner: string, guard: Guard): Promise<string | null> {
  return transact(owner, "readonly", guard, raw => raw === undefined ? null : decode(raw, owner));
}
/** Retire only this key after validating the exact complete server receipt. */
export function removeVerifiedCreationLookupCopy(owner: string, requestKey: string, receipt: unknown, guard: Guard): Promise<boolean> {
  validateCreationReceipt(receipt, owner, requestKey);
  return transact(owner, "readwrite", guard, (raw, store) => {
    if (raw === undefined) return false;
    if (decode(raw, owner) !== requestKey) throw incompatible();
    store.delete(account(owner)); return true;
  });
}

/** Explicit manual retirement of a private reference; never proof or cancellation. */
export function removeReviewedCreationLookupCopy(owner: string, requestKey: string, reviewed: boolean, guard: Guard): Promise<boolean> {
  serializeCreationLookupFile(owner, requestKey);
  if (reviewed !== true) throw incompatible();
  return transact(owner, "readwrite", guard, (raw, store) => {
    if (raw === undefined) return false;
    if (decode(raw, owner) !== requestKey) throw incompatible();
    store.delete(account(owner)); return true;
  });
}
