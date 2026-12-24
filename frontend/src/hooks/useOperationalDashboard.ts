"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useAuthStore } from "@/stores/authStore";
import {
  captureAuthSession,
  getCredentialGeneration,
  isCurrentAuthSession,
  onCredentialsChanged,
} from "@/lib/auth-session";
import { RequestScope } from "@/lib/request-scope";
import {
  DashboardMode,
  DashboardSnapshot,
  getOperationalDashboard,
} from "@/services/operational-dashboard.service";

type State = {
  key: string;
  data: DashboardSnapshot | null;
  loading: boolean;
  error: string | null;
};

export function useOperationalDashboard(mode: DashboardMode, days: number) {
  const { user, isAuthenticated, sessionRevision } = useAuthStore();
  const generation = useSyncExternalStore(
    onCredentialsChanged,
    getCredentialGeneration,
    () => 0,
  );
  const allowed =
    isAuthenticated &&
    !!user &&
    (user.role === "SUPERADMIN" ||
      user.role === "GERENTE" ||
      (mode === "operator" && user.role === "OPERADOR"));
  const identityKey = `${isAuthenticated}:${user?.id}:${user?.role}:${sessionRevision}:${generation}:${mode}:${days}`;
  const [reload, setReload] = useState(0);
  const requestedReload = useRef(0);
  const key = `${identityKey}:${reload}`;
  const [state, setState] = useState<State>({
    key: "",
    data: null,
    loading: false,
    error: null,
  });
  const alive = useRef(false);
  const liveView = useRef(key); liveView.current = key;
  const visibleState = useRef(state); visibleState.current = state;
  const refresh = useCallback(() => {
    requestedReload.current += 1;
    setReload(requestedReload.current);
  }, []);

  useEffect(() => {
    alive.current = true;
    const scope = new RequestScope();
    let active = true;
    setState({ key, data: null, loading: allowed, error: null });
    if (allowed) {
      const session = captureAuthSession();
      if (!session.accessToken) {
        setState({
          key,
          data: null,
          loading: false,
          error: "La sesión no está disponible. Vuelve a iniciar sesión.",
        });
      } else {
        void scope
          .run((signal) => getOperationalDashboard(mode, days, signal))
          .then(
            (data) => {
              if (active && isCurrentAuthSession(session))
                setState({ key, data, loading: false, error: null });
            },
            () => {
              if (active && isCurrentAuthSession(session))
                setState({
                  key,
                  data: null,
                  loading: false,
                  error:
                    "No se pudieron consultar las métricas. Intenta actualizar.",
                });
            },
          );
      }
    }
    return () => {
      alive.current = false;
      active = false;
      scope.cancelAll();
    };
  }, [key, allowed, mode, days, reload]);

  const currentSnapshot = (): DashboardSnapshot => {
    const live = useAuthStore.getState();
    const liveKey = `${live.isAuthenticated}:${live.user?.id}:${live.user?.role}:${live.sessionRevision}:${getCredentialGeneration()}:${mode}:${days}:${reload}`;
    if (reload !== requestedReload.current || !alive.current || liveView.current !== key || visibleState.current !== state || !allowed || key !== liveKey || state.key !== key || state.loading || state.error || !state.data)
      throw Error("La consulta operativa ya no está disponible para esta sesión.");
    return state.data;
  };
  return {
    allowed,
    currentSnapshot,
    refresh,
    data: allowed && state.key === key ? state.data : null,
    loading: allowed && (state.key !== key || state.loading),
    error: allowed && state.key === key ? state.error : null,
  };
}
