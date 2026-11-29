"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { capturePrivateTask } from "@/lib/private-task";
import {
  orderAccessDenied,
  type OperatorOrderRecord,
} from "@/lib/operator-order-detail";
import { readOperatorOrder } from "@/services/operator-order-detail.service";

export function useOrderDetail(id: string) {
  const [state, set] = useState<{
    id: string;
    data: OperatorOrderRecord | null;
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
      const data = await readOperatorOrder(id);
      if (current()) {
        set({ id, data, loading: false, error: null });
        return data;
      }
    } catch (error) {
      if (current())
        set((s) => ({
          id,
          data: orderAccessDenied(error) || s.id !== id ? null : s.data,
          loading: false,
          error: orderAccessDenied(error)
            ? "Acceso no confirmado. Revisa tu sesión y permisos."
            : error instanceof Error &&
                error.message === "La respuesta pertenece a otra orden."
              ? error.message
              : "No se pudo comprobar la orden. Reintenta la consulta; no se han realizado cambios.",
        }));
    }
    return null;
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
    deny: () => {
      if (alive.current) {
        sequence.current++;
        set({
          id,
          data: null,
          loading: false,
          error: "Acceso no confirmado. Revisa tu sesión y permisos.",
        });
      }
    },
    accept: (data: OperatorOrderRecord) => {
      if (alive.current && data.id === id) {
        sequence.current++;
        set({ id, data, loading: false, error: null });
      }
    },
  };
}
