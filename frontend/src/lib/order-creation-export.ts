import { validateCreationReceipt } from "@/services/order-creation.service";

export interface CreationExportIdentity {
  actorId: string;
  requestKey: string;
  orderId: string;
}

/** Local copy of a validated original receipt, never a creation request. */
export function serializeOrderCreationExport(value: unknown, expected: CreationExportIdentity) {
  const row = validateCreationReceipt(value, expected.actorId, expected.requestKey);
  if (row.order_id !== expected.orderId) throw Error("Comprobante de otra orden.");
  const receipt = {
    version: row.version,
    actor_id: row.actor_id,
    request_key: row.request_key,
    order_id: row.order_id,
    created_at: row.created_at,
    pricing: { version: row.pricing.version, revision: row.pricing.revision,
      currency: row.pricing.currency, subtotal: row.pricing.subtotal,
      delivery_fee: row.pricing.delivery_fee, total: row.pricing.total },
  };
  return {
    filename: `delivery360-comprobante-creacion-${row.request_key.toLowerCase()}.json`,
    contents: JSON.stringify({ format: "delivery360.order-creation-receipt", version: 1, receipt }, null, 2) + "\n",
  };
}

/** No HTTP, storage changes, credentials or implicit download. */
export function downloadOrderCreationExport(value: unknown, expected: CreationExportIdentity): void {
  const file = serializeOrderCreationExport(value, expected);
  const anchor = document.createElement("a");
  const url = URL.createObjectURL(new Blob([file.contents], { type: "application/json" }));
  try {
    anchor.href = url;
    anchor.download = file.filename;
    anchor.hidden = true;
    document.body.appendChild(anchor);
    anchor.click();
  } finally {
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
