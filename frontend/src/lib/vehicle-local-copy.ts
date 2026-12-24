import {
  readVehicleLookupFile,
  serializeVehicleLookupFile,
} from "@/lib/vehicle-local-key";
import {
  readVehicleCreationReceipt,
  vehicleCreationUUID,
} from "@/lib/vehicle-creation-receipt";

const database = "delivery360-vehicle-lookup-v1",
  storeName = "keys";
type Guard = () => void;
const incompatible = () => new Error("Copia de clave no disponible");
function account(owner: string) {
  serializeVehicleLookupFile(owner, owner);
  return vehicleCreationUUID(owner);
}
function decode(raw: unknown, owner: string): string {
  if (typeof raw !== "string") throw incompatible();
  return readVehicleLookupFile(raw, owner);
}
/** One bounded transaction per explicit action. No HTTP, credentials or form data. */
function transact<T>(
  actor: string,
  mode: IDBTransactionMode,
  guard: Guard,
  action: (raw: unknown, store: IDBObjectStore) => T,
): Promise<T> {
  const actorKey = account(actor);
  return new Promise((resolve, reject) => {
    let db: IDBDatabase | undefined,
      tx: IDBTransaction | undefined,
      finished = false;
    const finish = (error?: unknown, result?: T) => {
      if (finished) return;
      finished = true;
      window.clearTimeout(timer);
      db?.close();
      if (error) reject(incompatible());
      else resolve(result as T);
    };
    const timer = window.setTimeout(() => {
      try {
        tx?.abort();
      } catch {}
      finish(incompatible());
    }, 4000);
    try {
      guard();
      const request = window.indexedDB.open(database, 1);
      request.onblocked = () => finish(incompatible());
      request.onerror = () => finish(incompatible());
      request.onupgradeneeded = () => {
        if (finished) {
          request.transaction?.abort();
          return;
        }
        request.result.createObjectStore(storeName);
      };
      request.onsuccess = () => {
        db = request.result;
        if (finished) {
          db.close();
          return;
        }
        db.onversionchange = () => db?.close();
        try {
          guard();
          tx = db.transaction(storeName, mode);
          const store = tx.objectStore(storeName),
            read = store.get(actorKey);
          let result: T;
          read.onsuccess = () => {
            try {
              guard();
              result = action(read.result, store);
            } catch {
              try {
                tx?.abort();
              } catch {}
              finish(incompatible());
            }
          };
          tx.oncomplete = () => finish(undefined, result);
          tx.onabort = tx.onerror = () => finish(incompatible());
        } catch {
          finish(incompatible());
        }
      };
    } catch {
      finish(incompatible());
    }
  });
}
/** One slot per account; an occupied or damaged copy is never overwritten. */
export function saveVehicleLookupCopy(
  owner: string,
  requestKey: string,
  guard: Guard,
): Promise<void> {
  const raw = serializeVehicleLookupFile(owner, requestKey).contents;
  return transact(owner, "readwrite", guard, (existing, store) => {
    if (existing !== undefined) throw incompatible();
    store.add(raw, account(owner));
  });
}
/** Explicit read only. It does not reserve a creation or alter a tab reminder. */
export function loadVehicleLookupCopy(
  owner: string,
  guard: Guard,
): Promise<string | null> {
  return transact(owner, "readonly", guard, (raw) =>
    raw === undefined ? null : decode(raw, owner),
  );
}
/** Retire only this key after validating the exact complete server receipt. */
export function removeVerifiedVehicleLookupCopy(
  owner: string,
  requestKey: string,
  receipt: unknown,
  guard: Guard,
): Promise<boolean> {
  const key = readVehicleCreationReceipt(
    receipt,
    owner,
    requestKey,
  ).request_key;
  return transact(owner, "readwrite", guard, (raw, store) => {
    if (raw === undefined) return false;
    if (decode(raw, owner) !== key) throw incompatible();
    store.delete(account(owner));
    return true;
  });
}
