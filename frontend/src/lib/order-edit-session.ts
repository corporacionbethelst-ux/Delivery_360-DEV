import { orderQuoteId } from "@/lib/order-currency-quote";
const key = (actor: string, order: string) =>
  `delivery360:order-edit-pending:v1:${orderQuoteId(actor)}:${orderQuoteId(order)}`;
const invalid = (): never => {
  throw new Error("Aviso local de edición por revisar");
};
/** Tab/account/order reminder only; never a server receipt or an idempotency key. */
export function pendingOrderEdit(actor: string, order: string): boolean {
  const raw = sessionStorage.getItem(key(actor, order));
  if (raw === null) return false;
  const value: unknown = JSON.parse(raw);
  if (
    !value ||
    typeof value !== "object" ||
    Array.isArray(value) ||
    (value as Record<string, unknown>).version !== 1
  )
    return invalid();
  return true;
}
export function beginOrderEdit(actor: string, order: string): void {
  const name = key(actor, order);
  if (sessionStorage.getItem(name) !== null) return invalid();
  const raw = JSON.stringify({ version: 1 });
  sessionStorage.setItem(name, raw);
  if (sessionStorage.getItem(name) !== raw) return invalid();
}
export function clearOrderEdit(actor: string, order: string): void {
  const name = key(actor, order);
  sessionStorage.removeItem(name);
  if (sessionStorage.getItem(name) !== null) return invalid();
}
