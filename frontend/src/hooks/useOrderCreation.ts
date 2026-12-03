"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import type { OrderCreateInput } from "@/services/order.service";
import {
  orderCreationService,
  type OrderCreationReceipt,
} from "@/services/order-creation.service";
import { capturePrivateTask } from "@/lib/private-task";
import { getCredentialGeneration } from "@/lib/auth-session";
import {
  creationRaw,
  readCreationReview,
  saveReceiptedCreationIntent,
  clearCreationIntent,
} from "@/lib/order-creation-intent";
interface Pending {
  raw: string | null;
  invalid: boolean;
  requestKey?: string;
}
const empty: Pending = { raw: null, invalid: false };
export function useOrderCreation(owner: string) {
  const [pending, setPending] = useState<Pending>({ ...empty, invalid: true }),
    [checking, setChecking] = useState(true),
    [busy, setBusy] = useState(false),
    [reading, setReading] = useState(false),
    [created, setCreated] = useState<OrderCreationReceipt | null>(null),
    [message, setMessage] = useState<string | null>(null);
  const alive = useRef(false),
    lock = useRef(false),
    pendingRef = useRef(pending),
    ownerRef = useRef(owner),
    mountedGeneration = useRef(getCredentialGeneration());
  ownerRef.current = owner;
  const active = () =>
    alive.current &&
    ownerRef.current === owner &&
    mountedGeneration.current === getCredentialGeneration();
  const update = useCallback((value: Pending) => {
    pendingRef.current = value;
    setPending(value);
  }, []);
  const inspect = useCallback(() => {
    let value: Pending;
    try {
      const r = readCreationReview(owner);
      value = {
        raw: r.raw,
        invalid: false,
        requestKey: r.intent?.version === 2 ? r.intent.request_key : undefined,
      };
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
  }, [owner, update]);
  useEffect(() => {
    alive.current = true;
    inspect();
    return () => {
      alive.current = false;
    };
  }, [inspect]);
  const blocked =
    checking || busy || !!created || pending.invalid || pending.raw !== null;
  async function perform(payload?: OrderCreateInput) {
    if (
      !active() ||
      lock.current ||
      (payload
        ? blocked
        : checking ||
          busy ||
          !!created ||
          !pendingRef.current.requestKey ||
          pendingRef.current.invalid)
    )
      return;
    lock.current = true;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    let attempted = false;
    const current = () => active() && !!task?.isCurrent();
    try {
      task = capturePrivateTask();
      if (!active()) return;
      setBusy(true);
      setReading(!payload);
      setMessage(null);
      let review = pendingRef.current;
      if (payload) {
        const saved = saveReceiptedCreationIntent(owner);
        review = {
          raw: saved.raw,
          invalid: false,
          requestKey: saved.intent.request_key,
        };
        update(review);
      }
      if (!review.requestKey || !review.raw)
        throw Error("Sin clave verificable");
      attempted = true;
      const result = payload
        ? await orderCreationService.create(owner, review.requestKey, payload)
        : await orderCreationService.receipt(owner, review.requestKey);
      if (!current()) return;
      // A response for an overwritten local intent must not clear or confirm it.
      if (creationRaw(owner) !== review.raw)
        throw Error("Recordatorio cambiado");
      setCreated(result);
      toast.success(
        payload
          ? "Orden creada y precio original confirmado."
          : "Comprobante de creación recuperado sin reenviar.",
      );
    } catch {
      if (!active() || (task && !task.isCurrent())) return;
      inspect();
      setMessage(
        payload && !attempted
          ? "No se pudo preparar un envío seguro. Revisa sesión y almacenamiento; no se solicitó crear una orden."
          : payload
            ? "No se pudo confirmar el resultado. La orden puede haberse creado. Conserva el recordatorio y consulta su comprobante; no se reenviará automáticamente."
            : "El comprobante no está disponible o no pudo verificarse en esta lectura. Una creación puede seguir en curso. Conserva el recordatorio; no se enviará otra orden.",
      );
    } finally {
      lock.current = false;
      if (active() && (!task || task.isCurrent())) {
        setBusy(false);
        setReading(false);
      }
    }
  }
  function forget() {
    if (!active() || lock.current || busy || checking) return false;
    try {
      capturePrivateTask().assertCurrent();
      if (!active()) return false;
      clearCreationIntent(owner, pendingRef.current.raw);
      update(empty);
      return true;
    } catch {
      if (!active()) return false;
      inspect();
      setMessage(
        "No se pudo cerrar el recordatorio. Revisa almacenamiento y sesión; no se enviará otra orden.",
      );
      return false;
    }
  }
  return {
    pending,
    checking,
    busy,
    reading,
    created,
    blocked,
    message,
    setMessage,
    create: (payload: OrderCreateInput) => perform(payload),
    recover: () => perform(),
    forget,
  };
}
