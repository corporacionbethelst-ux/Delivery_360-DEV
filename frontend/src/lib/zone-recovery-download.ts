import { serializeZoneDeletionRecovery, type PendingZoneDeletion } from "@/lib/zone-deletion-journal";

/** Called only by an explicit user action. Never contacts a business API. */
export function downloadZoneDeletionRecovery(value: PendingZoneDeletion): void {
  const raw = serializeZoneDeletionRecovery(value);
  const url = URL.createObjectURL(new Blob([raw], { type: "application/json" }));
  const anchor = document.createElement("a");
  try {
    anchor.href = url;
    anchor.download = "delivery360-solicitud-pendiente.json";
    anchor.hidden = true;
    document.body.appendChild(anchor);
    anchor.click();
  } finally {
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
