import { DeliveryStatus } from "@/types/delivery";
import { isDeliveryTerminal } from "@/lib/delivery-status";

/** A local warning only: never a receipt, idempotency key or replay queue. */
export interface RiderTransitionIntent {
  version: 1;
  owner: string;
  order: string;
  delivery: string;
  target: string;
  key: string;
}
export interface RiderTransitionSnapshot {
  ready: boolean;
  raw: string | null;
  intent: RiderTransitionIntent | null;
  invalid: boolean;
}
const targets = ["EN_PICKUP", "EN_ROUTE", "EN_DESTINO", "COMPLETADA", "FALLIDA"];
const reference = (value: unknown): value is string =>
  typeof value === "string" && !!value.trim() && value.length <= 200 &&
  !/[\u0000-\u001f\u007f-\u009f]/u.test(value);
const record = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === "object" && !Array.isArray(value);
export const unknownRiderTransition = (): RiderTransitionSnapshot =>
  ({ ready: false, raw: null, intent: null, invalid: false });
export function riderTransitionStorageKey(owner: string, order: string) {
  if (!reference(owner) || !reference(order)) throw Error("Referencia no verificable.");
  return `delivery360-rider-transition-v1:${encodeURIComponent(owner)}:${encodeURIComponent(order)}`;
}
function checked(value: unknown, owner: string, order: string): RiderTransitionIntent {
  if (!record(value) || Object.keys(value).sort().join(",") !== "delivery,key,order,owner,target,version" ||
      value.version !== 1 || value.owner !== owner || value.order !== order ||
      !reference(value.owner) || !reference(value.order) || !reference(value.delivery) ||
      !reference(value.key) || value.key.length > 100 ||
      typeof value.target !== "string" || !targets.includes(value.target))
    throw Error("Recordatorio no verificable.");
  return value as unknown as RiderTransitionIntent;
}
export function riderTransitionSnapshot(owner: string | null | undefined, order: string): RiderTransitionSnapshot {
  try {
    if (!owner) return unknownRiderTransition();
    const raw = sessionStorage.getItem(riderTransitionStorageKey(owner, order));
    if (raw === null) return { ready: true, raw, intent: null, invalid: false };
    try {
      if (raw.length > 4096) throw Error("Recordatorio no verificable.");
      return { ready: true, raw, intent: checked(JSON.parse(raw), owner, order), invalid: false };
    } catch { return { ready: true, raw, intent: null, invalid: true }; }
  } catch { return unknownRiderTransition(); }
}
export function reserveRiderTransition(owner: string, order: string, delivery: string, target: string) {
  const previous = riderTransitionSnapshot(owner, order);
  if (!previous.ready || previous.raw !== null) throw Error("Revisa el recordatorio antes de enviar.");
  const intent = checked({ version: 1, owner, order, delivery, target, key: Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, "0")).join("") }, owner, order);
  const raw = JSON.stringify(intent);
  sessionStorage.setItem(riderTransitionStorageKey(owner, order), raw);
  const saved = riderTransitionSnapshot(owner, order);
  if (!saved.ready || saved.invalid || saved.raw !== raw) throw Error("No se conservó el recordatorio.");
  return raw;
}
/** Caller must separately verify the current session/read; compare exact bytes before removing. */
export function clearRiderTransition(owner: string, order: string, raw: string | null) {
  const name = riderTransitionStorageKey(owner, order);
  if (sessionStorage.getItem(name) !== raw) throw Error("El recordatorio cambió; consulta otra vez.");
  if (raw !== null) sessionStorage.removeItem(name);
  if (sessionStorage.getItem(name) !== null) throw Error("No se pudo retirar el recordatorio.");
}
export function verifiedRiderTransition(value: unknown, delivery: string, order: string, target: string): boolean {
  return record(value) && targets.includes(target) && value.id === delivery &&
    value.order_id === order && value.status === target;
}
export function checkedRiderDelivery(value: unknown, order: string): value is {
  id: string; order_id: string; status: string;
} {
  return record(value) && reference(value.id) && value.order_id === order &&
    typeof value.status === "string" && (Object.values(DeliveryStatus).includes(value.status as DeliveryStatus) || isDeliveryTerminal(value.status));
}
