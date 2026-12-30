"use client";
import { useCallback, useEffect, useState } from "react";
import { capturePrivateTask } from "@/lib/private-task";
import { getCredentialGeneration, SessionChangedError } from "@/lib/auth-session";
import { assignmentReminders, assertNoAssignmentIntent, type AssignmentReminderSnapshot } from "@/lib/manager-order-assignment";

const unknown = (): AssignmentReminderSnapshot => ({ ready: false, error: null, entries: [] });
export function useOrderAssignmentGuard(owner: string | null | undefined) {
  const [generation] = useState(() => getCredentialGeneration());
  const [snapshot, setSnapshot] = useState<AssignmentReminderSnapshot>(unknown);
  const refresh = useCallback(() => {
    let next = unknown();
    try {
      const task = capturePrivateTask();
      if (task.generation !== generation) throw new SessionChangedError();
      next = assignmentReminders(owner);
      task.assertCurrent();
    } catch { next = unknown(); }
    setSnapshot(next);
    return next;
  }, [owner, generation]);
  useEffect(() => { refresh(); }, [refresh]);
  const assertAllowed = useCallback((order: string) => {
    const task = capturePrivateTask();
    if (task.generation !== generation) throw new SessionChangedError();
    assertNoAssignmentIntent(owner, order);
    task.assertCurrent();
  }, [owner, generation]);
  const blocked = !snapshot.ready || !!snapshot.error;
  return { ...snapshot, refresh, assertAllowed, blocked,
    isBlocked: (order: string) => blocked || snapshot.entries.some(entry => entry.orderId === order) };
}
