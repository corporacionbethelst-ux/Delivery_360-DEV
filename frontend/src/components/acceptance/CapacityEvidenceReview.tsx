"use client";

import { useRef, useState } from 'react';
import { Gauge } from 'lucide-react';
import { operationStyles as styles, SectionHeading } from '@/components/operations/OperationsUI';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useLocalReviewTask } from '@/hooks/useLocalReviewTask';
import { readCapacityFile, type CapacitySummary, type CapacityEndpoint } from '@/lib/capacity-summary';
import { downloadLocalEvidence } from '@/lib/local-evidence-export';
import { toast } from '@/lib/feedback';

const labels: Record<CapacityEndpoint, string> = { heartbeat: 'Ubicación GPS', profile: 'Perfil', owned_orders: 'Órdenes propias' };
const number = (value: number) => value.toLocaleString('es-VE', { maximumFractionDigits: 3 });

export function CapacityEvidenceReview() {
  const begin = useLocalReviewTask(), sequence = useRef(0), current = useRef<CapacitySummary | null>(null);
  const errorFocus = useRef<HTMLElement | null>(null), clearFocus = useRef<HTMLButtonElement>(null);
  const [revision, setRevision] = useState(''), [report, setReport] = useState<CapacitySummary | null>(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState(false), [clearOpen, setClearOpen] = useState(false);
  const retire = () => { sequence.current++; current.current = null; setReport(null); setBusy(false); setError(false); };
  const load = async (file: File) => {
    retire(); const ticket = sequence.current; let guard: (() => void) | undefined;
    try {
      const owner = begin(); guard = () => { owner(); if (ticket !== sequence.current) throw Error('Selección cambiada.'); };
      guard(); setBusy(true); const value = await readCapacityFile(file, revision, guard); guard();
      current.current = value; setReport(value);
    } catch { try { guard?.(); setError(true); } catch { /* Retired reads cannot publish feedback. */ } }
    finally { try { guard?.(); setBusy(false); } catch { /* A later selection owns its loading state. */ } }
  };
  const download = () => {
    try {
      const owner = begin(); const guard = () => { owner(); if (!report || current.current !== report) throw Error('Resumen cambiado.'); };
      guard(); downloadLocalEvidence(JSON.stringify(report, null, 2) + '\n', 'application/json', 'delivery360-resumen-capacidad.json', guard);
      toast.info('Resumen de capacidad preparado. Comprueba la descarga; no acredita aceptación ni cambia el avance.');
    } catch { setError(true); }
  };
  return <section aria-label="Revisar capacidad de laboratorio" className={styles.panel + ' space-y-5 overflow-hidden p-5'}>
    <SectionHeading icon={Gauge} title="Revisar el ensayo de un segundo" description="Contrasta el resumen de la carga combinada con una revisión Git conocida. El archivo se lee solo en esta pestaña." />
    <p className="rounded-xl border border-cyan-200 bg-gradient-to-br from-cyan-50 via-blue-50 to-indigo-50 p-4 text-sm leading-relaxed text-blue-950">Usa public-summary.json, exportado por el verificador del ensayo completo. Hasta 64 KiB, sin cuentas, notas ni datos de órdenes. Esta lectura comprueba consistencia declarada; no autentica el archivo ni recalcula las muestras originales.</p>
    <div className="grid gap-4 md:grid-cols-2">
      <label className="min-w-0 text-sm font-semibold">Revisión Git del ensayo<input className={styles.field + ' mt-2 w-full min-w-0 font-mono'} value={revision} maxLength={40} autoComplete="off" spellCheck={false} onChange={e => { retire(); setRevision(e.target.value); }} placeholder="SHA completo de 40 caracteres" /></label>
      <label className="min-w-0 text-sm font-semibold">Seleccionar resumen de capacidad<input className="mt-2 block w-full min-w-0 text-sm" type="file" accept=".json,application/json" disabled={!/^[a-f0-9]{40}$/.test(revision)} onChange={e => { const file = e.target.files?.[0]; e.target.value = ''; if (file) { errorFocus.current = e.currentTarget; void load(file); } }} /></label>
    </div>
    {busy && <p role="status">Revisando resumen de capacidad…</p>}
    <button type="button" className={styles.button} ref={clearFocus} onClick={() => setClearOpen(true)}>Retirar resumen de capacidad</button>
    {report && <div data-testid="capacity-evidence" className="space-y-4 break-words">
      <p role="status" className={'rounded-xl border p-4 text-sm font-semibold ' + (report.latency.within_reference ? 'border-emerald-200 bg-emerald-50 text-emerald-950' : 'border-amber-200 bg-amber-50 text-amber-950')}>{report.latency.within_reference ? 'El agregado declarado cumple p95 ≤ 1 segundo.' : 'El agregado declarado incumple p95 ≤ 1 segundo.'} La capacidad productiva sigue pendiente.</p>
      <div className="grid gap-3 lg:grid-cols-3">{(Object.keys(labels) as CapacityEndpoint[]).map(key => <article key={key} className="min-w-0 rounded-xl border border-blue-200 bg-gradient-to-br from-blue-50 to-cyan-50 p-4">
        <h3 className="font-semibold text-blue-950">{labels[key]}</h3><dl className="mt-3 space-y-2 text-sm"><div><dt>p95 de toda la ejecución</dt><dd className="text-xl font-bold text-blue-800">{number(report.latency.endpoint_p95_ms[key])} ms</dd></div><div><dt>Peor ráfaga: p95</dt><dd className="font-semibold text-amber-900">{number(report.latency.worst_round_p95_ms[key])} ms</dd></div></dl>
      </article>)}</div>
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm leading-relaxed"><p>50 repartidores · 15 minutos · 61 rondas · 9.350 solicitudes.</p><p>15 órdenes completas · 90 llamadas de negocio · 30 tareas SLA · 1 worker real.</p><p>Sesiones: renovación p95 {number(report.latency.endpoint_p95_ms.session_refresh)} ms · verificación p95 {number(report.latency.endpoint_p95_ms.session_identity)} ms. Estas consultas también participan en el resultado del verificador.</p><p>15 alertas y 15 repeticiones sin duplicados. Conservación declarada de {report.observed.protected_tables} tablas y documentos; fixtures retirados y worker detenido.</p><p>CPU API máxima: {number(report.resources.api_cpu_peak_percent)}% · memoria máxima: {number(report.resources.api_memory_peak_bytes / 1048576)} MiB · {report.resources.affinity_cpus} núcleos de afinidad. La CPU puede superar el 100% con varios núcleos.</p><p>{report.resources.samples} muestras de recursos durante {number(report.resources.seconds)} segundos; incluyen sobrecarga del observador y excluyen la recuperación posterior. Esto no demuestra una mejora ni margen productivo.</p></div>
      <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">El p95 global y la peor ráfaga son medidas distintas. Conserva también las rondas lentas. Importar o descargar este resumen no acredita autenticidad, aceptación ni el servidor definitivo.</p>
      <p className="break-all text-xs text-slate-600">Revisión declarada: {report.source_revision}</p>
      <button type="button" className={styles.primaryButton} onClick={e => { errorFocus.current = e.currentTarget; download(); }}>Descargar resumen de capacidad</button>
    </div>}
    <Dialog open={error} onOpenChange={setError}><DialogContent className="max-h-[85dvh] overflow-y-auto" onCloseAutoFocus={event => { event.preventDefault(); (errorFocus.current?.isConnected ? errorFocus.current : clearFocus.current)?.focus(); }}><DialogHeader><DialogTitle>No se pudo revisar la capacidad</DialogTitle><DialogDescription>Revisa la sesión, el SHA completo y public-summary.json de la carga combinada, hasta 64 KiB. Un archivo incompatible o contradictorio se rechaza completo; se omiten nombres y contenido privado.</DialogDescription></DialogHeader><button type="button" className={styles.primaryButton} onClick={() => setError(false)}>Entendido</button></DialogContent></Dialog>
    <Dialog open={clearOpen} onOpenChange={setClearOpen}><DialogContent className="max-h-[85dvh] overflow-y-auto" onCloseAutoFocus={event => { event.preventDefault(); clearFocus.current?.focus(); }}><DialogHeader><DialogTitle>¿Retirar el resumen de capacidad?</DialogTitle><DialogDescription>Se retirarán la selección y sus resultados de esta pestaña. El archivo original permanece en el equipo.</DialogDescription></DialogHeader><DialogFooter><button className={styles.button} onClick={() => setClearOpen(false)}>Conservar resumen</button><button className={styles.primaryButton} onClick={() => { retire(); setRevision(''); setClearOpen(false); }}>Retirar datos de capacidad</button></DialogFooter></DialogContent></Dialog>
  </section>;
}
