import { capturePrivateTask } from "@/lib/private-task";
import { checkedOperatorOrder } from "@/lib/operator-order-detail";
import { orderService } from "./order.service";
export async function readOperatorOrder(id: string) {
  if (typeof id !== "string" || !id.trim() || id.length > 500)
    throw Error("Identidad de orden inválida.");
  const task = capturePrivateTask();
  try {
    const raw = await orderService.getById(id);
    task.assertCurrent();
    return checkedOperatorOrder(raw, id);
  } catch (error) {
    task.assertCurrent();
    throw error;
  }
}
