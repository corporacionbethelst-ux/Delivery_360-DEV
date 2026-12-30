"use client";
import { useMemo, useState } from "react";
import { Building2, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cashbookSources } from "@/lib/cashbook-sources";
import { cashText, type CashReport } from "@/lib/customer-cashbook";

const names = { EFECTIVO:"Efectivo",TRANSFERENCIA:"Transferencia",PAGO_MOVIL:"Pago móvil" };
export function CashbookSources({ report, onExport }: { report: CashReport; onExport: () => void }) {
  const groups = useMemo(() => cashbookSources(report),[report]);
  const [search,setSearch] = useState(""),[page,setPage] = useState(0);
  const matches = groups.filter(g => g.source_key.includes(search.trim().toLocaleUpperCase("es-VE")));
  const pages = Math.max(1,Math.ceil(matches.length/50)), shownPage = Math.min(page,pages-1);
  const rows = matches.slice(shownPage*50,(shownPage+1)*50);
  return <section aria-label="Resumen por caja y cuenta" className="min-w-0 space-y-4 rounded-2xl border border-cyan-200 bg-gradient-to-br from-cyan-50 via-white to-emerald-50 p-5 shadow-sm">
    <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-start sm:justify-between">
      <div className="min-w-0"><h2 className="flex items-center gap-2 font-semibold text-cyan-950"><Building2 aria-hidden="true" className="h-5 w-5 shrink-0"/>Conciliación manual por caja/cuenta</h2>
        <p className="mt-2 text-sm text-slate-700">Cada alias conserva separados su medio y moneda original. Los importes usan todos los movimientos del rango confirmado y sus tasas conservadas.</p></div>
      <Button type="button" variant="outline" className="h-auto min-h-11 shrink-0 whitespace-normal bg-white" onClick={onExport}><Download aria-hidden="true" className="mr-2 h-4 w-4 shrink-0"/>Exportar resumen por caja</Button>
    </div>
    <label className="block min-w-0 text-sm font-medium text-slate-800">Buscar caja/cuenta en este resumen
      <input value={search} maxLength={80} onChange={event => { setSearch(event.target.value);setPage(0); }} className="mt-1 min-h-11 w-full min-w-0 rounded-lg border border-cyan-200 bg-white px-3" placeholder="Alias de caja o cuenta"/>
    </label>
    <p className="text-sm text-cyan-950">{matches.length} de {groups.length} grupos · {report.rows.length} movimientos en el snapshot. La búsqueda solo cambia este listado; el CSV incluye todos los grupos del rango confirmado.</p>
    {!rows.length && <p role="status" className="rounded-xl bg-white p-4 text-sm text-slate-600">{groups.length ? "No hay cajas/cuentas que coincidan con esta búsqueda local." : "Sin cajas/cuentas con movimientos verificados en este rango."}</p>}
    <div className="grid min-w-0 gap-4 lg:grid-cols-2">{rows.map(g => <article key={JSON.stringify([g.source_key,g.currency,g.method])} aria-label={"Caja " + g.source_key + " · " + g.currency + " · " + names[g.method]} className="min-w-0 space-y-3 rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex min-w-0 flex-wrap items-start justify-between gap-2"><h3 className="break-all font-semibold text-slate-950">{g.source_key}</h3><span className="rounded-full bg-cyan-100 px-3 py-1 text-xs font-semibold text-cyan-950">{names[g.method]} · {g.currency}</span></div>
      <p className="text-xs text-slate-500">{g.collection_count} cobros · {g.refund_count} devoluciones verificadas</p>
      <dl className="grid min-w-0 gap-3 sm:grid-cols-3">{[["Recibido",g.collection_original],["Devuelto",g.refund_original],["Neto original",g.net_original]].map(([label,value]) => <div key={label} className="min-w-0"><dt className="text-xs text-slate-500">{label}</dt><dd className="mt-1 break-words font-semibold text-slate-900">{cashText(value,g.currency)}</dd></div>)}</dl>
      <p className="break-words rounded-lg bg-slate-50 p-3 text-sm text-slate-700">Neto equivalente: {cashText(g.net_usd)} · importes registrados, sin conversión a la tasa de hoy.</p>
    </article>)}</div>
    {groups.length > 50 && <nav aria-label="Páginas del resumen por caja" className="flex flex-wrap items-center justify-between gap-2">
      <Button type="button" variant="outline" className="min-h-11" disabled={shownPage===0} onClick={() => setPage(shownPage-1)}>Cajas anteriores</Button>
      <span className="text-sm">Página {shownPage+1} de {pages}</span>
      <Button type="button" variant="outline" className="min-h-11" disabled={shownPage+1>=pages} onClick={() => setPage(shownPage+1)}>Cajas siguientes</Button>
    </nav>}
    <p className="text-xs leading-relaxed text-slate-600">El neto del período puede ser negativo. No representa utilidad, saldo disponible ni conciliación bancaria automática. Contrasta el detalle y los comprobantes con el responsable; este resumen no registra aprobaciones.</p>
  </section>;
}
