"use client";
import { useParams } from "next/navigation";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { OrderReadView } from "@/components/orders/OrderReadView";
import { useOrderDetail } from "@/hooks/useOrderDetail";
export default function OperatorOrderDetailPage() {
  const params = useParams() as { id?: string };
  return (
    <ManagerPageBoundary
      scope={`operator-order:${params.id ?? ""}`}
      roles={["SUPERADMIN", "GERENTE", "OPERADOR"]}
    >
      <Content id={params.id ?? ""} />
    </ManagerPageBoundary>
  );
}
function Content({ id }: { id: string }) {
  const read = useOrderDetail(id);
  return <OrderReadView read={read} />;
}
