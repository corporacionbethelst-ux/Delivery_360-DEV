"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { getCredentialGeneration, onCredentialsChanged } from "@/lib/auth-session";
import { orderReadWaitSeconds } from "@/lib/order-read-wait";

/** A monotonic pause belongs to this mounted credential generation, never its replacement. */
export function useOrderReadWait() {
  const [seconds, setSeconds] = useState(0);
  const generation = useRef(getCredentialGeneration()).current;
  const alive = useRef(true), deadline = useRef(0);
  const timer = useRef<ReturnType<typeof setInterval>>();
  const active = useCallback(() => alive.current && generation === getCredentialGeneration(), [generation]);
  const stop = useCallback(() => { clearInterval(timer.current); timer.current = undefined; }, []);
  const remaining = useCallback(() => Math.max(0, Math.ceil((deadline.current - performance.now()) / 1000)), []);
  const canRead = useCallback(() => active() && remaining() === 0, [active, remaining]);
  const hold = useCallback((error: unknown) => {
    if (!active()) return false;
    const delay = orderReadWaitSeconds(error);
    if (!delay) return false;
    deadline.current = Math.max(deadline.current, performance.now() + delay * 1000);
    setSeconds(remaining());
    stop();
    timer.current = setInterval(() => {
      if (!active()) { stop(); return; }
      const left = remaining();
      setSeconds(left);
      if (!left) stop();
    }, 1000);
    return true;
  }, [active, remaining, stop]);
  useEffect(() => {
    alive.current = true;
    const unsubscribe = onCredentialsChanged(() => {
      if (generation !== getCredentialGeneration()) {
        stop(); deadline.current = 0;
        if (alive.current) setSeconds(0);
      }
    });
    return () => { alive.current = false; stop(); unsubscribe(); };
  }, [generation, stop]);
  return { seconds, waiting: seconds > 0, canRead, hold };
}
