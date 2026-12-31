"use client";
import { useRef, useState } from 'react';
import { ArrowLeftRight } from 'lucide-react';
import { operationStyles as styles, SectionHeading } from '@/components/operations/OperationsUI';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useLocalReviewTask } from '@/hooks/useLocalReviewTask';
import { readAcceptanceRetest } from '@/lib/acceptance-retest-file';
import { retestCases, retestLabels, resultLabels, retestMarkdown, type AcceptanceRetest, type RetestFilter } from '@/lib/acceptance-retest';
import { downloadLocalEvidence } from '@/lib/local-evidence-export';
import { toast } from '@/lib/feedback';

export function AcceptanceRetestReview() {
  const begin = useLocalReviewTask(), sequence = useRef(0), active = useRef<AcceptanceRetest | null>(null);
  const [beforeRevision, setBeforeRevision] = useState(''), [afterRevision, setAfterRevision] = useState('');
  const [beforeFile, setBeforeFile] = useState<File | null>(null), [afterFile, setAfterFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [clearOpen, setClearOpen] = useState(false);
  const [preview, setPreview] = useState<AcceptanceRetest | null>(null), [report, setReport] = useState<AcceptanceRetest | null>(null);
  const [filter, setFilter] = useState<RetestFilter>('all');
  const locked = busy || !!preview || !!report;
  const action = styles.button + ' h-auto min-h-11 max-w-full whitespace-normal';
  const revise = async () => {
    const ticket = ++sequence.current;
    let guard: (() => void) | undefined;
    try {
      const owner = begin(); guard = () => { owner(); if (ticket !== sequence.current) throw Error('Selección cambiada.'); };
      guard(); active.current = null; setReport(null); setPreview(null); setFilter('all'); setBusy(true);
      if (!beforeFile || !afterFile) throw Error('Faltan originales.');
      const result = await readAcceptanceRetest(beforeFile, afterFile, beforeRevision.trim(), afterRevision.trim(), guard);
      guard(); setPreview(result);
    } catch {
      try { guard?.(); setError('No se pudieron comparar las rondas completas. Revisa dos originales de hasta 64 KiB, revisiones exactas, el mismo equipo/navegador/rol y una nueva ronda posterior al primer informe. Usa HTTPS o localhost. Se omiten contenidos privados.'); } catch { /* Retired account or selection. */ }
    } finally { try { guard?.(); setBusy(false); } catch { /* Obsolete completion. */ } }
  };
  const apply = () => {
    try { begin()(); if (!preview) throw Error('Sin comparación.'); active.current = preview; setReport(preview); setPreview(null); }
    catch { setPreview(null); setError('La sesión cambió. Revisa nuevamente los originales.'); }
  };
  const clear = () => {
    try { begin()(); sequence.current++; active.current = null; setBeforeRevision(''); setAfterRevision(''); setBeforeFile(null); setAfterFile(null); setReport(null); setPreview(null); setBusy(false); setFilter('all'); setClearOpen(false); }
    catch { setClearOpen(false); setError('La sesión cambió.'); }
  };
  const changeFilter = (value: RetestFilter) => {
    try { begin()(); if (active.current !== report) throw Error('Revisión retirada.'); setFilter(value); }
    catch { setError('La sesión o revisión cambió.'); }
  };
  const download = (format: 'json' | 'markdown') => {
    try {
      const owner = begin(), snapshot = report;
      const guard = () => { owner(); if (!snapshot || active.current !== snapshot) throw Error('Revisión retirada.'); };
      guard();
      const content = format === 'json' ? JSON.stringify(snapshot, null, 2) + '\n' : retestMarkdown(snapshot!);
      downloadLocalEvidence(content, format === 'json' ? 'application/json' : 'text/markdown;charset=utf-8',
        'delivery360-correcciones-' + snapshot!.sources.after.revision.slice(0, 12) + (format === 'json' ? '.json' : '.md'), guard);
      toast.info(format === 'json' ? 'Correcciones JSON preparadas sin notas, cuentas ni equipos. La aceptación sigue pendiente.'
        : 'Correcciones Markdown preparadas sin notas, cuentas ni equipos. La aceptación sigue pendiente.');
    } catch { setError('No se pudo descargar la comparación. Revisa sesión y selección.'); }
  };
  return <section aria-label="Revisar correcciones de aceptación" className={styles.panel + ' min-w-0 space-y-4 border-violet-200 bg-gradient-to-br from-violet-50 via-white to-blue-50 p-5'}>
    <SectionHeading icon={ArrowLeftRight} title="Revisar correcciones conservando los originales" description="Compara una ronda anterior y una nueva prueba para detectar correcciones declaradas, regresiones y casos sin repetir." />
    <p className="text-sm leading-relaxed text-slate-700">Se mantienen los quince casos y las referencias de ambos archivos. Un conforme posterior no borra el fallo original. La coincidencia de contexto, identidad y fechas sigue siendo declarada.</p>
    <details className="min-w-0 space-y-4"><summary className="cursor-pointer font-semibold text-violet-900">Comparar dos rondas de aceptación</summary>
      <p className="text-xs text-slate-600">Elige los originales privados y sus revisiones Git completas. La nueva ronda debe comenzar al terminar la exportación anterior. Los archivos se identifican en HTTPS o localhost y permanecen en esta pestaña.</p>
      <div className="grid min-w-0 gap-4 md:grid-cols-2">
        <div className="min-w-0 space-y-3 rounded-xl border border-blue-200 bg-blue-50 p-4">
          <label className="block text-sm font-medium">Revisión Git anterior<input aria-label="Revisión Git anterior" className={styles.field + ' mt-1 font-mono'} maxLength={40} autoComplete="off" disabled={locked} value={beforeRevision} onChange={e => { sequence.current++; setBeforeRevision(e.target.value); }} /></label>
          <label className="block text-sm font-medium">Ronda anterior JSON<input aria-label="Ronda anterior JSON" type="file" accept=".json,application/json" disabled={locked} className="mt-2 block w-full min-w-0 text-sm" onChange={e => { sequence.current++; setBeforeFile(e.target.files?.[0] ?? null); e.target.value = ''; }} /></label>
          <p className="text-xs text-slate-600">{beforeFile ? 'Original anterior seleccionado' : 'Sin original anterior'}</p>
        </div>
        <div className="min-w-0 space-y-3 rounded-xl border border-violet-200 bg-violet-50 p-4">
          <label className="block text-sm font-medium">Revisión Git posterior<input aria-label="Revisión Git posterior" className={styles.field + ' mt-1 font-mono'} maxLength={40} autoComplete="off" disabled={locked} value={afterRevision} onChange={e => { sequence.current++; setAfterRevision(e.target.value); }} /></label>
          <label className="block text-sm font-medium">Ronda posterior JSON<input aria-label="Ronda posterior JSON" type="file" accept=".json,application/json" disabled={locked} className="mt-2 block w-full min-w-0 text-sm" onChange={e => { sequence.current++; setAfterFile(e.target.files?.[0] ?? null); e.target.value = ''; }} /></label>
          <p className="text-xs text-slate-600">{afterFile ? 'Original posterior seleccionado' : 'Sin original posterior'}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2"><button type="button" className={action} disabled={locked} onClick={() => void revise()}>Revisar dos rondas</button><button type="button" className={action} onClick={() => setClearOpen(true)}>Retirar comparación de correcciones</button></div>
      {busy && <p role="status">Revisando los dos originales completos…</p>}
      {report && <div className="min-w-0 space-y-4" data-testid="acceptance-retest">
        <div className="grid gap-3 sm:grid-cols-3"><p className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm" data-testid="retest-recovered">Correcciones declaradas: {report.counts.declared_recovered}</p><p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm" data-testid="retest-regressions">Regresiones: {report.counts.regressed}</p><p className="rounded-xl border border-blue-200 bg-blue-50 p-3 text-sm">Sin nueva prueba: {report.counts.not_retested}</p></div>
        <p className="text-sm font-semibold">Incidencias anteriores pendientes: {report.unresolved_prior_incident_count}. Incidencias nuevas: {report.new_incident_count}. Preparación verificada: {report.baseline.percent}%.</p>
        <p className="text-sm text-slate-700">{report.ready_for_responsible_review ? 'Todos los casos conformes declarados; falta revisión responsable.' : 'Completa o revisa los casos pendientes antes de preparar el cierre.'}</p>
        <div className="flex flex-wrap gap-2"><button type="button" className={action} onClick={() => download('json')}>Descargar correcciones JSON</button><button type="button" className={action} onClick={() => download('markdown')}>Descargar correcciones Markdown</button></div>
        <p className="text-xs text-slate-600">Las descargas incluyen los quince casos aunque filtres la vista. Omiten notas, cuentas y equipos; conserva los dos originales privados.</p>
        <div className="flex flex-wrap gap-2" aria-label="Filtrar correcciones">{([['all', 'Todos los cambios'], ['followup', 'Pendientes de nueva revisión'], ['recovered', 'Correcciones declaradas'], ['regressed', 'Regresiones declaradas']] as const).map(([key, label]) => <button type="button" key={key} aria-pressed={filter === key} className={action} onClick={() => changeFilter(key)}>{label}</button>)}</div>
        <p className="text-sm">{retestCases(report, filter).length} de 15 casos visibles</p>
        <ul className="grid min-w-0 gap-3 lg:grid-cols-2">{retestCases(report, filter).map(row => <li key={row.id} data-retest-case={row.id} className="min-w-0 space-y-2 rounded-xl border border-violet-100 bg-white p-4 text-sm"><h4 className="font-semibold">{row.title}</h4><p>Antes: {resultLabels[row.before]}. Después: {resultLabels[row.after]}.</p><p className="font-semibold text-violet-900">{retestLabels[row.change]}</p></li>)}</ul>
        <details className="rounded-xl border border-slate-200 p-3 text-xs"><summary className="cursor-pointer font-semibold">Referencias de los originales</summary>{(['before', 'after'] as const).map(key => <div key={key} className="mt-3 space-y-1 break-all font-mono"><p>{key === 'before' ? 'Anterior' : 'Posterior'}: {report.sources[key].revision}</p><p>{report.sources[key].sha256}</p></div>)}</details>
      </div>}
    </details>
    <Dialog open={!!preview} onOpenChange={v => { if (!v) setPreview(null); }}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">Revisar corrección declarada</DialogTitle><DialogDescription>Se validaron ambos originales y su contexto y cronología declarados. Mostrar conserva las referencias sin aprobar aceptación ni borrar incidencias.</DialogDescription></DialogHeader><p className="text-sm">{preview?.counts.declared_recovered} correcciones declaradas · {preview?.counts.regressed} regresiones</p><DialogFooter className="gap-2"><button className={action} onClick={() => setPreview(null)}>Descartar comparación revisada</button><button className={action} onClick={apply}>Mostrar correcciones revisadas</button></DialogFooter></DialogContent></Dialog>
    <Dialog open={!!error} onOpenChange={v => { if (!v) setError(''); }}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">No se pudo revisar la corrección</DialogTitle><DialogDescription>{error}</DialogDescription></DialogHeader><button className={action} onClick={() => setError('')}>Entendido</button></DialogContent></Dialog>
    <Dialog open={clearOpen} onOpenChange={setClearOpen}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">¿Retirar la comparación de correcciones?</DialogTitle><DialogDescription>Se retirarán los datos de esta pestaña. Los dos originales permanecen intactos en tu equipo.</DialogDescription></DialogHeader><DialogFooter className="gap-2"><button className={action} onClick={() => setClearOpen(false)}>Conservar comparación</button><button className={action} onClick={clear}>Retirar correcciones revisadas</button></DialogFooter></DialogContent></Dialog>
  </section>;
}
