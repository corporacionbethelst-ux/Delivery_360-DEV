"use client";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { ManagerAssignment } from "@/components/orders/ManagerAssignment";
import { OrderReadView } from "@/components/orders/OrderReadView";
import { useAuthStore } from "@/stores/authStore";
import { useOrderDetail } from "@/hooks/useOrderDetail";

export default function StaffOrderAssignmentPage() {
  const params = useParams() as { id?: string };
  return <ManagerPageBoundary scope={`staff-order-assignment:${params.id ?? ""}`} roles={["SUPERADMIN", "GERENTE", "OPERADOR"]}>
    <Content id={params.id ?? ""}/>
  </ManagerPageBoundary>;
}
function Content({ id }: { id: string }) {
  const read = useOrderDetail(id), [busy, setBusy] = useState(false);
  const { user } = useAuthStore();
  return <OrderReadView mode={user?.role === "OPERADOR" ? "operator" : "manager"} read={read} busy={busy}>
    {read.data && <ManagerAssignment key={read.data.id} read={read} onBusy={setBusy}/>}
  </OrderReadView>;
}
