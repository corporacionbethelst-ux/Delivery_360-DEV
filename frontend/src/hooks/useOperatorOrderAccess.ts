"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/stores/authStore";
import { capturePrivateTask } from "@/lib/private-task";
import { getCredentialGeneration } from "@/lib/auth-session";
import { checkedOperatorOrder } from "@/lib/operator-order-detail";
import { mayAssign } from "@/lib/manager-order-assignment";
import { showAlert } from "@/lib/feedback";
import { useOrderAssignmentGuard } from "@/hooks/useOrderAssignmentGuard";
import { useOrderCancellationGuard } from "@/hooks/useOrderCancellationGuard";
import type { Order } from "@/services/order.service";

/** Eligibility is advisory; the destination re-reads and the server authorizes every write. */
export function canOfferStaffAssignment(order: Order): boolean {
  try {
    if ((order as Order & { assignment_review?: unknown }).assignment_review) return false;
    return mayAssign(checkedOperatorOrder(order, order.id));
  } catch { return false; }
}
export function useOperatorOrderAccess() {
  const { user } = useAuthStore(), router = useRouter();
  const [generation] = useState(() => getCredentialGeneration());
  const alive = useRef(false);
  const assignment = useOrderAssignmentGuard(user?.id);
  const cancellation = useOrderCancellationGuard(user?.id);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  function navigate(id: string, kind: "detail" | "assignment", review = false) {
    if (!alive.current || generation !== getCredentialGeneration() ||
        !user || !["SUPERADMIN", "GERENTE", "OPERADOR"].includes(user.role)) return false;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    try {
      task = capturePrivateTask();
      if (task.generation !== generation || !task.isCurrent()) return false;
      if (typeof id !== "string" || !id.trim() || id.length > 200 || /[\u0000-\u001f\u007f-\u009f]/u.test(id)) return false;
      if (kind === "assignment" && !review) {
        assignment.assertAllowed(id);
        cancellation.assertAllowed(id);
      }
      task.assertCurrent();
      if (!alive.current || generation !== getCredentialGeneration()) return false;
      router.push(kind === "detail"
        ? `/operator/orders/${encodeURIComponent(id)}`
        : `/manager/operations/orders/${encodeURIComponent(id)}/assignment`);
      return true;
    } catch {
      if (alive.current && generation === getCredentialGeneration() && (!task || task.isCurrent())) {
        assignment.refresh(); cancellation.refresh();
        showAlert("Revisa tu sesión y los recordatorios pendientes antes de continuar. No se envió ninguna asignación.");
      }
      return false;
    }
  }
  function entry(order: Order, blocked: boolean): "start" | "review" | null {
    if (blocked || !assignment.ready || !cancellation.ready || assignment.error || cancellation.error ||
        cancellation.isBlocked(order.id) ||
        (order as Order & { assignment_review?: unknown }).assignment_review) return null;
    if (assignment.entries.some(item => item.orderId === order.id)) return "review";
    return canOfferStaffAssignment(order) ? "start" : null;
  }
  return { assignment, cancellation, entry,
    openDetail: (id: string) => navigate(id, "detail"),
    openAssignment: (id: string, review = false) => navigate(id, "assignment", review),
    refresh: () => { assignment.refresh(); cancellation.refresh(); } };
}
