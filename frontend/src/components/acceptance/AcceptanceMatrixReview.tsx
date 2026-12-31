"use client";
import { useRef, useState } from 'react';
import { Files, ListChecks } from 'lucide-react';
import { operationStyles as styles, SectionHeading } from '@/components/operations/OperationsUI';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useLocalReviewTask } from '@/hooks/useLocalReviewTask';
import { readAcceptanceBatch } from '@/lib/local-evidence-file';
import { matrixCases, matrixLabels, type AcceptanceMatrix, type MatrixFilter } from '@/lib/acceptance-matrix';
import { acceptanceSummary, acceptanceSummaryCSV, downloadLocalEvidence } from '@/lib/local-evidence-export';
import { AcceptanceCoverageReview } from '@/components/acceptance/AcceptanceCoverageReview';
import { toast } from '@/lib/feedback';

export function AcceptanceMatrixReview() {
  const begin = useLocalReviewTask(), sequence = useRef(0);
  const [revision, setRevision] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [preview, setPreview] = useState<AcceptanceMatrix | null>(null), [matrix, setMatrix] = useState<AcceptanceMatrix | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const [filter,setFilter]=useState<MatrixFilter>('all');
  const activeMatrix=useRef<AcceptanceMatrix|null>(null);
  const clear = () => {sequence.current++;activeMatrix.current=null;setFilter('all');setBusy(false);setPreview(null);setMatrix(null);setRevision('');setConfirmClear(false);};
  const load = async (files: File[]) => {
    const ticket = ++sequence.current;
    let current: (() => void) | undefined;
    try {
      const owner = begin(); current = () => {owner();if(ticket !== sequence.current)throw Error('Selección cambiada');};
      current();activeMatrix.current=null;setFilter('all');setBusy(true);setPreview(null);setMatrix(null);
      const result = await readAcceptanceBatch(files, revision, current);current();setPreview(result);
    } catch {
      try {current?.();setError('No se pudo revisar la selección completa. Revisa la misma revisión Git, rondas distintas, formato y límite de 20 archivos de 64 KiB. Los contenidos privados se omiten.');} catch { /* Obsolete owner or selection. */ }
    } finally {try {current?.();setBusy(false);}catch { /* Ignore obsolete completion. */ }}
  };
  const apply = () => {try {begin()();if(!preview)throw Error('Sin revisión');activeMatrix.current=preview;setMatrix(preview);setPreview(null);toast.info('Matriz local preparada para revisión.');}catch{setError('La sesión cambió. Revisa nuevamente los archivos.');}};
  const download=(format:'json'|'csv')=>{try {
    const owner=begin();const guard=()=>{owner();if(!matrix||activeMatrix.current!==matrix)throw Error('Selección cambiada');};guard();
    const content=format==='json'?JSON.stringify(acceptanceSummary(matrix!),null,2)+'\n':acceptanceSummaryCSV(matrix!);
    downloadLocalEvidence(content,format==='json'?'application/json':'text/csv;charset=utf-8',`delivery360-matriz-${matrix!.revision.slice(0,12)}.${format}`,guard);
    toast.info('Resumen completo preparado para descargar.');
  }catch{setError('No se pudo preparar el resumen de aceptación. Revisa la sesión y la selección.');}};
  return <section className={`${styles.panel} space-y-5 p-5`} aria-label="Consolidar aceptación">
    <SectionHeading icon={Files} title="Consolidar informes de aceptación" description="Revisa de 1 a 20 rondas de una misma revisión, incluso de distintos responsables y dispositivos." />
    <p className="rounded-xl border border-violet-200 bg-violet-50 p-4 text-sm text-violet-950">Los archivos permanecen en esta pestaña. La matriz omite notas e identificadores de cuenta; conserva metadatos declarados del equipo. No autentica al probador ni aprueba aceptación. Conserva los originales.</p>
    <label className="block text-sm font-medium">Revisión Git de los informes<input value={revision} disabled={busy || !!matrix || !!preview} maxLength={40} autoComplete="off" className={`${styles.field} mt-2 font-mono`} onChange={e=>setRevision(e.target.value)} /></label>
    <label className="block text-sm font-medium">Seleccionar informes de aceptación<input type="file" accept=".json,application/json" multiple disabled={busy || !!preview || !!matrix} className="mt-2 block w-full min-w-0 text-sm" onChange={e=>{const files=Array.from(e.target.files??[]);e.target.value='';if(files.length)void load(files);}} /></label>
    {busy && <p role="status">Revisando selección completa…</p>}
    <button type="button" className={styles.button} onClick={()=>setConfirmClear(true)}>Retirar selección de aceptación</button>
    {matrix && <div className="space-y-4" data-testid="acceptance-matrix">
      <div className="grid gap-3 sm:grid-cols-3">{[[matrix.report_count,'Informes declarados'],[matrix.declared_operator_count,'Cuentas declaradas'],[matrix.cases.filter(c=>c.conflicting_declarations).length,'Casos contradictorios']].map(([n,label])=><div key={label} className="min-w-0 rounded-xl border border-blue-200 bg-blue-50 p-4"><p className="text-sm">{label}</p><p className="mt-1 text-2xl font-bold">{n}</p></div>)}</div>
      <p className="break-all text-xs font-mono">{matrix.revision}</p>
      <AcceptanceCoverageReview key={sequence.current} matrix={matrix} isCurrent={() => activeMatrix.current === matrix} />
      <SectionHeading icon={ListChecks} title="Criterios para revisión responsable" description="Un fallo o bloqueo prevalece sobre un conforme. Un equipo sin ejecutar conserva cobertura parcial." />
      <div className="grid gap-3 lg:grid-cols-3">{matrix.criteria.map(c=><article key={c.id} className="min-w-0 rounded-xl border border-indigo-200 bg-indigo-50 p-4"><h3 className="font-semibold">{c.title}</h3><p className="mt-2 text-sm">{c.ready_for_responsible_review?'Todos los casos conformes declarados':'Casos pendientes o incidencias'}</p><p className="mt-2 text-xs">{c.owner} · aceptación pendiente</p></article>)}</div>
      <div className="flex flex-wrap gap-2"><button type="button" className={styles.primaryButton} onClick={()=>download('json')}>Descargar matriz JSON</button><button type="button" className={styles.button} onClick={()=>download('csv')}>Descargar matriz CSV</button></div>
      <p className="text-sm text-slate-600">Las descargas incluyen los 15 casos aunque filtres la vista. Omiten notas, cuentas y metadatos del equipo. Los originales conservan la evidencia declarada.</p>
      <div className="flex flex-wrap gap-2" aria-label="Filtrar matriz">{([['all','Todos los casos'],['issues','Incidencias'],['incomplete','Cobertura incompleta'],['conflicts','Contradicciones']] as const).map(([key,label])=><button key={key} type="button" aria-pressed={filter===key} className={filter===key?styles.primaryButton:styles.button} onClick={()=>setFilter(key)}>{label}</button>)}</div>
      <p role="status" className="text-sm">{matrixCases(matrix,filter).length} de 15 casos visibles</p>
      <ul className="divide-y">{matrixCases(matrix,filter).map(c=><li key={c.id} className="space-y-2 py-3 text-sm"><p className="font-semibold">{c.title}</p><p>{matrixLabels[c.state]}{c.conflicting_declarations?' · Declaraciones contradictorias':''}</p><details className="rounded-xl bg-slate-50 p-3"><summary className="cursor-pointer font-medium">Declaraciones por informe</summary><ul className="mt-2 space-y-1">{c.declarations.map(d=><li key={d.source_index}>Informe {d.source_index}: {d.status==='passed'?'Conforme declarado':d.status==='failed'?'Falló':d.status==='blocked'?'Bloqueado':'Sin ejecutar'}</li>)}</ul></details></li>)}</ul>
      <details className="rounded-xl border border-slate-200 p-4"><summary className="cursor-pointer font-semibold">Procedencia declarada de los informes</summary><ul className="mt-3 space-y-3 text-sm">{matrix.origins.map(o=><li key={o.source_index} className="break-words"><strong>Informe {o.source_index} · {o.operator_role}</strong><p>{o.device} · {o.browser}</p><p>Inicio UTC: {o.started_at} · Exportado UTC: {o.exported_at}</p></li>)}</ul></details>
    </div>}
    <Dialog open={!!preview} onOpenChange={open=>{if(!open)setPreview(null);}}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">Revisar selección de aceptación</DialogTitle><DialogDescription>Se validó todo el conjunto. Aplicar muestra una matriz declarada y conserva los archivos originales sin cambios.</DialogDescription></DialogHeader>{preview&&<p className="text-sm">{preview.report_count} informes · {preview.declared_operator_count} cuentas declaradas · {preview.cases.filter(c=>c.conflicting_declarations).length} contradicciones</p>}<DialogFooter className="gap-2"><button className={styles.button} onClick={()=>setPreview(null)}>Descartar selección</button><button className={styles.primaryButton} onClick={apply}>Mostrar matriz revisada</button></DialogFooter></DialogContent></Dialog>
    <Dialog open={!!error} onOpenChange={open=>{if(!open)setError('');}}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">No se pudo revisar la aceptación</DialogTitle><DialogDescription>{error}</DialogDescription></DialogHeader><button className={styles.primaryButton} onClick={()=>setError('')}>Entendido</button></DialogContent></Dialog>
    <Dialog open={confirmClear} onOpenChange={setConfirmClear}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">¿Retirar la selección local?</DialogTitle><DialogDescription>Se retirarán los datos de esta revisión en pantalla. Los archivos originales permanecen en tu equipo.</DialogDescription></DialogHeader><DialogFooter className="gap-2"><button className={styles.button} onClick={()=>setConfirmClear(false)}>Conservar selección</button><button className={styles.primaryButton} onClick={clear}>Retirar datos de aceptación</button></DialogFooter></DialogContent></Dialog>
  </section>;
}
