"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { riderService } from "@/services/rider.service";
import { capturePrivateTask } from "@/lib/private-task";
import { onCredentialsChanged } from "@/lib/auth-session";
import { showAlert, toast } from "@/lib/feedback";
import { RiderPresence, type PresenceState } from "@/lib/rider-presence";

const initial: PresenceState = { phase: "offline", locationError: null };
export function useRiderPresence(riderId: string | null, initiallyOnline: boolean) {
  const [state, setState] = useState<PresenceState>(initial);
  const controller = useRef<RiderPresence | null>(null);
  const bootstrapOnline = useRef(initiallyOnline);
  bootstrapOnline.current = initiallyOnline;

  useEffect(() => {
    setState(initial);
    if (!riderId) return;
    let task: ReturnType<typeof capturePrivateTask>;
    try { task = capturePrivateTask(); } catch { return; }
    const bootstrap: PresenceState = { phase: bootstrapOnline.current ? "paused" : "offline", locationError: null };
    setState(bootstrap);
    let previous = bootstrap;
    const presence = new RiderPresence({
      geolocation: navigator.geolocation,
      now: () => performance.now(),
      isCurrent: task.isCurrent,
      sendHeartbeat: (lat, lng) => riderService.sendHeartbeat(riderId, lat, lng),
      setOffline: () => riderService.toggleOnline(riderId, false),
      publish: (next) => {
        setState(next);
        if (next.locationError && next.locationError !== previous.locationError) {
          showAlert(next.locationError, {
            title: next.phase === "unconfirmed" ? "Desconexión sin confirmar" : "Ubicación del repartidor",
          });
        }
        if (next.phase === "online" && previous.phase === "connecting") {
          toast.success("Tu ubicación fue confirmada. Estás en línea.");
        } else if (next.phase === "offline" && previous.phase === "disconnecting") {
          toast.success("Desconexión confirmada.");
        }
        previous = next;
      },
    }, bootstrapOnline.current);
    controller.current = presence;
    const unsubscribe = onCredentialsChanged(() => presence.dispose());
    // Observing an online profile never prompts for GPS or changes server state.
    // A later refresh cannot overwrite the local connection intent.
    return () => {
      unsubscribe();
      presence.dispose();
      if (controller.current === presence) controller.current = null;
    };
  }, [riderId]);

  const toggleOnlineMode = useCallback(() => controller.current?.toggle(), []);
  const disconnectOnlineMode = useCallback(() => controller.current?.goOffline(), []);
  return { ...state, toggleOnlineMode, disconnectOnlineMode };
}
