"use client";

import { useRef, useState } from 'react';
import { ClipboardList } from 'lucide-react';
import { SectionHeading, operationStyles as styles } from '@/components/operations/OperationsUI';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useLocalReviewTask } from '@/hooks/useLocalReviewTask';
import type { AcceptanceMatrix } from '@/lib/acceptance-matrix';
import { parseAcceptanceJson } from '@/lib/acceptance-file';
import { readLocalEvidence } from '@/lib/local-evidence-file';
import { downloadLocalEvidence } from '@/lib/local-evidence-export';
import { acceptanceCoverage, coverageCriteria, coverageLabels, coverageMarkdown, COVERAGE_LIMIT, validateCoveragePlan, type CoveragePlan, type CoverageTarget } from '@/lib/acceptance-coverage';
import { toast } from '@/lib/feedback';

export function AcceptanceCoverageReview({ matrix, isCurrent }: { matrix: AcceptanceMatrix; isCurrent: () => boolean }) {
  const begin = useLocalReviewTask(), sequence = useRef(0);
  const [targets, setTargets] = useState<CoverageTarget[]>([]);
  const activeTargets = useRef(targets);
  const [criterion, setCriterion] = useState(coverageCriteria[0].id);
  const [role, setRole] = useState<CoverageTarget['operator_role']>('GERENTE');
  const [device, setDevice] = useState(''), [browser, setBrowser] = useState('');
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [preview, setPreview] = useState<CoveragePlan | null>(null), [confirmClear, setConfirmClear] = useState(false);
  const current = () => {
    const owner = begin();
    const guard = () => { owner(); if (!isCurrent() || activeTargets.current !== targets) throw Error('Selección cambiada.'); };
    guard(); return guard;
  };
  const makePlan = (items = targets) => validateCoveragePlan({ schema: 1, format: 'delivery360.acceptance-coverage-plan', revision: matrix.revision, targets: items }, matrix.revision);
  const replaceTargets = (items: CoverageTarget[]) => { sequence.current++; activeTargets.current = items; setTargets(items); };
  const add = () => {
    try {
      current()();
      const plan = makePlan([...targets, { criterion, operator_role: role, device: device.trim(), browser: browser.trim() }]);
      replaceTargets(plan.targets);
    } catch { setError('No se pudo agregar el objetivo. Revisa equipo, navegador, rol, criterio, duplicados y límite de 20.'); }
  };
  const load = async (file: File) => {
    const ticket = ++sequence.current;
    let guard: (() => void) | undefined;
    try {
      const owner = current(); guard = () => { owner(); if (ticket !== sequence.current) throw Error('Selección cambiada.'); };
      guard(); setBusy(true); setPreview(null);
      const parsed = parseAcceptanceJson(await readLocalEvidence(file, guard));
      const plan = validateCoveragePlan(parsed, matrix.revision); guard(); setPreview(plan);
    } catch {
      try { guard?.(); setError('No se pudo revisar el plan completo. Revisa revisión Git, objetivos, formato y límite de 64 KiB. Se omiten contenidos privados.'); } catch { /* Retired source or account. */ }
    } finally { try { guard?.(); setBusy(false); } catch { /* Obsolete completion. */ } }
  };
  const apply = () => {
    try { current()(); if (!preview) throw Error('Sin plan'); replaceTargets(validateCoveragePlan(preview, matrix.revision).targets); setPreview(null); toast.info('Plan de cobertura aplicado. La aceptación sigue pendiente.'); }
    catch { setPreview(null); setError('La sesión o selección cambió. Revisa el plan nuevamente.'); }
  };
  const clear = () => {
    try { current()(); replaceTargets([]); setBusy(false); setPreview(null); setDevice(''); setBrowser(''); setConfirmClear(false); }
    catch { setConfirmClear(false); setError('La sesión o selección cambió.'); }
  };
  const download = (kind: 'plan' | 'json' | 'markdown') => {
    try {
      const owner = current(), ticket = sequence.current;
      const guard = () => { owner(); if (ticket !== sequence.current) throw Error('Plan cambiado.'); };
      const plan = makePlan(), report = acceptanceCoverage(plan, matrix);
      const text = kind === 'plan' ? JSON.stringify(plan, null, 2) + '\n' : kind === 'json' ? JSON.stringify(report, null, 2) + '\n' : coverageMarkdown(report);
      downloadLocalEvidence(text, kind === 'markdown' ? 'text/markdown;charset=utf-8' : 'application/json',
        'delivery360-cobertura-' + (kind === 'plan' ? 'plan-' : '') + matrix.revision.slice(0, 12) + (kind === 'markdown' ? '.md' : '.json'), guard);
      toast.info(kind === 'plan' ? 'Plan preparado: contiene dispositivos y navegadores declarados; consérvalo privado.'
        : kind === 'json' ? 'Cobertura JSON preparada sin notas, cuentas ni equipos. La aceptación sigue pendiente.'
        : 'Cobertura Markdown preparada sin notas, cuentas ni equipos. La aceptación sigue pendiente.');
    } catch { setError('No se pudo descargar la cobertura. Revisa sesión, selección y objetivos del plan.'); }
  };
  let report: ReturnType<typeof acceptanceCoverage> | null = null;
  if (targets.length) { try { report = acceptanceCoverage(makePlan(), matrix); } catch { /* Exports fail closed as well. */ } }
  const locked = busy || !!preview;
  const action = styles.button + ' h-auto min-h-11 max-w-full whitespace-normal';
  return <section aria-label="Cobertura de aceptación local" className="min-w-0 space-y-4 rounded-2xl border border-cyan-200 bg-gradient-to-br from-cyan-50 via-white to-violet-50 p-4">
    <SectionHeading icon={ClipboardList} title="Comprobar la cobertura esperada" description="Define explícitamente qué equipo, navegador y rol deben probar cada criterio local." />
    <p className="text-sm leading-relaxed text-slate-700">La matriz describe lo recibido. El plan muestra lo que falta. Un informe conforme no oculta fallos, bloqueos ni objetivos sin informe; las incidencias fuera del plan siguen visibles.</p>
    <details className="min-w-0 space-y-4">
      <summary className="cursor-pointer text-sm font-semibold text-blue-900">Planificar cobertura local</summary>
      <p className="text-xs text-slate-600">Hasta {COVERAGE_LIMIT} objetivos para operación, interfaz y finanzas. Los textos deben coincidir con el equipo y navegador declarados en los originales; los espacios exteriores se normalizan. El plan no acredita identidad ni aceptación.</p>
      <div className="grid min-w-0 gap-3 sm:grid-cols-2">
        <label className="min-w-0 text-sm font-medium">Criterio de cobertura<select aria-label="Criterio de cobertura" className={styles.field + ' mt-1 w-full min-w-0'} value={criterion} disabled={locked} onChange={e => setCriterion(e.target.value)}>{coverageCriteria.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select></label>
        <label className="min-w-0 text-sm font-medium">Rol esperado<select aria-label="Rol esperado" className={styles.field + ' mt-1 w-full min-w-0'} value={role} disabled={locked} onChange={e => setRole(e.target.value as CoverageTarget['operator_role'])}><option value="GERENTE">Gerente</option><option value="SUPERADMIN">Superadmin</option></select></label>
        <label className="min-w-0 text-sm font-medium">Dispositivo esperado<input className={styles.field + ' mt-1 w-full min-w-0'} maxLength={120} value={device} disabled={locked} onChange={e => setDevice(e.target.value)} /></label>
        <label className="min-w-0 text-sm font-medium">Navegador esperado<input className={styles.field + ' mt-1 w-full min-w-0'} maxLength={120} value={browser} disabled={locked} onChange={e => setBrowser(e.target.value)} /></label>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={action} disabled={locked || targets.length >= COVERAGE_LIMIT} onClick={add}>Agregar objetivo de cobertura</button>
        <button type="button" className={action} onClick={() => setConfirmClear(true)}>Retirar objetivos de cobertura</button>
      </div>
      <label className="block text-sm font-medium">Importar plan de cobertura<input type="file" accept=".json,application/json" disabled={locked} className="mt-2 block w-full min-w-0 text-sm" onChange={e => { const file = e.target.files?.[0]; e.target.value = ''; if (file) void load(file); }} /></label>
      {busy && <p role="status">Revisando plan completo…</p>}
      {!targets.length && <p className="rounded-xl bg-white p-4 text-sm">No hay objetivos definidos. No se puede inferir cobertura completa de una selección de informes.</p>}
      {report && <div className="min-w-0 space-y-3" data-testid="acceptance-coverage">
        <div className="grid gap-3 sm:grid-cols-3">
          <p className="rounded-xl border border-blue-100 bg-white p-3 text-sm" data-testid="coverage-matched">Con informes: {report.covered_target_count}/{report.target_count}</p>
          <p className="rounded-xl border border-violet-100 bg-white p-3 text-sm" data-testid="coverage-ready">Conformes declarados: {report.ready_target_count}/{report.target_count}</p>
          <p className="rounded-xl border border-amber-100 bg-white p-3 text-sm" data-testid="coverage-outside">Incidencias fuera del plan: {report.outside_plan_incidents.length}</p>
        </div>
        <p className="text-sm font-semibold text-slate-800">Revisión conjunta: {report.ready_for_responsible_review ? 'lista para revisión responsable' : 'faltan objetivos, recorridos o resolución de incidencias'}. Preparación verificada: {report.baseline.percent}%.</p>
        <ul className="grid min-w-0 gap-3 lg:grid-cols-2">{report.targets.map(target => <li key={target.target_index} data-coverage-target={target.target_index} className="min-w-0 space-y-2 rounded-xl border border-cyan-100 bg-white p-4 text-sm">
          <h4 className="font-semibold">Objetivo {target.target_index} · {coverageCriteria.find(c => c.id === target.criterion)!.title}</h4>
          <p className="break-words text-slate-700">{targets[target.target_index - 1].device} · {targets[target.target_index - 1].browser} · {target.operator_role}</p>
          <p className="font-semibold text-blue-900">{coverageLabels[target.state]}</p>
          <p>Informes compatibles: {target.source_indices.join(', ') || 'ninguno'}.</p>
        </li>)}</ul>
        {!!report.outside_plan_incidents.length && <details className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm"><summary className="cursor-pointer font-semibold">Revisar incidencias fuera del plan</summary><ul className="mt-2 space-y-1">{report.outside_plan_incidents.map(i => <li key={i.case_id + ':' + i.source_index}>Informe {i.source_index} · {i.case_id}: {i.status === 'failed' ? 'Falló' : 'Bloqueado'}</li>)}</ul></details>}
        {!!report.unmatched_source_indices.length && <p className="text-sm">Informes sin objetivo compatible: {report.unmatched_source_indices.join(', ')}.</p>}
        <div className="flex flex-wrap gap-2">
          <button type="button" className={action} disabled={locked} onClick={() => download('plan')}>Descargar plan de cobertura</button>
          <button type="button" className={action} disabled={locked} onClick={() => download('json')}>Descargar cobertura JSON</button>
          <button type="button" className={action} disabled={locked} onClick={() => download('markdown')}>Descargar cobertura Markdown</button>
        </div>
        <p className="text-xs text-slate-600">El plan JSON conserva equipos y navegadores para retomarlo. Los resúmenes los omiten; conserva los originales privados y su orden de selección.</p>
      </div>}
    </details>
    <Dialog open={!!preview} onOpenChange={open => { if (!open) setPreview(null); }}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">Revisar plan de cobertura</DialogTitle><DialogDescription>El plan completo corresponde a la revisión seleccionada. Aplicarlo reemplaza únicamente los objetivos de cobertura; los informes permanecen intactos.</DialogDescription></DialogHeader><p>{preview?.targets.length} objetivos declarados</p><DialogFooter className="gap-2"><button className={action} onClick={() => setPreview(null)}>Conservar plan actual</button><button className={action} onClick={apply}>Aplicar plan revisado</button></DialogFooter></DialogContent></Dialog>
    <Dialog open={!!error} onOpenChange={open => { if (!open) setError(''); }}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">No se pudo revisar la cobertura</DialogTitle><DialogDescription>{error}</DialogDescription></DialogHeader><button className={action} onClick={() => setError('')}>Entendido</button></DialogContent></Dialog>
    <Dialog open={confirmClear} onOpenChange={setConfirmClear}><DialogContent className="w-[calc(100vw-2rem)] max-h-[85dvh] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle className="pr-6">¿Retirar objetivos de cobertura?</DialogTitle><DialogDescription>Se retirará el plan de esta pestaña. Las rondas y los archivos originales se conservan.</DialogDescription></DialogHeader><DialogFooter className="gap-2"><button className={action} onClick={() => setConfirmClear(false)}>Conservar objetivos</button><button className={action} onClick={clear}>Retirar objetivos</button></DialogFooter></DialogContent></Dialog>
  </section>;
}
