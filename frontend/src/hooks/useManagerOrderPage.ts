"use client";
import { useEffect, useRef, useState } from "react";
import {
  readOrderCatalogPage, readOrderExport, OrderExportTooLarge, type OrderCatalogPage,
} from "@/services/order-catalog-page.service";
import {
  prepareOrderQuery, orderFilters, orderFilterKey,
  type OrderPageQuery, type PreparedOrderQuery,
} from "@/lib/order-page-query";
import { catalogReadFailure, catalogExportRows } from "@/lib/manager-order-catalog";
import { deliveryAccessDenied } from "@/lib/delivery-detail";
import { capturePrivateTask } from "@/lib/private-task";
import { getCredentialGeneration } from "@/lib/auth-session";
import { useFleetCatalogRead, type CatalogReadLease } from "@/hooks/useFleetCatalogRead";
import { useOrderReadWait } from "@/hooks/useOrderReadWait";
import { downloadCSV } from "@/lib/csv-export";

interface Snapshot extends OrderCatalogPage { query: PreparedOrderQuery }
export function useManagerOrderPage(
  draft: OrderPageQuery,
  events: { retire: () => void; read: (rows: Snapshot["items"]) => void; locked?: boolean },
) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null),
    [loading, setLoading] = useState(true),
    [error, setError] = useState<string | null>(null),
    [message, setMessage] = useState<string | null>(null),
    [notice, setNotice] = useState<string | null>(null),
    [exporting, setExporting] = useState(false);
  const [lastExport, setLastExport] = useState<{
    scope: "page" | "complete"; rows: number; total: number;
  } | null>(null);
  const wait = useOrderReadWait();
  const waitRef = useRef(wait);
  waitRef.current = wait;
  const reads = useFleetCatalogRead();
  const readsRef = useRef(reads);
  readsRef.current = reads;
  const generation = useRef(getCredentialGeneration()).current;
  const confirmedRead = useRef(false);
  const sequence = useRef(0), alive = useRef(true), exportLock = useRef(false),
    exportTicket = useRef(0), mode = useRef<"page" | "export" | null>(null),
    wanted = useRef(prepareOrderQuery()), snapshotRef = useRef(snapshot),
    eventsRef = useRef(events), draftRef = useRef(draft);
  snapshotRef.current = snapshot; eventsRef.current = events; draftRef.current = draft;
  const active = () => alive.current && generation === getCredentialGeneration();
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; sequence.current++; exportTicket.current++; };
  }, []);
  let dirty = false;
  try { dirty = !!snapshot && orderFilterKey(prepareOrderQuery(draft)) !== orderFilterKey(snapshot.query); }
  catch { dirty = true; }
  const blocked = loading || exporting || wait.waiting || !!error || dirty || !snapshot || !!events.locked;
  function deny(e: unknown) {
    confirmedRead.current = false;
    setSnapshot(null); snapshotRef.current = null; eventsRef.current.retire();
    setError(catalogReadFailure(e));
  }
  function invalidateDenied(failure: unknown) {
    if (!active() || !deliveryAccessDenied(failure)) return;
    sequence.current++; exportTicket.current++;
    readsRef.current.cancel(); mode.current = null; exportLock.current = false;
    deny(failure); setLoading(false); setExporting(false); setLastExport(null);
    setNotice(null); setMessage(catalogReadFailure(failure));
  }
  function cancel() {
    if (!active() || !readsRef.current.cancel()) return;
    const previous = mode.current;
    sequence.current++; exportTicket.current++; mode.current = null; exportLock.current = false;
    setLoading(false); setExporting(false); setLastExport(null); setMessage(null);
    if (previous === "page") {
      confirmedRead.current = false;
      setError("Consulta retirada. Vuelve a consultar para confirmar los datos.");
      eventsRef.current.retire();
    }
    setNotice(previous === "export"
      ? "Exportación retirada. No se descargó el archivo; puedes solicitarla de nuevo."
      : "Consulta retirada. No se repetirán solicitudes automáticamente.");
  }
  async function load(input: OrderPageQuery = wanted.current) {
    if (!active() || !waitRef.current.canRead()) return null;
    let query: PreparedOrderQuery;
    try { query = prepareOrderQuery(input); }
    catch {
      setMessage("Revisa los filtros: utiliza un estado válido, una referencia de repartidor válida y hasta 200 caracteres de búsqueda.");
      return null;
    }
    const n = ++sequence.current;
    confirmedRead.current = false;
    exportTicket.current++; exportLock.current = false; setExporting(false);
    if (!snapshotRef.current || JSON.stringify(query) !== JSON.stringify(snapshotRef.current.query))
      eventsRef.current.retire();
    wanted.current = query; mode.current = "page";
    setLoading(true); setError(null); setMessage(null); setNotice(null); setLastExport(null);
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    let lease: CatalogReadLease | null = null;
    const current = () => active() && sequence.current === n && !!task?.isCurrent()
      && (!lease || lease.isCurrent());
    try {
      task = capturePrivateTask();
      lease = readsRef.current.begin(() => {
        if (!active() || sequence.current !== n) return;
        sequence.current++; mode.current = null;
        const text = "La consulta de órdenes superó 30 segundos. Se conserva la última página confirmada, si existe. Vuelve a consultar cuando lo decidas.";
        setLoading(false); setError(text); setMessage(text); eventsRef.current.retire();
      }, true);
      if (!lease) { setLoading(false); return null; }
      const page = await readOrderCatalogPage(query, lease.signal);
      if (!current()) return null;
      const data = { ...page, query };
      setSnapshot(data); snapshotRef.current = data; eventsRef.current.read(page.items);
      confirmedRead.current = true;
      return page.items;
    } catch (e) {
      if (!active() || sequence.current !== n || (task && !task.isCurrent())
          || (lease && !lease.isCurrent())) return null;
      waitRef.current.hold(e);
      const msg = catalogReadFailure(e);
      if (deliveryAccessDenied(e) || !task) deny(task ? e : { status: 401 });
      else setError(msg);
      setMessage(task ? msg : null);
      return null;
    } finally {
      if (active() && sequence.current === n && (!task || task.isCurrent())
          && (!lease || lease.isCurrent())) { setLoading(false); mode.current = null; }
      lease?.finish();
    }
  }
  async function apply() {
    if (!active() || !waitRef.current.canRead() || loading || exporting || eventsRef.current.locked) return null;
    return load({ ...draftRef.current, offset: 0 });
  }
  function go(offset: number) {
    return confirmedRead.current && !blocked && snapshot ? load({ ...snapshot.query, offset }) : Promise.resolve(null);
  }
  function resize(limit: number) {
    return confirmedRead.current && !blocked && snapshot ? load({ ...snapshot.query, limit, offset: 0 }) : Promise.resolve(null);
  }
  async function exportRows(scope: "page" | "complete") {
    if (!active() || !confirmedRead.current || !waitRef.current.canRead() || blocked || exportLock.current || !snapshotRef.current) return;
    const data = snapshotRef.current, n = sequence.current, ticket = ++exportTicket.current;
    let task: ReturnType<typeof capturePrivateTask> | undefined;
    let lease: CatalogReadLease | null = null;
    exportLock.current = true; setExporting(true); setLastExport(null); setNotice(null);
    const current = () => active() && sequence.current === n && exportTicket.current === ticket
      && !!task?.isCurrent() && snapshotRef.current === data && (!lease || lease.isCurrent());
    try {
      task = capturePrivateTask();
      lease = readsRef.current.begin(() => {
        if (!active() || exportTicket.current !== ticket) return;
        exportTicket.current++; exportLock.current = false; mode.current = null;
        setExporting(false); setLastExport(null);
        setMessage("La exportación superó 30 segundos. No se descargó un archivo parcial; puedes solicitarla de nuevo.");
      });
      if (!lease) return;
      mode.current = "export";
      const result = scope === "page" ? data : await readOrderExport(orderFilters(data.query), lease.signal);
      if (!current()) return;
      const guard = () => {
        if (!current()) throw Error("La exportación ya fue retirada.");
        task!.assertCurrent(); lease!.assertCurrent();
      };
      if (downloadCSV(catalogExportRows(result.items, scope, data.query, result.total),
        scope === "page" ? "reporte_ordenes_pagina" : "reporte_ordenes", guard) && current()) {
        setLastExport({ scope, rows: result.items.length, total: result.total });
      }
    } catch (e) {
      if (!active() || sequence.current !== n || exportTicket.current !== ticket
          || (task && !task.isCurrent()) || (lease && !lease.isCurrent())) return;
      if (!task) { deny({ status: 401 }); return; }
      waitRef.current.hold(e);
      if (deliveryAccessDenied(e)) { sequence.current++; deny(e); }
      setMessage(e instanceof OrderExportTooLarge ? e.message
        : deliveryAccessDenied(e) ? catalogReadFailure(e)
        : "No se pudo preparar la exportación. No se descargó una consulta parcial; vuelve a intentarlo.");
    } finally {
      if (active() && exportTicket.current === ticket && (!task || task.isCurrent())) {
        exportLock.current = false; setExporting(false); mode.current = null;
      }
      lease?.finish();
    }
  }
  return {
    snapshot, orders: snapshot?.items ?? [], loading, error, message, notice,
    waiting: wait.waiting, waitSeconds: wait.seconds,
    canRead: () => active() && waitRef.current.canRead(),
    closeMessage: () => setMessage(null), dirty, blocked, exporting, lastExport,
    invalidateDenied, load, apply, go, resize, exportRows, cancel,
  };
}
