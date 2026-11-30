"use client";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import {
  orderService,
  type Order,
  type OrderCreateInput,
} from "@/services/order.service";
import { capturePrivateTask } from "@/lib/private-task";
import {
  creationRaw,
  readCreationIntent,
  saveCreationIntent,
  clearCreationIntent,
  creationRejected,
  creationRejectionMessage,
} from "@/lib/order-creation-intent";
interface Pending {
  raw: string | null;
  invalid: boolean;
}
const empty: Pending = { raw: null, invalid: false };
export function useOrderCreation(owner: string) {
  const [pending, setPending] = useState<Pending>({ ...empty, invalid: true }),
    [checking, setChecking] = useState(true),
    [busy, setBusy] = useState(false),
    [created, setCreated] = useState<Order | null>(null),
    [message, setMessage] = useState<string | null>(null);
  const ownerRef = useRef(owner);
  ownerRef.current = owner;
  const alive = useRef(false),
    lock = useRef(false),
    pendingRef = useRef(pending);
  const update = (value: Pending) => {
    pendingRef.current = value;
    setPending(value);
  };
  function inspect() {
    let value: Pending;
    try {
      value = { raw: readCreationIntent(owner).raw, invalid: false };
    } catch {
      let raw = null;
      try {
        raw = creationRaw(owner);
      } catch {}
      value = { raw, invalid: true };
    }
    update(value);
    setChecking(false);
    return value;
  }
  useEffect(() => {
    alive.current = true;
    inspect();
    return () => {
      alive.current = false;
    };
  }, [owner]);
  const blocked =
    checking || busy || !!created || pending.invalid || pending.raw !== null;
  async function create(payload: OrderCreateInput) {
    if (lock.current || blocked) return;
    lock.current = true;
    let task: ReturnType<typeof capturePrivateTask> | undefined,
      raw: string | undefined;
    const current = () =>
      alive.current && ownerRef.current === owner && !!task?.isCurrent();
    try {
      task = capturePrivateTask();
      raw = saveCreationIntent(owner);
      update({ raw, invalid: false });
      setBusy(true);
      setMessage(null);
      const result = await orderService.create(payload);
      if (!current()) return;
      setCreated(result);
      try {
        clearCreationIntent(owner, raw);
        update(empty);
      } catch {
        inspect();
        setMessage(
          "La orden fue confirmada, pero el recordatorio local no se pudo cerrar. Conserva su ID y revisa la orden; no envíes el formulario otra vez.",
        );
      }
      toast.success("Orden creada y precio confirmado.");
    } catch (error) {
      if (
        !alive.current ||
        ownerRef.current !== owner ||
        (task && !task.isCurrent())
      )
        return;
      if (raw && creationRejected(error)) {
        try {
          clearCreationIntent(owner, raw);
          update(empty);
        } catch {
          inspect();
        }
        setMessage(creationRejectionMessage(error));
      } else if (raw) {
        inspect();
        setMessage(
          "No se pudo confirmar el resultado. La orden puede haberse creado. No se reenviará automáticamente: revisa el catálogo con un responsable antes de cerrar el recordatorio.",
        );
      } else {
        inspect();
        setMessage(
          "No se pudo preparar un envío seguro. Verifica tu sesión y el recordatorio local; no se solicitó crear una orden.",
        );
      }
    } finally {
      lock.current = false;
      if (
        alive.current &&
        ownerRef.current === owner &&
        (!task || task.isCurrent())
      )
        setBusy(false);
    }
  }
  function forget() {
    if (lock.current || busy || checking) return false;
    try {
      capturePrivateTask().assertCurrent();
      clearCreationIntent(owner, pendingRef.current.raw);
      update(empty);
      return true;
    } catch {
      inspect();
      setMessage(
        "No se pudo cerrar el recordatorio. Comprueba el almacenamiento y consulta otra vez; no se enviará una orden.",
      );
      return false;
    }
  }
  return {
    pending,
    checking,
    busy,
    created,
    blocked,
    message,
    setMessage,
    create,
    forget,
  };
}
