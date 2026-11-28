"use client";
import { useParams } from "next/navigation";
import ScopedShifts from "@/components/shifts/ShiftWorkspace";
export default function Page() {
  const params = useParams<{ id: string }>();
  return <ScopedShifts mode="detail" id={params.id} />;
}
