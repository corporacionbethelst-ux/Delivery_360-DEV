"use client";
import { useCallback, useEffect, useRef } from "react";
import { useAuthStore } from "@/stores/authStore";
import { getCredentialGeneration } from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";

/** Read the live store as well as credentials, before dispatch and after awaiting. */
export function useFinancialPanelSession(expectedOwner?: string) {
  const user = useAuthStore(state => state.user);
  const revision = useAuthStore(state => state.sessionRevision);
  const scope = useRef({ owner: user?.id, expectedOwner, role: user?.role, revision, generation: getCredentialGeneration() });
  const alive = useRef(false);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const current = useCallback(() => {
    try {
      const live = useAuthStore.getState(), s = scope.current;
      if ((s.expectedOwner !== undefined && s.owner !== s.expectedOwner) || !alive.current || !live.isAuthenticated || live.user?.is_active !== true ||
          live.user.id !== s.owner || live.user.role !== s.role || live.sessionRevision !== s.revision ||
          s.generation !== getCredentialGeneration()) return false;
      const task = capturePrivateTask(); task.assertCurrent();
      return task.generation === s.generation;
    } catch { return false; }
  }, []);
  return { current, owner: scope.current.owner ?? "" };
}
