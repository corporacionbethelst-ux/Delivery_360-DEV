"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { capturePrivateTask } from "@/lib/private-task";
import {
  deliveryAccessDenied,
  type DeliveryDetailRecord,
} from "@/lib/delivery-detail";
import { readDeliveryDetail } from "@/services/delivery-detail.service";

export function useDeliveryDetail(id: string) {
  const [state, set] = useState<{
    id: string;
    data: DeliveryDetailRecord | null;
    loading: boolean;
    error: string | null;
  }>({ id, data: null, loading: true, error: null });
  const alive = useRef(false),
    sequence = useRef(0);
  const load = useCallback(async () => {
    if (!alive.current) return;
    const ticket = ++sequence.current;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    const current = () =>
      alive.current &&
      sequence.current === ticket &&
      (!task || task.isCurrent());
    set((s) => ({
      id,
      data: s.id === id ? s.data : null,
      loading: true,
      error: null,
    }));
    try {
      task = capturePrivateTask();
      const data = await readDeliveryDetail(id);
      if (current()) set({ id, data, loading: false, error: null });
    } catch (error) {
      if (current())
        set((s) => ({
          id,
          data: deliveryAccessDenied(error) || s.id !== id ? null : s.data,
          loading: false,
          error: deliveryAccessDenied(error)
            ? "Acceso no confirmado. Revisa tu sesión y permisos."
            : error instanceof Error &&
                error.message === "La respuesta pertenece a otra entrega."
              ? error.message
              : "No se pudo comprobar la entrega. Reintenta la consulta; no se han realizado cambios.",
        }));
    }
  }, [id]);
  useEffect(() => {
    alive.current = true;
    void load();
    return () => {
      alive.current = false;
      sequence.current++;
    };
  }, [load]);
  return {
    ...(state.id === id
      ? state
      : { id, data: null, loading: true, error: null }),
    load,
  };
}
