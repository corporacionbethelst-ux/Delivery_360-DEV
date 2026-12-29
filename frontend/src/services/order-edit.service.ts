import { orderQuoteId } from "@/lib/order-currency-quote";
import {
  orderService,
  type Order,
  type OrderUpdateInput,
} from "./order.service";
/** Additional field checks after the shared service verifies identity and exact pricing. */
export function assertOrderEditReceipt(
  id: string,
  payload: OrderUpdateInput,
  result: Order,
): void {
  orderQuoteId(id);
  if (result.id !== id) throw new Error("Comprobante de edición por confirmar");
  const fields = {
    pickup_address: "pickup_address",
    pickup_contact: "pickup_name",
    pickup_phone: "pickup_phone",
    delivery_address: "delivery_address",
    delivery_reference: "delivery_reference",
    delivery_instructions: "delivery_instructions",
    priority: "priority",
  } as const;
  for (const field of Object.keys(fields) as (keyof typeof fields)[]) {
    if (
      payload[field] !== undefined &&
      result[fields[field]] !== payload[field]
    )
      throw new Error("Comprobante de edición por confirmar");
  }
  if (
    payload.items &&
    (!result.pricing ||
      payload.items.length !== result.pricing.items.length ||
      payload.items.some(
        (item, i) =>
          item.product_name !== result.pricing!.items[i].product_name,
      ))
  )
    throw new Error("Artículos confirmados por revisar");
}
export async function saveOrderEdit(
  id: string,
  payload: OrderUpdateInput,
): Promise<Order> {
  orderQuoteId(id);
  const result = await orderService.update(id, payload);
  assertOrderEditReceipt(id, payload, result);
  return result;
}
