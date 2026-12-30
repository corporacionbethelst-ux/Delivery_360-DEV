import { orderQuoteId } from "@/lib/order-currency-quote";
import type { RefundAction } from "@/lib/customer-refunds";

export type FinancialDomain = "collections" | "refunds";
export type FinancialRequestKind = "collection_declare" | "collection_review" | "refund_request" | "refund_event";
const actions: readonly RefundAction[] = ["APROBAR", "RECHAZAR", "DECLARAR_EJECUCION", "VERIFICAR_DEVOLUCION", "OBSERVAR_EJECUCION", "CONFIRMAR_NO_EJECUTADA", "ANULAR_APROBACION"];
export interface FinancialRequestReminder {
  version: 1;
  owner: string;
  order: string;
  domain: FinancialDomain;
  kind: FinancialRequestKind;
  key: string;
  target: string | null;
  action: RefundAction | null;
  revision: number | null;
}
export interface FinancialReminderSnapshot {
  ready: boolean;
  raw: string | null;
  intent: FinancialRequestReminder | null;
  invalid: boolean;
}
export interface FinancialRequestReference {
  version: 1;
  scope: "manual_financial_request";
  bank_verified: false;
  kind: FinancialRequestKind;
  request_key: string;
  actor_id: string;
  order_id: string;
  record_id: string;
  collection_id: string;
  refund_id: string | null;
  action: RefundAction | null;
  revision: number | null;
}
const fail = (): never => { throw Error("La referencia financiera no se pudo comprobar."); };
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== "object" || Array.isArray(value)) return fail();
  return value as Record<string, unknown>;
};
export const unknownFinancialReminder = (): FinancialReminderSnapshot => ({ ready: false, raw: null, intent: null, invalid: false });
export function financialReminderKey(owner: string, order: string, domain: FinancialDomain) {
  orderQuoteId(owner); orderQuoteId(order);
  if (!["collections", "refunds"].includes(domain)) return fail();
  return `delivery360-financial-request-v1:${domain}:${owner}:${order}`;
}
export function checkedFinancialReminder(value: unknown, owner: string, order: string, domain: FinancialDomain): FinancialRequestReminder {
  const v = object(value);
  if (Object.keys(v).sort().join(",") !== "action,domain,key,kind,order,owner,revision,target,version" ||
      v.version !== 1 || v.owner !== owner || v.order !== order || v.domain !== domain) return fail();
  orderQuoteId(v.owner); orderQuoteId(v.order); orderQuoteId(v.key);
  const kinds = domain === "collections" ? ["collection_declare", "collection_review"] : ["refund_request", "refund_event"];
  if (!kinds.includes(v.kind as string)) return fail();
  if (v.kind === "collection_declare") { if (v.target !== null) return fail(); }
  else orderQuoteId(v.target);
  if (v.kind === "refund_event" ? !actions.includes(v.action as RefundAction) || !Number.isSafeInteger(v.revision) || (v.revision as number) < 1 || (v.revision as number) > 2147483647 : v.action !== null || v.revision !== null) return fail();
  return v as unknown as FinancialRequestReminder;
}
export function financialReminderSnapshot(owner: string, order: string, domain: FinancialDomain): FinancialReminderSnapshot {
  try {
    const raw = sessionStorage.getItem(financialReminderKey(owner, order, domain));
    if (raw === null) return { ready: true, raw, intent: null, invalid: false };
    try {
      if (raw.length > 2048) return fail();
      return { ready: true, raw, intent: checkedFinancialReminder(JSON.parse(raw), owner, order, domain), invalid: false };
    } catch { return { ready: true, raw, intent: null, invalid: true }; }
  } catch { return unknownFinancialReminder(); }
}
export function reserveFinancialReminder(intent: FinancialRequestReminder): string {
  const checked = checkedFinancialReminder(intent, intent.owner, intent.order, intent.domain);
  const before = financialReminderSnapshot(intent.owner, intent.order, intent.domain);
  if (!before.ready || before.invalid) throw Error("No se pudo conservar la referencia. Revisa el aviso antes de enviar.");
  const raw = JSON.stringify(checked);
  if (before.raw !== null) {
    if (!before.intent || JSON.stringify(before.intent) !== raw) throw Error("Hay otra solicitud pendiente de revisión.");
    return before.raw;
  }
  sessionStorage.setItem(financialReminderKey(intent.owner, intent.order, intent.domain), raw);
  const after = financialReminderSnapshot(intent.owner, intent.order, intent.domain);
  if (!after.ready || after.invalid || after.raw !== raw) throw Error("No se conservó la referencia antes del envío.");
  return raw;
}
/** A local warning only. Retirement never confirms rejection or cancels a write. */
export function clearFinancialReminder(owner: string, order: string, domain: FinancialDomain, raw: string) {
  const key = financialReminderKey(owner, order, domain);
  if (sessionStorage.getItem(key) !== raw) throw Error("La referencia cambió; consulta otra vez.");
  sessionStorage.removeItem(key);
  if (sessionStorage.getItem(key) !== null) throw Error("No se pudo retirar el aviso.");
}
export function validateFinancialRequestReference(value: unknown, intent: FinancialRequestReminder): FinancialRequestReference {
  checkedFinancialReminder(intent, intent.owner, intent.order, intent.domain);
  const v = object(value);
  if (v.version !== 1 || v.scope !== "manual_financial_request" || v.bank_verified !== false ||
      v.kind !== intent.kind || v.request_key !== intent.key || v.actor_id !== intent.owner || v.order_id !== intent.order) return fail();
  orderQuoteId(v.record_id); orderQuoteId(v.collection_id);
  if (intent.domain === "collections") {
    if (v.refund_id !== null || v.action !== null || v.revision !== null) return fail();
    if (intent.kind === "collection_declare" ? v.record_id !== v.collection_id : v.collection_id !== intent.target) return fail();
  } else {
    orderQuoteId(v.refund_id);
    if (intent.kind === "refund_request") {
      if (v.record_id !== v.refund_id || v.collection_id !== intent.target || v.action !== null || v.revision !== null) return fail();
    } else if (v.refund_id !== intent.target || v.action !== intent.action || v.revision !== intent.revision ||
        !Number.isSafeInteger(v.revision) || (v.revision as number) < 1 || (v.revision as number) > 2147483647) return fail();
  }
  return v as unknown as FinancialRequestReference;
}
