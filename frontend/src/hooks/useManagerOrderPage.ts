"use client";
import { useEffect, useRef, useState } from "react";
import {
  readOrderCatalogPage,
  readOrderExport,
  OrderExportTooLarge,
  type OrderCatalogPage,
} from "@/services/order-catalog-page.service";
import {
  prepareOrderQuery,
  orderFilters,
  orderFilterKey,
  type OrderPageQuery,
  type PreparedOrderQuery,
} from "@/lib/order-page-query";
import {
  catalogReadFailure,
  catalogExportRows,
} from "@/lib/manager-order-catalog";
import { deliveryAccessDenied } from "@/lib/delivery-detail";
import { capturePrivateTask } from "@/lib/private-task";
import { downloadCSV } from "@/lib/csv-export";
import type { OperationalHttpOrder } from "@/lib/operational-catalog";
interface Snapshot extends OrderCatalogPage {
  query: PreparedOrderQuery;
}
export function useManagerOrderPage(
  draft: OrderPageQuery,
  events: {
    retire: () => void;
    read: (rows: OperationalHttpOrder[]) => void;
    locked?: boolean;
  },
) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null),
    [loading, setLoading] = useState(true),
    [error, setError] = useState<string | null>(null),
    [message, setMessage] = useState<string | null>(null),
    [exporting, setExporting] = useState(false);
  const [lastExport, setLastExport] = useState<{
    scope: "page" | "complete";
    rows: number;
    total: number;
  } | null>(null);
  const sequence = useRef(0),
    alive = useRef(true),
    exportLock = useRef(false),
    wanted = useRef(prepareOrderQuery()),
    snapshotRef = useRef(snapshot),
    eventsRef = useRef(events),
    draftRef = useRef(draft);
  snapshotRef.current = snapshot;
  eventsRef.current = events;
  draftRef.current = draft;
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      sequence.current++;
    };
  }, []);
  let dirty = false;
  try {
    dirty =
      !!snapshot &&
      orderFilterKey(prepareOrderQuery(draft)) !==
        orderFilterKey(snapshot.query);
  } catch {
    dirty = true;
  }
  const blocked =
    loading || exporting || !!error || dirty || !snapshot || !!events.locked;
  function deny(e: unknown) {
    setSnapshot(null);
    snapshotRef.current = null;
    eventsRef.current.retire();
    setError(catalogReadFailure(e));
  }
  function invalidateDenied(error: unknown) {
    if (!deliveryAccessDenied(error)) return;
    sequence.current++;
    deny(error);
    setLoading(false);
    setLastExport(null);
    setMessage(catalogReadFailure(error));
  }
  async function load(input: OrderPageQuery = wanted.current) {
    let query: PreparedOrderQuery;
    try {
      query = prepareOrderQuery(input);
    } catch {
      setMessage(
        "Revisa los filtros: utiliza un estado válido, una referencia de repartidor válida y hasta 200 caracteres de búsqueda.",
      );
      return null;
    }
    const n = ++sequence.current;
    if (
      !snapshotRef.current ||
      JSON.stringify(query) !== JSON.stringify(snapshotRef.current.query)
    )
      eventsRef.current.retire();
    wanted.current = query;
    setLoading(true);
    setError(null);
    setMessage(null);
    setLastExport(null);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    const current = () =>
      alive.current && sequence.current === n && !!task?.isCurrent();
    try {
      task = capturePrivateTask();
      const page = await readOrderCatalogPage(query);
      if (!current()) return null;
      const data = { ...page, query };
      setSnapshot(data);
      snapshotRef.current = data;
      eventsRef.current.read(page.items);
      return page.items;
    } catch (e) {
      if (
        !alive.current ||
        sequence.current !== n ||
        (task && !task.isCurrent())
      )
        return null;
      const msg = catalogReadFailure(e);
      if (deliveryAccessDenied(e) || !task) deny(task ? e : { status: 401 });
      else setError(msg);
      setMessage(task ? msg : null);
      return null;
    } finally {
      if (
        alive.current &&
        sequence.current === n &&
        (!task || task.isCurrent())
      )
        setLoading(false);
    }
  }
  async function apply() {
    if (loading || exporting || eventsRef.current.locked) return null;
    return load({ ...draftRef.current, offset: 0 });
  }
  function go(offset: number) {
    if (!blocked && snapshot) return load({ ...snapshot.query, offset });
    return Promise.resolve(null);
  }
  function resize(limit: number) {
    if (!blocked && snapshot)
      return load({ ...snapshot.query, limit, offset: 0 });
    return Promise.resolve(null);
  }
  async function exportRows(scope: "page" | "complete") {
    if (blocked || exportLock.current || !snapshotRef.current) return;
    const data = snapshotRef.current,
      n = sequence.current;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    exportLock.current = true;
    setExporting(true);
    setLastExport(null);
    try {
      task = capturePrivateTask();
      const result =
        scope === "page"
          ? data
          : await readOrderExport(orderFilters(data.query));
      if (
        !alive.current ||
        sequence.current !== n ||
        !task.isCurrent() ||
        snapshotRef.current !== data
      )
        return;
      if (
        downloadCSV(
          catalogExportRows(result.items, scope, data.query, result.total),
          scope === "page" ? "reporte_ordenes_pagina" : "reporte_ordenes",
        )
      )
        setLastExport({
          scope,
          rows: result.items.length,
          total: result.total,
        });
    } catch (e) {
      if (
        !alive.current ||
        sequence.current !== n ||
        (task && !task.isCurrent())
      )
        return;
      if (!task) {
        deny({ status: 401 });
        return;
      }
      if (deliveryAccessDenied(e)) {
        sequence.current++;
        deny(e);
      }
      setMessage(
        e instanceof OrderExportTooLarge
          ? e.message
          : deliveryAccessDenied(e)
            ? catalogReadFailure(e)
            : "No se pudo preparar la exportación. No se descargó una consulta parcial; vuelve a intentarlo.",
      );
    } finally {
      exportLock.current = false;
      if (alive.current && (!task || task.isCurrent())) setExporting(false);
    }
  }
  return {
    snapshot,
    orders: snapshot?.items ?? [],
    loading,
    error,
    message,
    closeMessage: () => setMessage(null),
    dirty,
    blocked,
    exporting,
    lastExport,
    invalidateDenied,
    load,
    apply,
    go,
    resize,
    exportRows,
  };
}
