import { api } from "@/lib/api";
import { capturePrivateTask } from "@/lib/private-task";
import { moneyInput, priceOrder } from "@/lib/order-pricing";
import type { OrderCreateInput } from "@/services/order.service";

export interface OrderCreationReceipt {
  version: 1;
  request_key: string;
  actor_id: string;
  order_id: string;
  created_at: string;
  pricing: {
    version: 1;
    revision: 1;
    currency: "USD";
    subtotal: string;
    delivery_fee: string;
    total: string;
  };
}
const uuid = (value: unknown): value is string =>
  typeof value === "string" &&
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
const invalid = (): never => {
  throw Error("Comprobante de creación no verificable.");
};
export function validateCreationReceipt(
  value: unknown,
  owner: string,
  key: string,
): OrderCreationReceipt {
  if (
    !uuid(owner) ||
    !uuid(key) ||
    !value ||
    typeof value !== "object" ||
    Array.isArray(value)
  )
    return invalid();
  const r = value as OrderCreationReceipt;
  if (
    Object.keys(r).sort().join(",") !==
      "actor_id,created_at,order_id,pricing,request_key,version" ||
    r.version !== 1 ||
    r.actor_id !== owner ||
    r.request_key !== key ||
    !uuid(r.order_id) ||
    typeof r.created_at !== "string" ||
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(
      r.created_at,
    ) ||
    !Number.isFinite(Date.parse(r.created_at)) ||
    new Date(r.created_at).toISOString().slice(0, 19) !==
      r.created_at.slice(0, 19)
  )
    return invalid();
  const p = r.pricing;
  if (
    !p ||
    Object.keys(p).sort().join(",") !==
      "currency,delivery_fee,revision,subtotal,total,version" ||
    p.version !== 1 ||
    p.revision !== 1 ||
    p.currency !== "USD"
  )
    return invalid();
  for (const field of ["subtotal", "delivery_fee", "total"] as const) {
    if (typeof p[field] !== "string" || moneyInput(p[field]) !== p[field])
      return invalid();
  }
  const cents = (s: string) => BigInt(s.replace(".", ""));
  if (cents(p.subtotal) + cents(p.delivery_fee) !== cents(p.total))
    return invalid();
  return r;
}
const path = (owner: string, key: string) => {
  if (!uuid(owner) || !uuid(key)) return invalid();
  return `/orders/creation-requests/${encodeURIComponent(key)}`;
};
export const orderCreationService = {
  async create(owner: string, key: string, body: OrderCreateInput) {
    const url = path(owner, key),
      task = capturePrivateTask();
    const expected = priceOrder(
      body.items ?? [],
      body.delivery_fee ?? "0.00",
      body.subtotal ?? undefined,
    );
    const result = validateCreationReceipt(
      await api.post<unknown>(url, body),
      owner,
      key,
    );
    task.assertCurrent();
    if (
      ["subtotal", "delivery_fee", "total"].some(
        (k) => result.pricing[k as "total"] !== expected[k as "total"],
      )
    )
      return invalid();
    return result;
  },
  async receipt(owner: string, key: string) {
    const url = path(owner, key),
      task = capturePrivateTask();
    const value = await api.get<unknown>(url);
    task.assertCurrent();
    return validateCreationReceipt(value, owner, key);
  },
};
