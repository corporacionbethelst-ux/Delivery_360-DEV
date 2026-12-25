"use client";
import { useCallback, useEffect, useRef, useState } from "react";

export const FLEET_READ_TIMEOUT_MS = 30_000;

export interface FleetReadLease {
  readonly signal: AbortSignal;
  assertCurrent(): void;
  finish(): void;
}
type PendingRead = {
  controller: AbortController;
  timer?: ReturnType<typeof setTimeout>;
};

/** Cancelling a read releases only its own UI lease, never a newer request. */
export function useCancellableFleetRead() {
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);
  const pending = useRef<PendingRead>();

  const retire = useCallback((read: PendingRead, abort: boolean) => {
    if (pending.current !== read) return false;
    pending.current = undefined;
    clearTimeout(read.timer);
    if (abort) read.controller.abort();
    if (alive.current) setBusy(false);
    return true;
  }, []);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      if (pending.current) retire(pending.current, true);
    };
  }, [retire]);

  function start(onTimeout: () => void): FleetReadLease | null {
    if (!alive.current || pending.current) return null;
    const read: PendingRead = { controller: new AbortController() };
    pending.current = read;
    setBusy(true);
    read.timer = setTimeout(() => {
      if (!alive.current || !retire(read, true)) return;
      onTimeout();
    }, FLEET_READ_TIMEOUT_MS);
    return {
      signal: read.controller.signal,
      assertCurrent() {
        if (
          !alive.current ||
          pending.current !== read ||
          read.controller.signal.aborted
        )
          throw Error("La consulta ya fue retirada.");
      },
      finish() {
        retire(read, false);
      },
    };
  }

  return {
    busy,
    start,
    isPending: () => !!pending.current,
    cancel: () => (pending.current ? retire(pending.current, true) : false),
  };
}
