"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { CalendarDays, ChevronLeft, ChevronRight, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { capturePrivateTask } from "@/lib/private-task";
import { settingsTime } from "@/lib/bonus-settings-exact";
import type { BonusRecord } from "@/lib/delivery-bonus-exact";
import { deliveryBonusService } from "@/services/delivery-bonus-exact.service";
import { readCompletedDeliveryPage, type CompletedDeliveryPage } from "@/services/rider-delivery-history.service";
import { BonusBreakdownCard } from "./BonusBreakdownCard";
interface Snapshot {
    actor: string;
    page: CompletedDeliveryPage;
    bonuses: BonusRecord[];
    bonusContext: {
        at: string;
        hash: string;
    } | null;
}
export function RiderCompletedHistory({ riderId, userId }: {
    riderId: string;
    userId: string;
}) {
    const actor = `${userId}:${riderId}`;
    const [snapshot, setSnapshot] = useState<Snapshot | null>(null), [loading, setLoading] = useState(true);
    const [error, setError] = useState<"history" | "bonus" | null>(null), [dismissed, setDismissed] = useState(false);
    const alive = useRef(false), sequence = useRef(0), busy = useRef(false), controller = useRef<AbortController | null>(null), attempted = useRef(0);
    const load = useCallback(async (offset: number) => {
        if (busy.current)
            return;
        busy.current = true;
        attempted.current = offset;
        const ticket = ++sequence.current, abort = new AbortController();
        controller.current?.abort();
        controller.current = abort;
        let task: ReturnType<typeof capturePrivateTask> | undefined;
        const current = () => alive.current && ticket === sequence.current && !abort.signal.aborted && (!task || task.isCurrent());
        setLoading(true);
        setError(null);
        setDismissed(false);
        try {
            task = capturePrivateTask();
            const page = await readCompletedDeliveryPage(riderId, offset, abort.signal);
            task.assertCurrent();
            if (!current())
                return;
            let bonuses: BonusRecord[] = [], bonusContext: Snapshot["bonusContext"] = null, failed = false;
            try {
                if (page.items.length) {
                    const result = await deliveryBonusService.read(page.items.map(i => i.order_id), { user_id: userId, role: "REPARTIDOR" });
                    task.assertCurrent();
                    if (!current())
                        return;
                    if (page.items.some(item => {
                        const record = result.records.find(record => record.order_id === item.order_id);
                        return record?.delivery_id !== item.id || record.rider_id !== riderId || record.source !== "delivery_snapshot" || record.status !== "COMPLETADA";
                    }))
                        throw new Error("Identidad de bono contradictoria");
                    bonuses = result.records;
                    bonusContext = { at: result.generated_at, hash: result.content_sha256 };
                }
            }
            catch {
                task.assertCurrent();
                failed = true;
            }
            if (!current())
                return;
            setSnapshot({ actor: `${userId}:${riderId}`, page, bonuses, bonusContext });
            setError(failed ? "bonus" : null);
        }
        catch {
            if (current())
                setError("history");
        }
        finally {
            if (current()) {
                setLoading(false);
                busy.current = false;
            }
        }
    }, [riderId, userId]);
    useEffect(() => {
        alive.current = true;
        void load(0);
        return () => { alive.current = false; sequence.current++; controller.current?.abort(); busy.current = false; };
    }, [load]);
    const data = snapshot?.actor === actor ? snapshot : null, page = data?.page;
    const outside = !!page && page.total > 0 && page.offset >= page.total;
    const message = error === "bonus" ? "No se pudieron confirmar los bonos. El historial de entregas se conserva; los importes no se sustituyen por cero." : "No se pudo confirmar esta consulta del historial. Se conserva el último corte disponible de esta cuenta; un fallo no significa que no tengas entregas.";
    return <section aria-label="Historial confirmado de entregas" aria-busy={loading} className="min-w-0 rounded-2xl border border-teal-200 bg-gradient-to-br from-teal-50 via-white to-sky-50 p-4 shadow-sm sm:p-5">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><h2 className="flex items-center gap-2 font-semibold text-teal-950"><CalendarDays aria-hidden="true" className="h-5 w-5 shrink-0 text-teal-700"/>Entregas completadas y bonos registrados</h2><p className="mt-2 text-xs leading-5 text-slate-600">Registros reales de tus entregas, ordenados por finalización. Los bonos se confirman mediante una consulta independiente.</p></div>
      <Button variant="outline" disabled={loading} onClick={() => void load(page?.offset ?? 0)} className="gap-2"><RefreshCw aria-hidden="true" className={`h-4 w-4 ${loading ? "animate-spin" : ""}`}/>Actualizar historial</Button>
    </div>
    {loading && <p role="status" className="mt-4 text-sm text-slate-600">Consultando historial…</p>}
    {error && <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950"><p>{error === "history" ? "Consulta del historial por confirmar." : "Bonos por confirmar."}</p><Button variant="outline" className="mt-2" disabled={loading} onClick={() => void load(attempted.current)}>Reintentar consulta</Button></div>}
    {!page && !loading && <p className="mt-4 text-sm text-slate-600">Historial por confirmar.</p>}
    {page && <>
      <p className="mt-4 break-words text-xs leading-5 text-slate-600">{page.total} entregas completadas registradas. Calendario: {page.timezone}. Corte del historial: <time dateTime={page.generated_at}>{new Intl.DateTimeFormat("es-VE", { timeZone: page.timezone, dateStyle: "short", timeStyle: "medium" }).format(new Date(page.generated_at))}</time>.</p>
      {page.undated_count > 0 && <p className="mt-2 text-xs text-amber-900">{page.undated_count} registros sin fecha de finalización confirmada; se presentan al final.</p>}
      {data?.bonusContext && <p className="mt-2 break-all text-xs text-slate-500">Bonos consultados: {settingsTime(data.bonusContext.at)} · America/Caracas. Huella: {data.bonusContext.hash}</p>}
      <div className="mt-4 space-y-3">{page.items.map(item => <article key={item.id} data-order-id={item.order_id} aria-label={`Entrega ${item.external_id || item.id}`} className="min-w-0 rounded-xl border border-slate-200 bg-white p-4">
        <h3 className="break-words font-semibold text-slate-900">{item.customer_name || "Nombre de cliente no informado"}</h3>
        <p className="mt-1 break-all text-xs text-slate-500">Orden {item.external_id || item.order_id}</p>
        <p className="mb-3 mt-2 text-xs text-slate-600">{item.completed_at ? <time dateTime={item.completed_at}>{new Intl.DateTimeFormat("es-VE", { timeZone: page.timezone, dateStyle: "medium", timeStyle: "medium" }).format(new Date(item.completed_at))}</time> : "Fecha de finalización sin confirmar"}</p>
        {item.completed_at && Date.parse(item.completed_at) > Date.parse(page.generated_at) && <p className="mb-3 text-xs text-amber-900">Fecha posterior al corte; requiere revisión.</p>}
        <BonusBreakdownCard snapshot={data?.bonuses.find(record => record.order_id === item.order_id) ?? null} compact hideIfEmpty={false}/>
      </article>)}</div>
      {!page.items.length && <p className="mt-4 text-sm text-slate-600">{page.total === 0 ? "No hay entregas completadas registradas en este corte." : "La página solicitada no tiene registros en este corte. Vuelve al inicio para consultar."}</p>}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-slate-600">{page.total > 0 && !outside ? `Página ${Math.floor(page.offset / page.limit) + 1} de ${Math.ceil(page.total / page.limit)}` : outside ? "Página fuera del corte actual" : "0 registros"}</p>
        <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={loading || page.offset === 0} onClick={() => void load(Math.max(0, page.offset - page.limit))}><ChevronLeft aria-hidden="true" className="mr-1 h-4 w-4"/>Anteriores</Button><Button variant="outline" disabled={loading || page.offset + page.items.length >= page.total} onClick={() => void load(page.offset + page.limit)}>Siguientes<ChevronRight aria-hidden="true" className="ml-1 h-4 w-4"/></Button>{outside && <Button variant="outline" disabled={loading} onClick={() => void load(0)}>Volver al inicio</Button>}</div>
      </div>
    </>}
    <Dialog open={!!error && !dismissed} onOpenChange={open => { if (!open)
        setDismissed(true); }}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-xl sm:max-w-md"><DialogHeader><DialogTitle className="pr-6">{error === "bonus" ? "Bonos por confirmar" : "Historial por confirmar"}</DialogTitle><DialogDescription>{message}</DialogDescription></DialogHeader><DialogFooter className="gap-2"><Button variant="outline" onClick={() => setDismissed(true)}>Volver</Button><Button disabled={loading} onClick={() => void load(attempted.current)}>Reintentar</Button></DialogFooter></DialogContent></Dialog>
  </section>;
}
