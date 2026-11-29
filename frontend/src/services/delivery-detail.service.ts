import { capturePrivateTask } from "@/lib/private-task";
import { checkedDeliveryDetail } from "@/lib/delivery-detail";
import { deliveryService } from "./delivery.service";

export async function readDeliveryDetail(id: string) {
  if (typeof id !== "string" || !id.trim() || id.length > 500)
    throw Error("Identidad de entrega inválida.");
  const task = capturePrivateTask();
  try {
    const raw = await deliveryService.getById(id);
    task.assertCurrent();
    return checkedDeliveryDetail(raw, id);
  } catch (error) {
    task.assertCurrent();
    throw error;
  }
}
