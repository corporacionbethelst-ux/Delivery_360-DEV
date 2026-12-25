"use client";
import { useCallback, useEffect, useRef } from "react";
import { onCredentialsChanged, getCredentialGeneration, getStoredTokens, expireAuthSession, SessionChangedError } from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { useCancellableFleetRead, type FleetReadLease } from "@/hooks/useCancellableFleetRead";

export interface CatalogReadLease extends FleetReadLease {
  isCurrent(): boolean;
}

/** One deadline covers the whole catalog, including dependent tariff reads. */
export function useFleetCatalogRead() {
  const reads = useCancellableFleetRead();
  const generation = useRef(getCredentialGeneration()).current;
  const live = useRef(reads);
  live.current = reads;
  const cancel = useCallback(() => live.current.cancel(), []);
  useEffect(() => {
    const unsubscribe = onCredentialsChanged(() => { cancel(); });
    let expired = false;
    const observe = () => {
      if (!getStoredTokens().accessToken && !expired) {
        expired = true;
        expireAuthSession({ generation: getCredentialGeneration() });
      }
    };
    const storage = (event: StorageEvent) => {
      if (event.key === null || event.key === "access_token" || event.key === "refresh_token") observe();
    };
    const visibility = () => { if (document.visibilityState === "visible") observe(); };
    window.addEventListener("storage", storage);
    window.addEventListener("focus", observe);
    document.addEventListener("visibilitychange", visibility);
    return () => { unsubscribe(); window.removeEventListener("storage", storage); window.removeEventListener("focus", observe); document.removeEventListener("visibilitychange", visibility); };
  }, [cancel]);
  const begin = useCallback((onTimeout: () => void, replace = false): CatalogReadLease | null => {
    const owner = capturePrivateTask();
    if (owner.generation !== generation) throw new SessionChangedError();
    if (replace) live.current.cancel();
    const lease = live.current.start(() => { if (owner.isCurrent()) onTimeout(); });
    if (!lease) return null;
    const assertCurrent = () => { owner.assertCurrent(); lease.assertCurrent(); };
    return {
      ...lease,
      assertCurrent,
      isCurrent() { try { assertCurrent(); return true; } catch { return false; } },
    };
  }, [generation]);
  return { busy: reads.busy, begin, cancel };
}
