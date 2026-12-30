"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { getCredentialGeneration } from "@/lib/auth-session";
import { capturePrivateTask } from "@/lib/private-task";
import { deliveryAccessDenied } from "@/lib/delivery-detail";
import {
  prepareOrderQuery,
  orderFilterKey,
  type OrderPageQuery,
  type PreparedOrderQuery,
} from "@/lib/order-page-query";
import {
  readOrderCatalogPage,
  type OrderCatalogPage,
} from "@/services/order-catalog-page.service";

interface Snapshot extends OrderCatalogPage {
  query: PreparedOrderQuery;
}
/** Read-only operator catalog. A draft never relabels an older verified page. */
export function useOperatorOrderPage(
  draft: OrderPageQuery,
  reader: typeof readOrderCatalogPage = readOrderCatalogPage,
) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [accessDenied, setAccessDenied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const alive = useRef(false),
    sequence = useRef(0);
  const generation = useRef(getCredentialGeneration());
  const latest = useRef<Snapshot | null>(null);
  const wanted = useRef(prepareOrderQuery());
  const load = useCallback(async (input: OrderPageQuery = wanted.current) => {
    const active = () =>
      alive.current && generation.current === getCredentialGeneration();
    if (!active()) return;
    let query: PreparedOrderQuery;
    try {
      query = prepareOrderQuery(input);
    } catch {
      setMessage(
        "Revisa el estado, el tamaño de página y la búsqueda de hasta 200 caracteres.",
      );
      return;
    }
    const ticket = ++sequence.current;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    const current = () =>
      active() && ticket === sequence.current && (!task || task.isCurrent());
    try {
      task = capturePrivateTask();
      if (!active()) return;
      wanted.current = query;
      setLoading(true);
      setError(null);
      setMessage(null);
      setNotice(null);
      let page = await reader(query);
      if (!current()) return;
      // One bounded corrective read; changes can continue between requests.
      // Neither response is treated as a snapshot spanning multiple pages.
      if (query.offset > 0 && query.offset >= page.total) {
        query = {
          ...query,
          offset: page.total
            ? Math.floor((page.total - 1) / query.limit) * query.limit
            : 0,
        };
        wanted.current = query;
        page = await reader(query);
        if (!current()) return;
        setNotice(
          "La consulta cambió. Se volvió a consultar una página dentro del rango informado.",
        );
      }
      const old = latest.current;
      if (
        old &&
        orderFilterKey(old.query) === orderFilterKey(query) &&
        Math.abs(old.query.offset - query.offset) === query.limit &&
        page.items.some((row) =>
          old.items.some((previous) => previous.id === row.id),
        )
      ) {
        throw Error("Las páginas cambiaron");
      }
      const next = { ...page, query };
      latest.current = next;
      setSnapshot(next);
      setAccessDenied(false);
    } catch (failure) {
      if (!current()) return;
      const denied = !task || deliveryAccessDenied(failure);
      if (denied) {
        setAccessDenied(true);
        latest.current = null;
        setSnapshot(null);
      }
      const text = denied
        ? "Acceso no confirmado. Revisa tu sesión y permisos."
        : "No se pudo comprobar la consulta. Se conserva la última página confirmada, si existe.";
      setError(text);
      setMessage(text);
      setNotice(null);
    } finally {
      if (current()) setLoading(false);
    }
  }, [reader]);
  useEffect(() => {
    const requests = sequence;
    alive.current = true;
    void load();
    return () => {
      alive.current = false;
      requests.current++;
    };
  }, [load]);
  let dirty = false;
  try {
    dirty =
      !!snapshot &&
      orderFilterKey(prepareOrderQuery(draft)) !==
        orderFilterKey(snapshot.query);
  } catch {
    dirty = true;
  }
  return {
    snapshot,
    accessDenied,
    loading,
    error,
    message,
    notice,
    dirty,
    blocked: loading || !!error || dirty || !snapshot,
    load,
    apply: () => load({ ...draft, offset: 0 }),
    refresh: () => load(latest.current?.query ?? wanted.current),
    retry: () => load(wanted.current),
    closeMessage: () => setMessage(null),
  };
}
