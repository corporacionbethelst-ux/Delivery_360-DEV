"use client";

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ClipboardList, Download, ExternalLink, ListChecks, ShieldCheck } from 'lucide-react';
import { toast } from '@/lib/feedback';
import { ManagerPageBoundary } from '@/components/layout/ManagerPageBoundary';
import { OperationsHeader, SectionHeading, operationStyles as styles } from '@/components/operations/OperationsUI';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useAuthStore } from '@/stores/authStore';
import { capturePrivateTask } from '@/lib/private-task';
import { getCredentialGeneration, getStoredTokens, expireAuthSession } from '@/lib/auth-session';
import { baseline, catalog, initialResults, makeReport, validateContext, type CaseStatus, type RoundContext } from '@/lib/local-acceptance';

import { readAcceptanceFile, type AcceptanceReport, type ResumeIdentity } from '@/lib/acceptance-file';

import { AcceptanceDraftProtection } from '@/components/acceptance/AcceptanceDraftProtection';

import { FunctionalAcceptanceGuide } from '@/components/acceptance/FunctionalAcceptanceGuide';
import { PhaseOneAcceptanceGuide } from '@/components/acceptance/PhaseOneAcceptanceGuide';
import { isPhaseOneCase } from '@/lib/phase-one-acceptance';
import { PhaseTwoAcceptanceGuide } from '@/components/acceptance/PhaseTwoAcceptanceGuide';
import { isPhaseTwoCase } from '@/lib/phase-two-acceptance';
import { acceptanceHandoff } from '@/lib/acceptance-handoff';
import { closureHandoff, CLOSURE_DOWNLOAD_NOTICE } from '@/lib/production-closure';
import { ProductionClosureGuide } from '@/components/acceptance/ProductionClosureGuide';

import { acceptanceCriteria, visibleAcceptanceCases, type AcceptanceFilter } from '@/lib/acceptance-triage';

