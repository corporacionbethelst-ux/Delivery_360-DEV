"use client";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";
import { RiderDirectorySnapshot } from "@/components/riders/RiderDirectorySnapshot";
export default function RiderDirectoryPage() {
  return (
    <ManagerPageBoundary scope="rider-directory-snapshot">
      <RiderDirectorySnapshot />
    </ManagerPageBoundary>
  );
}
