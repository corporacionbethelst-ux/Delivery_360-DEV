"use client";
import { useCallback, useEffect, useState } from "react";
import { capturePrivateTask } from "@/lib/private-task";
import { getCredentialGeneration, SessionChangedError } from "@/lib/auth-session";
import { assertNoCancellationReminder, cancellationSnapshot, type CancellationSnapshot } from "@/lib/order-cancellation-reminder";
const unknown = (): CancellationSnapshot => ({ ready: false, error: null, entries: [] });
export function useOrderCancellationGuard(owner: string | null | undefined) {
  const [generation] = useState(() => getCredentialGeneration());
  const [snapshot, setSnapshot] = useState<CancellationSnapshot>(unknown);
  const refresh = useCallback(() => {
    let next = unknown();
    try {
      const task = capturePrivateTask();
      if (task.generation !== generation) throw new SessionChangedError();
      next = cancellationSnapshot(owner);
      task.assertCurrent();
    } catch { next = unknown(); }
    setSnapshot(next);
    return next;
  }, [owner, generation]);
  useEffect(() => { refresh(); }, [refresh]);
  const assertAllowed = useCallback((order: string) => {
    const task = capturePrivateTask();
    if (task.generation !== generation) throw new SessionChangedError();
    assertNoCancellationReminder(owner, order);
    task.assertCurrent();
  }, [owner, generation]);
  const blocked = !snapshot.ready || !!snapshot.error;
  return { ...snapshot, refresh, assertAllowed, blocked,
    isBlocked: (order: string) => blocked || snapshot.entries.some(entry => entry.orderId === order) };
}
