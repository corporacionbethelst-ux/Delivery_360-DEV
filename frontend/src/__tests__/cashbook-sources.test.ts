import { serializeCSV } from "@/lib/csv-export";
import { cashbookSources, cashbookSourcesCSV } from "@/lib/cashbook-sources";
import { cashReport,cashRows } from "../../test-utils/customer-cashbook-fixtures";
import { validateCashReport, type CashRow } from "@/lib/customer-cashbook";

it("separates physical currency, method and source while preserving negative period nets", () => {
  const groups=cashbookSources(cashReport());
  expect(groups).toHaveLength(2);
  expect(groups.find(g=>g.source_key==="CAJA DEVOLUCIONES")).toMatchObject({currency:"VES",refund_count:1,net_usd:"-0.01",net_original:"-0.01"});
  expect(groups.find(g=>g.source_key==="CAJA PRINCIPAL")).toMatchObject({collection_count:1,collection_usd:"0.50",collection_original:"0.75"});
});
it("uses original paid amounts across different frozen rates instead of today's rate or an average", () => {
  const first={...cashRows[1],source_key:"BANESCO",method:"TRANSFERENCIA" as const};
  const second={...first,key:"COBRO:another",amount_usd:"0.50",amount_original:"49.50",collection_amount_original:"49.50",bcv_rate:"99.00000000"};
  const groups=cashbookSources(cashReport([first,second]));
  expect(groups).toHaveLength(1);
  expect(groups[0]).toMatchObject({collection_usd:"1.00",collection_original:"50.25",net_original:"50.25"});
});
it("never merges USD and VES or cash with mobile payments for the same alias", () => {
  const mobile={...cashRows[1],source_key:"BANCO"};
  const usd={...mobile,key:"COBRO:usd",original_currency:"USD" as const,method:"EFECTIVO" as const,amount_original:"0.50"};
  const transfer={...mobile,key:"COBRO:transfer",method:"TRANSFERENCIA" as const};
  expect(cashbookSources(cashReport([mobile,usd,transfer]))).toHaveLength(3);
});
it("keeps exact integers above Number precision and never emits negative zero", () => {
  const credit={...cashRows[1],amount_usd:"99999999.99",amount_original:"99999999989999999.00",collection_amount_usd:"99999999.99",collection_amount_original:"99999999989999999.00",bcv_rate:"999999999.99999999"};
  const debit={...cashRows[0],source_key:credit.source_key,amount_usd:credit.amount_usd,amount_original:credit.amount_original,collection_amount_usd:credit.amount_usd,collection_amount_original:credit.amount_original,prior_refunded_usd:"0.00",prior_refunded_original:"0.00",bcv_rate:credit.bcv_rate};
  const groups=cashbookSources(validateCashReport(cashReport([credit,debit])));
  expect(groups[0]).toMatchObject({collection_original:"99999999989999999.00",refund_original:"99999999989999999.00",net_original:"0.00",net_usd:"0.00"});
});
it("groups all 5000 rows rather than the first screen and carries one source snapshot in CSV", () => {
  const rows:CashRow[]=Array.from({length:5000},(_,i)=>({...cashRows[1],key:"COBRO:"+i,source_key:"CAJA "+String(i%60).padStart(2,"0")}));
  const report=cashReport(rows),groups=cashbookSources(report),csv=cashbookSourcesCSV(report);
  expect(groups).toHaveLength(60);
  expect(groups.reduce((sum,g)=>sum+g.entry_count,0)).toBe(5000);
  expect(csv).toHaveLength(60);
  expect(csv.every(row=>row.movimientos_origen===5000&&row.grupos_completos===60&&row.snapshot_origen_sha256===report.content_sha256&&row.saldo_bancario_verificado===false)).toBe(true);
});
it.each(["incomplete","count","sum"] as const)("refuses a %s snapshot before preparing a summary export", kind => {
  const report=cashReport();
  if(kind==="incomplete")Object.assign(report,{export_complete:false});
  else if(kind==="count")report.summary.entry_count++;
  else report.summary.collection_usd="0.51";
  expect(()=>cashbookSourcesCSV(report)).toThrow();
});
it("keeps empty exports explicit and does not invent accounts or balances", () => {
  const report=cashReport([]);
  expect(cashbookSources(report)).toEqual([]);
  expect(cashbookSourcesCSV(report)).toEqual([expect.objectContaining({grupos_completos:0,movimientos_origen:0,nota:"Sin movimientos verificados en el rango"})]);
});

it("preserves the spreadsheet-literal protection and exact negative cents in the serialized summary",()=>{
  const csv=serializeCSV(cashbookSourcesCSV(cashReport()));
  expect(csv).toContain('"\'-0.01"');
  expect(csv).not.toContain('"-0.01"');
  expect(csv).toContain('"0.75"');
});
