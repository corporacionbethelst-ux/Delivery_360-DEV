import { cashCents, type CashReport, type PhysicalTotals, type CashMethod } from "@/lib/customer-cashbook";

export interface CashSourceTotals extends PhysicalTotals { source_key: string; method: CashMethod; }
const decimal = (value: bigint) => {
  const absolute = value < BigInt(0) ? -value : value;
  return (value < BigInt(0) ? "-" : "") + (absolute / BigInt(100)).toString() + "." + (absolute % BigInt(100)).toString().padStart(2,"0");
};
/** Derive from the entire validated server snapshot, never the displayed page. */
export function cashbookSources(report: CashReport): CashSourceTotals[] {
  if (report.export_complete !== true || report.rows.length > 5000 || report.rows.length !== report.summary.entry_count)
    throw Error("El resumen necesita el libro completo del rango confirmado.");
  const groups = new Map<string, { source_key: string; currency: "USD" | "VES"; method: CashMethod; credits: bigint; debits: bigint; paid: bigint; returned: bigint; collections: number; refunds: number }>();
  let credits = BigInt(0), debits = BigInt(0);
  for (const row of report.rows) {
    if (!["COBRO","DEVOLUCION"].includes(row.kind)) throw Error("Movimiento no verificable.");
    const key = JSON.stringify([row.source_key,row.original_currency,row.method]);
    let group = groups.get(key);
    if (!group) {
      group = { source_key:row.source_key,currency:row.original_currency,method:row.method,credits:BigInt(0),debits:BigInt(0),paid:BigInt(0),returned:BigInt(0),collections:0,refunds:0 };
      groups.set(key,group);
    }
    const usd = cashCents(row.amount_usd), physical = cashCents(row.amount_original);
    if (row.kind === "COBRO") { group.credits += usd; group.paid += physical; group.collections++; credits += usd; }
    else { group.debits += usd; group.returned += physical; group.refunds++; debits += usd; }
  }
  if (credits !== cashCents(report.summary.collection_usd) || debits !== cashCents(report.summary.refund_usd) ||
      credits - debits !== cashCents(report.summary.net_usd,true)) throw Error("El resumen no coincide con el libro confirmado.");
  return [...groups.values()].map(g => ({
    source_key:g.source_key,currency:g.currency,method:g.method,
    collection_count:g.collections,refund_count:g.refunds,entry_count:g.collections+g.refunds,
    collection_usd:decimal(g.credits),refund_usd:decimal(g.debits),net_usd:decimal(g.credits-g.debits),
    collection_original:decimal(g.paid),refund_original:decimal(g.returned),net_original:decimal(g.paid-g.returned),
  })).sort((a,b) => {
    const first = JSON.stringify([a.source_key,a.currency,a.method]), second = JSON.stringify([b.source_key,b.currency,b.method]);
    return first < second ? -1 : first > second ? 1 : 0;
  });
}
export function cashbookSourcesCSV(report: CashReport): Record<string, unknown>[] {
  const groups = cashbookSources(report);
  const metadata = {
    desde_caracas:report.date_from,hasta_caracas:report.date_to,generado_utc:report.generated_at,
    snapshot_origen_sha256:report.content_sha256,movimientos_origen:report.rows.length,
    grupos_completos:groups.length,verificacion:"MANUAL",saldo_bancario_verificado:false,
    filtro_medio:report.filters.method ?? "",filtro_moneda:report.filters.currency ?? "",filtro_caja:report.filters.source_key ?? "",
  };
  return groups.length ? groups.map(group => ({...metadata,...group})) : [{...metadata,nota:"Sin movimientos verificados en el rango"}];
}
