"use client";
import { useSyncExternalStore } from "react";
import { useAuthStore } from "@/stores/authStore";
import {
  getCredentialGeneration,
  onCredentialsChanged,
} from "@/lib/auth-session";
import { OperationalLiveMap } from "@/components/maps/OperationalLiveMap";
export default function ScopedOperationalMap() {
  const generation = useSyncExternalStore(
    onCredentialsChanged,
    getCredentialGeneration,
    () => 0,
  );
  const { user, sessionRevision, isAuthenticated } = useAuthStore();
  if (!user || !isAuthenticated || !user.is_active)
    return (
      <p className="p-6 text-slate-600">
        Inicia sesión para consultar el mapa.
      </p>
    );
  if (!["SUPERADMIN", "GERENTE", "OPERADOR"].includes(user.role))
    return (
      <p className="p-6 text-slate-600">
        Este mapa requiere acceso al portal de operaciones.
      </p>
    );
  return (
    <OperationalLiveMap
      key={JSON.stringify([generation, sessionRevision, user.id, user.role])}
      scopeGeneration={generation}
    />
  );
}
