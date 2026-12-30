import { api } from "@/lib/api";
import { capturePrivateTask } from "@/lib/private-task";
import { checkedFinancialReminder, validateFinancialRequestReference, type FinancialRequestReminder, type FinancialRequestReference } from "@/lib/financial-request-reminder";
import { customerCollectionsService } from "@/services/customer-collections.service";
import { customerRefundsService } from "@/services/customer-refunds.service";
import type { CustomerCollection } from "@/lib/customer-collections";
import type { CustomerRefund } from "@/lib/customer-refunds";

export type FinancialRecovery =
  | { domain: "collections"; reference: FinancialRequestReference; receipt: CustomerCollection }
  | { domain: "refunds"; reference: FinancialRequestReference; receipt: CustomerRefund };

export async function recoverFinancialRequest(intent: FinancialRequestReminder): Promise<FinancialRecovery> {
  checkedFinancialReminder(intent, intent.owner, intent.order, intent.domain);
  const task = capturePrivateTask();
  const raw = await api.get<unknown>(`/financial-requests/orders/${intent.order}/${intent.kind}/${intent.key}`);
  task.assertCurrent();
  const reference = validateFinancialRequestReference(raw, intent);
  if (intent.domain === "collections") {
    const receipt = await customerCollectionsService.receipt(intent.order, reference.collection_id);
    task.assertCurrent();
    if (receipt.id !== reference.collection_id ||
        (intent.kind === "collection_declare" ? receipt.request_key !== intent.key || receipt.declared_by !== intent.owner
          : !receipt.review || receipt.review.id !== reference.record_id || receipt.review.request_key !== intent.key || receipt.review.reviewed_by !== intent.owner))
      throw Error("El comprobante no corresponde a la solicitud original.");
    return { domain: "collections", reference, receipt };
  }
  const receipt = await customerRefundsService.receipt(intent.order, reference.refund_id!);
  task.assertCurrent();
  if (receipt.id !== reference.refund_id || receipt.collection_id !== reference.collection_id ||
      (intent.kind === "refund_request" ? receipt.request_key !== intent.key || receipt.requested_by !== intent.owner
        : receipt.revision < reference.revision!))
    throw Error("La devolución no corresponde a la referencia original.");
  const event = intent.kind === "refund_event" ? receipt.events.find(row => row.revision === reference.revision) : null;
  if (event && (event.id !== reference.record_id || event.request_key !== intent.key || event.actor_id !== intent.owner || event.kind !== intent.action))
    throw Error("El evento no corresponde a la solicitud original.");
  // Event metadata remains original even when the receipt has later events.
  return { domain: "refunds", reference, receipt };
}
