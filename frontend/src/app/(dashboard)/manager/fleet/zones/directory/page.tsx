"use client";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { ZoneDirectorySnapshot } from "@/components/zones/ZoneDirectorySnapshot";
export default function ZoneDirectoryPage() {
  return (
    <ManagerPageBoundary scope="zone-directory">
      <ZoneDirectorySnapshot />
    </ManagerPageBoundary>
  );
}
