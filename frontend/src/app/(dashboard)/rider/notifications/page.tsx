"use client";

import { NotificationInboxSession } from "@/components/notifications/NotificationInboxSession";
import { ManagerPageBoundary } from "@/components/layout/ManagerPageBoundary";

const RIDER_ROLES = ["REPARTIDOR"];
export default function RiderNotificationsPage() {
  return (
    <ManagerPageBoundary scope="rider-private-inbox" roles={RIDER_ROLES}>
      <NotificationInboxSession />
    </ManagerPageBoundary>
  );
}
