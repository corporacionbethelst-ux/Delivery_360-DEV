import { readZoneDeletionReceipt } from "@/lib/zone-deletion-receipt";

export type ReceiptExportIdentity = Parameters<typeof readZoneDeletionReceipt>[1];

/** A local operational copy, not a signature or a file that authorizes a replay. */
export function serializeZoneReceiptExport(value: unknown, expected: ReceiptExportIdentity) {
  const row = readZoneDeletionReceipt(value, expected);
  const receipt = {
    version: row.version,
    actor_id: row.actor_id,
    request_key: row.request_key,
    zone_id: row.zone_id,
    metadata_revision: row.metadata_revision,
    created_at: row.created_at,
    result: { id: row.result.id, message: row.result.message,
      metadata_revision: row.result.metadata_revision },
  };
  return {
    filename: `delivery360-comprobante-zona-${row.request_key.toLowerCase()}.json`,
    contents: JSON.stringify({ format: "delivery360.zone-deletion-receipt", version: 1, receipt }, null, 2) + "\n",
  };
}

/** Explicit download only. No API, storage access, credentials or recovery request. */
export function downloadZoneReceiptExport(value: unknown, expected: ReceiptExportIdentity): void {
  const file = serializeZoneReceiptExport(value, expected);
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