const labels = { not_run: 'Sin ejecutar', passed: 'Conforme declarado', failed: 'Falló', blocked: 'Bloqueado' };
export default function AcceptancePage() {
  return <ManagerPageBoundary scope="local-acceptance" requireActive><AcceptanceCenter /></ManagerPageBoundary>;
}
function AcceptanceCenter() {
  const user = useAuthStore(s => s.user);
  const [revision, setRevision] = useState(''), [device, setDevice] = useState(''), [browser, setBrowser] = useState('');
  const [context, setContext] = useState<RoundContext | null>(null), [results, setResults] = useState(initialResults);
  const [error, setError] = useState(''), [confirmReset, setConfirmReset] = useState(false);
  const [importing, setImporting] = useState(false), [preview, setPreview] = useState<AcceptanceReport | null>(null);
  const [downloadedRound, setDownloadedRound] = useState<string | null>(null);
  const [savedRound, setSavedRound] = useState<string | null>(null);
  const roundSnapshot = context ? JSON.stringify({ context, results }) : null;
  const needsSave = roundSnapshot !== null && roundSnapshot !== savedRound;
  const sequence = useRef(0), alive = useRef(true);
  const identityKey = JSON.stringify([revision.trim(), device.trim(), browser.trim(), user?.id, user?.role]);
  const identityNow = useRef(identityKey); identityNow.current = identityKey;
  const [filter, setFilter] = useState<AcceptanceFilter>('all');
  const [caseScope, setCaseScope] = useState<'all' | 'phase1' | 'phase2'>('all');
  const [caseToReview, setCaseToReview] = useState<string | null>(null);
  useEffect(() => {
    if (!caseToReview) return;
    const target = document.getElementById('acceptance-case-' + caseToReview);
    target?.scrollIntoView?.({ block: 'start', behavior: 'auto' });
    target?.focus({ preventScroll: true });
    setCaseToReview(null);
  }, [caseToReview, filter, caseScope]);
  const reviewCase = (id: string, phase: 'all' | 'phase1' | 'phase2' = 'all') => {
    try {
      assertOwner();
      if (!alive.current || !catalog.cases.some(item => item.id === id) || (phase === 'phase1' && !isPhaseOneCase(id)) || (phase === 'phase2' && !isPhaseTwoCase(id))) return;
      setCaseScope(phase); setFilter('all'); setCaseToReview(id);
    } catch { if (alive.current) setError('La sesión cambió. Revisa el acceso antes de continuar.'); }
  };
  const focusScope = (value: 'all' | 'phase1' | 'phase2') => {
    try { assertOwner(); if (alive.current) { setCaseScope(value); setFilter('all'); } }
    catch { if (alive.current) setError('La sesión cambió. Revisa el acceso antes de continuar.'); }
  };

  const visible = visibleAcceptanceCases(results, filter).filter(row => caseScope === 'all' || (caseScope === 'phase1' ? isPhaseOneCase(row.id) : isPhaseTwoCase(row.id))).map(r => r.id);
  const criteria = acceptanceCriteria(results);
  const mountedGeneration = useRef(getCredentialGeneration()).current;
  useEffect(() => {
    // Cleanup invalidates the latest read through this stable counter object.
    const pendingReads = sequence;
    let expired = false;
    const observe = () => {
      if (!getStoredTokens().accessToken && !expired) {
        expired = true;
        expireAuthSession({ generation: getCredentialGeneration() });
      }
    };
    const visibility = () => { if (document.visibilityState === 'visible') observe(); };
    const storage = (event: StorageEvent) => {
      if (event.key === null || event.key === 'access_token' || event.key === 'refresh_token') observe();
    };
    window.addEventListener('storage', storage);
    window.addEventListener('focus', observe);
    document.addEventListener('visibilitychange', visibility);
    alive.current = true;
    return () => { alive.current = false; pendingReads.current++; window.removeEventListener('storage', storage); window.removeEventListener('focus', observe); document.removeEventListener('visibilitychange', visibility); };
  }, []);
  const assertOwner = () => {
    const task = capturePrivateTask(), live = useAuthStore.getState();
    if (task.generation !== mountedGeneration || !live.isAuthenticated || live.user?.is_active !== true || !user || live.user?.id !== user.id || live.user?.role !== user.role
        || !['GERENTE', 'SUPERADMIN'].includes(user.role)) throw new Error('La sesión cambió. Vuelve a iniciar una ronda.');
    task.assertCurrent();
    return task;
  };
  const importFile = async (file: File) => {
    const ticket = ++sequence.current, key = identityKey;
    const guard = () => { assertOwner(); if (!alive.current || ticket !== sequence.current || identityNow.current !== key) throw Error('Ronda cambiada'); };
    try {
      guard();
      const identity: ResumeIdentity = { revision: revision.trim(), device: device.trim(), browser: browser.trim(), operator_id: user!.id, operator_role: user!.role as ResumeIdentity['operator_role'] };
      validateContext({ ...identity, started_at: new Date().toISOString() });
      setImporting(true); setPreview(null);
      const report = await readAcceptanceFile(file, identity, guard); guard(); setPreview(report);
    } catch {
      if (alive.current && ticket === sequence.current) setError('No se pudo revisar el archivo. Revisa los cinco datos de identidad, su formato y el límite de 64 KiB. El contenido privado se omite.');
    } finally { if (alive.current && ticket === sequence.current) setImporting(false); }
  };
  const resume = () => {
    try {
      assertOwner();
      if (!preview || JSON.stringify([preview.context.revision, preview.context.device, preview.context.browser, preview.context.operator_id, preview.context.operator_role]) !== identityNow.current) throw Error('Identidad cambiada');
      setCaseScope('all'); setFilter('all'); setContext({ ...preview.context }); setResults(preview.results.map(r => ({ ...r }))); setSavedRound(JSON.stringify({ context: preview.context, results: preview.results })); setDownloadedRound(null); setPreview(null);
      toast.info('Ronda retomada. Conserva el archivo original y descarga los cambios antes de salir.');
    } catch { setPreview(null); setError('La sesión o los datos de la ronda cambiaron. Revisa de nuevo el archivo.'); }
  };
  const start = () => {
    try {
      assertOwner();
      const next: RoundContext = { revision: revision.trim(), device: device.trim(), browser: browser.trim(),
        operator_id: user!.id, operator_role: user!.role as RoundContext['operator_role'], started_at: new Date().toISOString() };
      validateContext(next); setSavedRound(null); setDownloadedRound(null); setCaseScope('all'); setFilter('all'); setContext(next); toast.info('Ronda local iniciada. Descarga los resultados antes de cerrar sesión.');
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo iniciar la ronda.'); }
  };
  const download = (kind: 'report' | 'handoff' | 'closure' = 'report') => {
    const handoff = kind === 'handoff', closure = kind === 'closure';
    let url: string | undefined;
    try {
      const task = assertOwner();
      if (!context || context.operator_id !== user!.id || context.operator_role !== user!.role) throw new Error('Inicia una ronda con la sesión actual.');
      const report = handoff ? acceptanceHandoff(context, results) : closure ? closureHandoff(context, results) : JSON.stringify(makeReport(context, results), null, 2) + '\n';
      task.assertCurrent();
      url = URL.createObjectURL(new Blob([report], { type: handoff || closure ? 'text/markdown;charset=utf-8' : 'application/json' }));
      const anchor = document.createElement('a'); anchor.href = url;
      anchor.download = `delivery360-${handoff ? 'recorrido' : closure ? 'cierre' : 'aceptacion'}-${context.revision.slice(0, 12)}.${handoff || closure ? 'md' : 'json'}`;
      document.body.appendChild(anchor);
      try { task.assertCurrent(); anchor.click(); task.assertCurrent(); if (kind === 'report') setDownloadedRound(roundSnapshot); } finally { anchor.remove(); }
      toast.info(closure ? CLOSURE_DOWNLOAD_NOTICE : handoff ? 'Recorrido preparado para descargar. Incluye los 15 casos sin observaciones ni cuentas; la aceptación sigue pendiente.' : 'Informe preparado para descargar. Comprueba que guardaste el archivo; sigue pendiente de revisión.');
    } catch { setError('No se pudo descargar el informe. Revisa la sesión y las observaciones de los casos fallidos o bloqueados; después vuelve a intentarlo.'); }
    finally { if (url) { const captured = url; window.setTimeout(() => URL.revokeObjectURL(captured), 1000); } }
  };
  const confirmSaved = () => {
    try {
      assertOwner();
      if (!roundSnapshot || downloadedRound !== roundSnapshot) throw new Error('Informe desactualizado');
      setSavedRound(roundSnapshot);
      toast.info('Guardado confirmado para esta versión de la ronda. Cada cambio posterior requiere descargar un nuevo informe.');
    } catch { setError('No se pudo confirmar el guardado. Revisa la sesión y descarga el informe JSON actualizado.'); }
  };
  const update = (id: string, patch: { status?: CaseStatus; note?: string }) => {
    if (!context) return;
    try { assertOwner(); setResults(rows => rows.map(r => r.id === id ? { ...r, ...patch } : r)); }
    catch { setError('La sesión cambió. Vuelve a iniciar una ronda.'); }
  };
  const completed = results.filter(r => r.status === 'passed').length;
  return <div className={styles.page}>
    <AcceptanceDraftProtection dirty={needsSave} assertOwner={assertOwner} onError={() => setError('La sesión cambió. Revisa el acceso antes de continuar.')} />
    <OperationsHeader icon={ClipboardList} eyebrow="Preparación para producción" title="Aceptación local"
      description="Recorridos de operación, interfaz y finanzas para registrar lo que comprueban los responsables en sus equipos habituales." />
    <Link className={styles.link} href="/manager/admin/review">Revisar informes de varios responsables</Link>
    <section aria-label="Avance verificado" className="grid gap-4 sm:grid-cols-3">
      <div className="rounded-2xl border border-blue-200 bg-gradient-to-br from-blue-50 to-cyan-50 p-5"><p className="text-sm text-blue-800">Preparación productiva verificada</p><p className="mt-2 text-3xl font-bold text-blue-950">{Math.round(baseline.verified / baseline.total * 100)}%</p><p className="text-sm text-slate-700">{baseline.verified} de {baseline.total} criterios</p></div>
      <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5"><p className="text-sm text-amber-900">Criterios pendientes</p><p className="mt-2 text-3xl font-bold">{catalog.pending.length}</p><p className="text-sm text-slate-700">Cada uno necesita evidencia y revisión.</p></div>
      <div className="rounded-2xl border border-violet-200 bg-violet-50 p-5"><p className="text-sm text-violet-900">Conformes declarados en esta ronda</p><p className="mt-2 text-3xl font-bold" data-testid="declared-count">{completed}/{catalog.cases.length}</p><p className="text-sm text-slate-700">Declaración del probador; no es aprobación.</p></div>
    </section>
    <section className={`${styles.panel} space-y-4 p-5`} aria-label="Datos de la ronda">
      <SectionHeading icon={ShieldCheck} title="Identificar la prueba" description="La revisión es una declaración: copia el SHA completo de Git de la versión que estás probando. No se verifica automáticamente contra el servidor." />
      <p className="text-sm text-slate-600">El borrador vive en esta pestaña. Descárgalo antes de salir; cambiar de cuenta o credenciales lo retira. Para probar otros roles usa perfiles de navegador separados. No escribas contraseñas, tokens, OTP ni datos de clientes o bancos.</p>
      <div className="grid gap-4 lg:grid-cols-3">
        <label className="min-w-0 text-sm font-medium">Revisión Git (40 caracteres)<input className={`${styles.field} mt-1 font-mono`} value={revision} onChange={e => setRevision(e.target.value)} maxLength={40} disabled={!!context || importing || !!preview} autoComplete="off" /></label>
        <label className="min-w-0 text-sm font-medium">Dispositivo<input className={`${styles.field} mt-1`} value={device} onChange={e => setDevice(e.target.value)} maxLength={120} disabled={!!context || importing || !!preview} autoComplete="off" placeholder="Equipo y sistema operativo" /></label>
        <label className="min-w-0 text-sm font-medium">Navegador<input className={`${styles.field} mt-1`} value={browser} onChange={e => setBrowser(e.target.value)} maxLength={120} disabled={!!context || importing || !!preview} autoComplete="off" placeholder="Nombre y versión" /></label>
      </div>
      <div className="flex flex-wrap gap-3">
        {!context ? <button type="button" className={styles.primaryButton} disabled={importing || !!preview} onClick={start}>Iniciar ronda</button> : <>
          <button type="button" className={styles.primaryButton} onClick={() => download()}><Download className="h-4 w-4" aria-hidden="true" />Descargar informe JSON</button>
          <button type="button" className={styles.button} onClick={() => download('handoff')}><ClipboardList className="h-4 w-4" aria-hidden="true" />Descargar recorrido de aceptación</button>
          <button type="button" className={styles.button} onClick={() => download('closure')}><ListChecks className="h-4 w-4" aria-hidden="true" />Descargar plan de cierre</button>
          <button type="button" className={styles.button} onClick={() => setConfirmReset(true)}>Preparar otra ronda</button>
        </>}
      </div>
      {context && <div aria-label="Conservación del borrador" className={`rounded-xl border p-4 text-sm ${needsSave ? 'border-amber-200 bg-gradient-to-r from-amber-50 to-orange-50 text-amber-950' : 'border-emerald-200 bg-emerald-50 text-emerald-950'}`}>
        <p role="status" className="font-semibold">{needsSave ? 'Cambios pendientes de guardar' : 'Copia conservada de esta versión de la ronda'}</p>
        <p className="mt-2">Descarga el informe JSON y comprueba que el archivo quedó guardado antes de confirmarlo aquí. El recorrido y el plan de cierre no contienen las observaciones completas.</p>
        {needsSave && <button type="button" className={`${styles.button} mt-3`} disabled={downloadedRound !== roundSnapshot} onClick={confirmSaved}>He guardado el informe JSON actualizado</button>}
        <p className="mt-2 text-xs">Al recargar o cerrar, el navegador puede pedir confirmación. Volver con el historial o cerrar el navegador móvil por la fuerza puede perder el borrador: conserva siempre el archivo. Cambiar de cuenta o cerrar sesión retira los datos privados.</p>
      </div>}
      {!context && <div className="rounded-xl border border-violet-200 bg-violet-50 p-4 text-sm">
        <label className="block font-semibold text-violet-950">Informe de aceptación a revisar<input type="file" accept=".json,application/json" disabled={importing || !!preview} className="mt-2 block w-full min-w-0 text-sm" onChange={e => { const file = e.target.files?.[0]; e.target.value = ''; if (file) void importFile(file); }} /></label>
        <p className="mt-2 text-slate-700">Para retomar, indica primero la misma revisión, dispositivo y navegador del informe. Deben coincidir también tu cuenta y rol. Se revisa el archivo antes de aplicar resultados; no se envía al servidor.</p>
        {importing && <p role="status" className="mt-2">Revisando archivo local…</p>}
      </div>}
      <p className="text-sm text-slate-600">Puedes descargar resultados parciales. Un fallo o bloqueo requiere una observación. Ninguna selección modifica órdenes, pagos ni el porcentaje verificado.</p>
      <div className="rounded-xl border border-cyan-200 bg-gradient-to-r from-cyan-50 to-blue-50 p-4 text-sm text-slate-700"><strong className="text-blue-950">Una revisión conjunta, tres responsables.</strong> El recorrido descargable reúne los 15 casos con su página, acción, resultado esperado y estado declarado. Comparte ese recorrido sin observaciones ni cuentas; conserva los informes JSON privados para revisar las incidencias.</div>
    </section>
    <ProductionClosureGuide results={results} onReview={id => reviewCase(id)} />
    <PhaseOneAcceptanceGuide results={results} focused={caseScope === 'phase1'} onSelect={id => reviewCase(id, 'phase1')}
      onFocus={() => focusScope('phase1')} onShowAll={() => focusScope('all')} />
    <PhaseTwoAcceptanceGuide results={results} focused={caseScope === 'phase2'} onSelect={id => reviewCase(id, 'phase2')}
      onFocus={() => focusScope('phase2')} onShowAll={() => focusScope('all')} />
    {caseScope === 'all' && <FunctionalAcceptanceGuide results={results} onSelect={id => reviewCase(id)} />}
    <section className={`${styles.panel} space-y-4 p-5`} aria-label="Resultados por criterio">
      <SectionHeading icon={ListChecks} title="Resultados por criterio" description="Estos contadores describen la ronda. Cada criterio conserva su revisión responsable pendiente." />
      <div className="grid gap-3 lg:grid-cols-3">{criteria.map((c, i) => <article key={c.id} aria-label={`Resumen: ${c.title}`} className={`min-w-0 rounded-xl border p-4 ${['border-blue-200 bg-blue-50', 'border-violet-200 bg-violet-50', 'border-emerald-200 bg-emerald-50'][i]}`}>
        <h3 className="font-semibold">{c.title}</h3><p className="mt-2 text-lg font-bold">{c.counts.passed}/{c.total} conformes declarados</p>
        <p className="mt-2 text-sm">Fallos: {c.counts.failed} · Bloqueados: {c.counts.blocked} · Sin ejecutar: {c.counts.not_run}</p>
        <p className="mt-2 text-sm">Observaciones por completar: {c.missing_notes}</p><p className="mt-2 text-xs font-semibold">{c.owner} · aceptación pendiente</p>
      </article>)}</div>
      <div className="flex flex-wrap gap-2" aria-label="Filtrar recorridos">{([['all', 'Todos los casos'], ['issues', 'Fallos y bloqueos'], ['not_run', 'Sin ejecutar']] as const).map(([value, text]) => <button key={value} type="button" className={filter === value ? styles.primaryButton : styles.button} aria-pressed={filter === value} onClick={() => setFilter(value)}>{text}</button>)}</div>
      {!visible.length && <p role="status" className="rounded-xl bg-slate-50 p-3 text-sm">No hay casos en este filtro. Los resultados y el informe completo se conservan.</p>}
    </section>
    {catalog.pending.filter(p => catalog.cases.some(c => c.criterion === p.id && visible.includes(c.id))).map((criterion, groupIndex) => <section key={criterion.id} className={`${styles.panel} overflow-hidden`} aria-label={criterion.title}>
      <div className={`border-b p-5 ${['bg-blue-50', 'bg-violet-50', 'bg-emerald-50'][groupIndex]}`}><SectionHeading icon={ListChecks} title={criterion.title} description={criterion.owner} /><p className="mt-3 text-sm text-slate-700">{criterion.required_evidence}</p></div>
      <div className="divide-y divide-slate-200">{catalog.cases.filter(c => c.criterion === criterion.id && visible.includes(c.id)).map(c => {
        const result = results.find(r => r.id === c.id)!;
        return <article key={c.id} id={"acceptance-case-" + c.id} tabIndex={-1} className="scroll-mt-24 space-y-3 p-5 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600" data-case={c.id}>
          <h3 className="font-semibold">{c.title}</h3><p className="text-sm text-slate-700">{c.action}</p>
          <p className="rounded-xl bg-slate-50 p-3 text-sm"><strong>Resultado esperado: </strong>{c.expected}</p>
          <a className={styles.link} href={c.route} target="_blank" rel="noopener noreferrer">Abrir recorrido<ExternalLink className="h-4 w-4" aria-hidden="true" /></a>
          <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
            <label className="min-w-0 text-sm font-medium">Resultado: {c.title}<select className={`${styles.field} mt-1`} aria-label={`Resultado: ${c.title}`} disabled={!context} value={result.status} onChange={e => update(c.id, { status: e.target.value as CaseStatus })}>{Object.entries(labels).map(([v, label]) => <option key={v} value={v}>{label}</option>)}</select></label>
            <label className="min-w-0 text-sm font-medium">Observación: {c.title}<textarea className={`${styles.field} mt-1`} aria-label={`Observación: ${c.title}`} disabled={!context} maxLength={500} rows={2} value={result.note} onChange={e => update(c.id, { note: e.target.value })} /></label>
          </div>
        </article>;
      })}</div>
    </section>)}
    <section className={`${styles.panel} space-y-4 p-5`} aria-label="Todos los pendientes">
      <SectionHeading icon={ClipboardList} title="Qué falta cerrar" description={`${catalog.pending.length} criterios pendientes. Un informe declarado debe revisarse con el responsable y contrastarse con la revisión probada; completar casillas no cierra criterios.`} />
      <div className="grid gap-3 lg:grid-cols-2">{catalog.pending.map(p => <article key={p.id} className="min-w-0 rounded-xl border border-slate-200 p-4"><h3 className="font-semibold">{p.title}</h3><p className="mt-1 text-xs font-semibold text-blue-800">{p.owner}</p><p className="mt-2 text-sm text-slate-600">{p.required_evidence}</p></article>)}</div>
    </section>
    <Dialog open={!!preview} onOpenChange={open => { if (!open) setPreview(null); }}><DialogContent className="max-h-[85dvh] w-[calc(100%-2rem)] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle>Revisar ronda guardada</DialogTitle><DialogDescription>Coinciden cuenta, rol, revisión, dispositivo y navegador declarados. Esto no autentica el archivo ni acredita aceptación. Conserva el original; aplicar mantiene el inicio y las observaciones de esa ronda.</DialogDescription></DialogHeader>
      {preview && <div className="min-w-0 space-y-2 text-sm"><p className="break-all font-mono">{preview.context.revision}</p><p>Inicio UTC: {preview.context.started_at}</p><p>Conformes: {preview.counts.passed} · Fallos: {preview.counts.failed} · Bloqueados: {preview.counts.blocked} · Sin ejecutar: {preview.counts.not_run}</p></div>}
      <DialogFooter><button className={styles.button} onClick={() => setPreview(null)}>Conservar formulario</button><button className={styles.primaryButton} onClick={resume}>Retomar ronda revisada</button></DialogFooter></DialogContent></Dialog>
    <Dialog open={!!error} onOpenChange={open => { if (!open) setError(''); }}><DialogContent className="max-h-[85dvh] w-[calc(100%-2rem)] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle>Revisa la ronda</DialogTitle><DialogDescription>{error}</DialogDescription></DialogHeader><DialogFooter><button className={styles.primaryButton} onClick={() => setError('')}>Entendido</button></DialogFooter></DialogContent></Dialog>
    <Dialog open={confirmReset} onOpenChange={setConfirmReset}><DialogContent className="max-h-[85dvh] w-[calc(100%-2rem)] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle>¿Preparar otra ronda?</DialogTitle><DialogDescription>Los resultados de esta pestaña se retirarán. Descarga primero el informe si necesitas conservarlos.</DialogDescription></DialogHeader><DialogFooter><button className={styles.button} onClick={() => setConfirmReset(false)}>Conservar ronda</button><button className={styles.primaryButton} onClick={() => { setCaseScope('all'); setFilter('all'); setContext(null); setResults(initialResults()); setSavedRound(null); setDownloadedRound(null); setRevision(''); setDevice(''); setBrowser(''); setConfirmReset(false); }}>Retirar borrador y continuar</button></DialogFooter></DialogContent></Dialog>
  </div>;
}
