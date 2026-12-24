"use client";
import { useRef, useState } from 'react';
import { ArrowLeftRight } from 'lucide-react';
import { operationStyles as styles, SectionHeading } from '@/components/operations/OperationsUI';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useLocalReviewTask } from '@/hooks/useLocalReviewTask';
import { readOperationalFile, type OperationalReport } from '@/lib/operational-report-file';
import { compareOperationalReports, operationalMetricLabels, type OperationalComparison } from '@/lib/operational-report-compare';
import { downloadLocalEvidence, operationalComparisonCSV } from '@/lib/local-evidence-export';
import { toast } from '@/lib/feedback';

const number=(v:number|null)=>v===null?'Sin dato':v.toLocaleString('es-VE',{maximumFractionDigits:3});
export function OperationalReportReview(){
  const begin=useLocalReviewTask(),sequence=useRef(0);
  const [reports,setReports]=useState<{before:OperationalReport|null;after:OperationalReport|null}>({before:null,after:null});
  const [comparison,setComparison]=useState<OperationalComparison|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[clearOpen,setClearOpen]=useState(false);
  const currentComparison=useRef<OperationalComparison|null>(null);
  const load=async(slot:'before'|'after',file:File)=>{
    const ticket=++sequence.current;let guard:(()=>void)|undefined;
    try{const owner=begin();guard=()=>{owner();if(ticket!==sequence.current)throw Error('Selección cambiada');};guard();
      currentComparison.current=null;setComparison(null);setReports(r=>({...r,[slot]:null}));setBusy(true);
      const report=await readOperationalFile(file,guard);guard();setReports(r=>({...r,[slot]:report}));
    }catch{try{guard?.();setError('No se pudo leer el resumen completo. Usa el JSON del panel, hasta 64 KiB, sin campos añadidos ni datos financieros. El contenido privado se omite.');}catch{}}
    finally{try{guard?.();setBusy(false);}catch{}}
  };
  const compare=()=>{try{begin()();if(!reports.before||!reports.after||busy)throw Error('Faltan archivos');const value=compareOperationalReports(reports.before,reports.after);currentComparison.current=value;setComparison(value);}catch{currentComparison.current=null;setComparison(null);setError('No se pudieron comparar los resúmenes. Revisa la sesión, el mismo inicio y zona horaria; el fin y la segunda consulta deben ser iguales o posteriores.');}};
  const clear=()=>{sequence.current++;currentComparison.current=null;setReports({before:null,after:null});setComparison(null);setBusy(false);setClearOpen(false);};
  const download=(format:'json'|'csv')=>{try{const owner=begin();const guard=()=>{owner();if(!comparison||currentComparison.current!==comparison)throw Error('Comparación cambiada');};guard();
    const content=format==='json'?JSON.stringify(comparison,null,2)+'\n':operationalComparisonCSV(comparison!);
    downloadLocalEvidence(content,format==='json'?'application/json':'text/csv;charset=utf-8',`delivery360-comparacion-operativa.${format}`,guard);toast.info('Comparación completa preparada para descargar.');
  }catch{setError('No se pudo preparar la comparación. Revisa la sesión y compara nuevamente los archivos.');}};
  return <section className={`${styles.panel} space-y-5 p-5`} aria-label="Comparar resúmenes operativos">
    <SectionHeading icon={ArrowLeftRight} title="Comparar resúmenes operativos guardados" description="Selecciona dos JSON del panel con el mismo inicio y calendario. El segundo corte puede extender el período." />
    <p className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-950">Puedes revisar cortes crecientes de «Hoy» o del mismo período. Si cambia el fin, la diferencia incluye esa extensión y posibles correcciones; no mide productividad. Esta revisión local no consulta el servidor ni autentica archivos.</p>
    <div className="grid gap-4 md:grid-cols-2">{(['before','after'] as const).map((slot,i)=><div key={slot} className="min-w-0 rounded-xl border border-blue-200 bg-blue-50 p-4"><label className="block text-sm font-semibold">{i===0?'Resumen base JSON':'Resumen posterior JSON'}<input type="file" accept=".json,application/json" disabled={busy} className="mt-2 block w-full min-w-0 text-sm" onChange={e=>{const file=e.target.files?.[0];e.target.value='';if(file)void load(slot,file);}} /></label><p className="mt-2 text-xs" role="status">{reports[slot]?`Revisado · consulta ${reports[slot]!.period.generated_at}`:'Sin resumen revisado'}</p></div>)}</div>
    {busy&&<p role="status">Revisando resumen local…</p>}
    <div className="flex flex-wrap gap-3"><button type="button" className={styles.primaryButton} disabled={busy||!reports.before||!reports.after} onClick={compare}>Comparar resúmenes revisados</button><button type="button" className={styles.button} onClick={()=>setClearOpen(true)}>Retirar resúmenes operativos</button></div>
    {comparison&&<div className="space-y-5" data-testid="operational-comparison">
      <div className="flex flex-wrap gap-3"><button type="button" className={styles.primaryButton} onClick={()=>download('json')}>Descargar comparación JSON</button><button type="button" className={styles.button} onClick={()=>download('csv')}>Descargar comparación CSV</button></div>
      <div className="rounded-xl bg-slate-50 p-4 text-sm break-words"><p><strong>Intervalo base:</strong> {comparison.period.start} → {comparison.period.end_exclusive} (fin exclusivo)</p><p><strong>Intervalo posterior:</strong> {comparison.period_after.start} → {comparison.period_after.end_exclusive} (fin exclusivo)</p><p>Calendario: {comparison.period.timezone}</p><p>Consulta base: {comparison.generated_before}</p><p>Consulta posterior: {comparison.generated_after}</p></div>
      {!comparison.same_interval&&<p role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm">El segundo corte amplía el intervalo. Las diferencias de cohortes incluyen la extensión. Los días ausentes en un archivo aparecen sin dato, sin presumir cero.</p>}
      <p className="text-sm text-slate-600">Diferencia = posterior − base. Un descenso puede reflejar correcciones; no prueba nuevas operaciones ni su causa. Las métricas desconocidas conservan «Sin dato». El SLA cambia en puntos porcentuales, sin calificarlo como mejora.</p>
      {([{title:'Actividad del período',rows:comparison.cohorts},{title:'Estado observado en cada consulta',rows:comparison.current_state}]).map(group=><section key={group.title} aria-label={group.title} className="space-y-3"><h3 className="font-semibold text-blue-950">{group.title}</h3><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{group.rows.map(row=><article key={row.metric} className="min-w-0 rounded-xl border border-indigo-200 bg-indigo-50 p-4"><h4 className="text-sm font-semibold">{operationalMetricLabels[row.metric]}</h4><dl className="mt-3 space-y-1 text-sm"><div className="flex flex-wrap justify-between gap-2"><dt>Base</dt><dd>{number(row.before)}</dd></div><div className="flex flex-wrap justify-between gap-2"><dt>Posterior</dt><dd>{number(row.after)}</dd></div><div className="flex flex-wrap justify-between gap-2 font-semibold"><dt>Diferencia</dt><dd>{number(row.difference)}{row.unit==='percentage_points'?' pp':row.unit==='minutes'?' min':''}</dd></div></dl></article>)}</div></section>)}
      <details className="rounded-xl border border-slate-200 p-4"><summary className="cursor-pointer font-semibold">Diferencias por día</summary><div className="mt-3 overflow-x-auto" tabIndex={0}><table className="w-full min-w-[34rem] text-sm" aria-label="Diferencias diarias"><thead><tr className="text-left"><th>Fecha</th><th>Pedidos base</th><th>Posterior</th><th>Diferencia</th><th>Entregas base</th><th>Posterior</th><th>Diferencia</th></tr></thead><tbody>{comparison.daily_activity.map(d=><tr key={d.date} className="border-t"><td className="py-2">{d.date}</td>{[d.orders_created_before,d.orders_created_after,d.orders_created_difference,d.completed_deliveries_before,d.completed_deliveries_after,d.completed_deliveries_difference].map((n,i)=><td key={i}>{number(n)}</td>)}</tr>)}</tbody></table></div></details>
    </div>}
    <Dialog open={!!error} onOpenChange={open=>{if(!open)setError('');}}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">Revisa los resúmenes operativos</DialogTitle><DialogDescription>{error}</DialogDescription></DialogHeader><button className={styles.primaryButton} onClick={()=>setError('')}>Entendido</button></DialogContent></Dialog>
    <Dialog open={clearOpen} onOpenChange={setClearOpen}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">¿Retirar los resúmenes?</DialogTitle><DialogDescription>Se retirarán los resúmenes y la comparación de esta pestaña. Tus archivos originales permanecen en el equipo.</DialogDescription></DialogHeader><DialogFooter className="gap-2"><button className={styles.button} onClick={()=>setClearOpen(false)}>Conservar resúmenes</button><button className={styles.primaryButton} onClick={clear}>Retirar datos operativos</button></DialogFooter></DialogContent></Dialog>
  </section>;
}
