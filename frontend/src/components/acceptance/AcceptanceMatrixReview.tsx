"use client";
import { useRef, useState } from 'react';
import { Files, ListChecks } from 'lucide-react';
import { operationStyles as styles, SectionHeading } from '@/components/operations/OperationsUI';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useLocalReviewTask } from '@/hooks/useLocalReviewTask';
import { readAcceptanceBatch } from '@/lib/local-evidence-file';
import { matrixLabels, type AcceptanceMatrix } from '@/lib/acceptance-matrix';
import { toast } from '@/lib/feedback';

export function AcceptanceMatrixReview() {
  const begin = useLocalReviewTask(), sequence = useRef(0);
  const [revision, setRevision] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [preview, setPreview] = useState<AcceptanceMatrix | null>(null), [matrix, setMatrix] = useState<AcceptanceMatrix | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const clear = () => {sequence.current++;setBusy(false);setPreview(null);setMatrix(null);setRevision('');setConfirmClear(false);};
  const load = async (files: File[]) => {
    const ticket = ++sequence.current;
    let current: (() => void) | undefined;
    try {
      const owner = begin(); current = () => {owner();if(ticket !== sequence.current)throw Error('Selección cambiada');};
      current();setBusy(true);setPreview(null);setMatrix(null);
      const result = await readAcceptanceBatch(files, revision, current);current();setPreview(result);
    } catch {
      try {current?.();setError('No se pudo revisar la selección completa. Revisa la misma revisión Git, rondas distintas, formato y límite de 20 archivos de 64 KiB. Los contenidos privados se omiten.');} catch { /* Obsolete owner or selection. */ }
    } finally {try {current?.();setBusy(false);}catch { /* Ignore obsolete completion. */ }}
  };
  const apply = () => {try {begin()();if(!preview)throw Error('Sin revisión');setMatrix(preview);setPreview(null);toast.info('Matriz local preparada para revisión.');}catch{setError('La sesión cambió. Revisa nuevamente los archivos.');}};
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
      <SectionHeading icon={ListChecks} title="Criterios para revisión responsable" description="Un fallo o bloqueo prevalece sobre un conforme. Un equipo sin ejecutar conserva cobertura parcial." />
      <div className="grid gap-3 lg:grid-cols-3">{matrix.criteria.map(c=><article key={c.id} className="min-w-0 rounded-xl border border-indigo-200 bg-indigo-50 p-4"><h3 className="font-semibold">{c.title}</h3><p className="mt-2 text-sm">{c.ready_for_responsible_review?'Todos los casos conformes declarados':'Casos pendientes o incidencias'}</p><p className="mt-2 text-xs">{c.owner} · aceptación pendiente</p></article>)}</div>
      <ul className="divide-y">{matrix.cases.map(c=><li key={c.id} className="space-y-1 py-3 text-sm"><p className="font-semibold">{c.title}</p><p>{matrixLabels[c.state]}{c.conflicting_declarations?' · Declaraciones contradictorias':''}</p></li>)}</ul>
    </div>}
    <Dialog open={!!preview} onOpenChange={open=>{if(!open)setPreview(null);}}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">Revisar selección de aceptación</DialogTitle><DialogDescription>Se validó todo el conjunto. Aplicar muestra una matriz declarada y conserva los archivos originales sin cambios.</DialogDescription></DialogHeader>{preview&&<p className="text-sm">{preview.report_count} informes · {preview.declared_operator_count} cuentas declaradas · {preview.cases.filter(c=>c.conflicting_declarations).length} contradicciones</p>}<DialogFooter className="gap-2"><button className={styles.button} onClick={()=>setPreview(null)}>Descartar selección</button><button className={styles.primaryButton} onClick={apply}>Mostrar matriz revisada</button></DialogFooter></DialogContent></Dialog>
    <Dialog open={!!error} onOpenChange={open=>{if(!open)setError('');}}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">No se pudo revisar la aceptación</DialogTitle><DialogDescription>{error}</DialogDescription></DialogHeader><button className={styles.primaryButton} onClick={()=>setError('')}>Entendido</button></DialogContent></Dialog>
    <Dialog open={confirmClear} onOpenChange={setConfirmClear}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">¿Retirar la selección local?</DialogTitle><DialogDescription>Se retirarán los datos de esta revisión en pantalla. Los archivos originales permanecen en tu equipo.</DialogDescription></DialogHeader><DialogFooter className="gap-2"><button className={styles.button} onClick={()=>setConfirmClear(false)}>Conservar selección</button><button className={styles.primaryButton} onClick={clear}>Retirar datos de aceptación</button></DialogFooter></DialogContent></Dialog>
  </section>;
}
