/** Account/tab reminders only: never server receipts, queues or idempotency keys. */
const PREFIX = "delivery360:order-cancel:v1:";
const MAX_REMINDERS = 100;
const failure = () => new Error("No se pudo verificar el recordatorio de cancelación.");
function identifier(value: unknown): string {
  if (typeof value !== "string" || !value.trim() || value.length > 200 || /[\u0000-\u001f\u007f-\u009f]/u.test(value)) throw failure();
  return value;
}
const prefix = (owner: string) => PREFIX + encodeURIComponent(identifier(owner)) + ":";
const key = (owner: string, order: string) => prefix(owner) + encodeURIComponent(identifier(order));
export interface CancellationReminder { orderId: string; raw: string; valid: boolean; }
export interface CancellationSnapshot { ready: boolean; error: string | null; entries: CancellationReminder[]; }
export function readCancellationReminder(owner: string, order: string): CancellationReminder | null {
  const raw = sessionStorage.getItem(key(owner, order));
  if (raw === null) return null;
  let valid = false;
  if (raw.length <= 200) {
    try {
      const value: unknown = JSON.parse(raw);
      if (value && typeof value === "object" && !Array.isArray(value)) {
        const record = value as Record<string, unknown>;
        valid = Object.keys(record).sort().join(",") === "nonce,version" &&
          record.version === 1 && typeof record.nonce === "string" &&
          record.nonce.length === 32 && /^[a-f0-9]+$/i.test(record.nonce);
      }
    } catch { /* Preserve malformed evidence and keep the order blocked. */ }
  }
  return { orderId: order, raw, valid };
}
export function cancellationSnapshot(owner: string | null | undefined): CancellationSnapshot {
  if (!owner) return { ready: false, error: null, entries: [] };
  const entries: CancellationReminder[] = [];
  let unknown = false;
  try {
    const scope = prefix(owner);
    for (let i = 0; i < sessionStorage.length; i++) {
      const name = sessionStorage.key(i);
      if (!name?.startsWith(scope)) continue;
      try {
        const encoded = name.slice(scope.length), order = identifier(decodeURIComponent(encoded));
        if (encodeURIComponent(order) !== encoded) throw failure();
        const reminder = readCancellationReminder(owner, order);
        if (reminder) entries.push(reminder);
        if (entries.length > MAX_REMINDERS) { unknown = true; entries.length = MAX_REMINDERS; break; }
      } catch { unknown = true; }
    }
    return { ready: true, entries, error: unknown ? "Hay recordatorios que requieren revisión. Los nuevos comandos están bloqueados." : null };
  } catch {
    return { ready: false, entries: [], error: "No se pudo consultar el almacenamiento de esta pestaña. Reintenta su verificación antes de enviar cambios." };
  }
}
export function assertNoCancellationReminder(owner: string | null | undefined, order: string): void {
  const state = cancellationSnapshot(owner);
  if (!owner || !state.ready || state.error || readCancellationReminder(owner, order)) throw failure();
}
export function beginCancellationReminder(owner: string, order: string): string {
  assertNoCancellationReminder(owner, order);
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  const nonce = Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
  const raw = JSON.stringify({ version: 1, nonce });
  sessionStorage.setItem(key(owner, order), raw);
  if (readCancellationReminder(owner, order)?.raw !== raw) throw failure();
  return raw;
}
export function clearCancellationReminder(owner: string, order: string, expectedRaw: string | null): void {
  const name = key(owner, order);
  if (sessionStorage.getItem(name) !== expectedRaw) throw failure();
  sessionStorage.removeItem(name);
  if (sessionStorage.getItem(name) !== null) throw failure();
}
