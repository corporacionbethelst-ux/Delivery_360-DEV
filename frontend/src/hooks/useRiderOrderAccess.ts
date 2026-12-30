"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/stores/authStore";
import { getCredentialGeneration } from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { riderOrderDetailPath, riderTransitionDirectory, unknownRiderTransitionDirectory } from "@/lib/rider-transition-reminder";

export function useRiderOrderAccess() {
  const router = useRouter(), { user } = useAuthStore();
  const owner = user?.id, role = user?.role;
  const [generation] = useState(() => getCredentialGeneration());
  const alive = useRef(false), identity = useRef({ owner, role });
  identity.current = { owner, role };
  const [snapshot, setSnapshot] = useState(unknownRiderTransitionDirectory);
  const current = useCallback(() => {
    try {
      const live = useAuthStore.getState();
      return alive.current && generation === getCredentialGeneration() && !!owner && role === "REPARTIDOR" &&
        identity.current.owner === owner && identity.current.role === role &&
        live.isAuthenticated && live.user?.is_active === true && live.user.id === owner && live.user.role === role;
    } catch { return false; }
  }, [generation, owner, role]);
  const refresh = useCallback(() => {
    if (!current()) {
      if (alive.current) setSnapshot(unknownRiderTransitionDirectory());
      return unknownRiderTransitionDirectory();
    }
    try {
      const task = capturePrivateTask(), next = riderTransitionDirectory(owner);
      task.assertCurrent();
      if (current()) setSnapshot(next);
      return next;
    } catch {
      const next = { ready: false, error: true, entries: [] };
      if (current()) setSnapshot(next);
      return next;
    }
  }, [current, owner]);
  useEffect(() => {
    alive.current = true;
    refresh();
    const visibility = () => { if (document.visibilityState === "visible") refresh(); };
    const storage = (event: StorageEvent) => {
      if (event.key === null || event.key?.startsWith("delivery360-rider-transition-v1:")) refresh();
    };
    window.addEventListener("focus", refresh);
    window.addEventListener("storage", storage);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      alive.current = false;
      window.removeEventListener("focus", refresh);
      window.removeEventListener("storage", storage);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [refresh]);
  const open = (id: string) => {
    if (!current()) return false;
    try {
      const task = capturePrivateTask(), path = riderOrderDetailPath(id);
      task.assertCurrent();
      if (!current()) return false;
      router.push(path);
      return true;
    } catch { return false; }
  };
  return { snapshot, refresh, open };
}
