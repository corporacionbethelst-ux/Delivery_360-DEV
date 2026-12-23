"use client";

import { useEffect, useRef, useState } from 'react';
import { ClipboardList, Download, ExternalLink, ListChecks, ShieldCheck } from 'lucide-react';
import { toast } from '@/lib/feedback';
import { ManagerPageBoundary } from '@/components/layout/ManagerPageBoundary';
import { OperationsHeader, SectionHeading, operationStyles as styles } from '@/components/operations/OperationsUI';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useAuthStore } from '@/stores/authStore';
import { capturePrivateTask } from '@/lib/private-task';
import { getCredentialGeneration, getStoredTokens } from '@/lib/auth-session';
import { baseline, catalog, initialResults, makeReport, validateContext, type CaseStatus, type RoundContext } from '@/lib/local-acceptance';

const labels = { not_run: 'Sin ejecutar', passed: 'Conforme declarado', failed: 'Falló', blocked: 'Bloqueado' };
export default function AcceptancePage() {
  return <ManagerPageBoundary scope="local-acceptance"><AcceptanceCenter /></ManagerPageBoundary>;
}
function AcceptanceCenter() {
  const user = useAuthStore(s => s.user);
  const [revision, setRevision] = useState(''), [device, setDevice] = useState(''), [browser, setBrowser] = useState('');
  const [context, setContext] = useState<RoundContext | null>(null), [results, setResults] = useState(initialResults);
  const [error, setError] = useState(''), [confirmReset, setConfirmReset] = useState(false);
  const mountedGeneration = useRef(getCredentialGeneration()).current;
  useEffect(() => {
    const observe = () => { getStoredTokens(); };
    const storage = (event: StorageEvent) => {
      if (event.key === null || event.key === 'access_token' || event.key === 'refresh_token') observe();
    };
    window.addEventListener('storage', storage);
    window.addEventListener('focus', observe);
    return () => { window.removeEventListener('storage', storage); window.removeEventListener('focus', observe); };
  }, []);
  const assertOwner = () => {
    const task = capturePrivateTask(), live = useAuthStore.getState();
    if (task.generation !== mountedGeneration || !live.isAuthenticated || !user || live.user?.id !== user.id || live.user?.role !== user.role
        || !['GERENTE', 'SUPERADMIN'].includes(user.role)) throw new Error('La sesión cambió. Vuelve a iniciar una ronda.');
    task.assertCurrent();
    return task;
  };
  const start = () => {
    try {
      assertOwner();
      const next: RoundContext = { revision: revision.trim(), device: device.trim(), browser: browser.trim(),
        operator_id: user!.id, operator_role: user!.role as RoundContext['operator_role'], started_at: new Date().toISOString() };
      validateContext(next); setContext(next); toast.info('Ronda local iniciada. Descarga los resultados antes de cerrar sesión.');
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo iniciar la ronda.'); }
  };
  const download = () => {
    let url: string | undefined;
    try {
      const task = assertOwner();
      if (!context || context.operator_id !== user!.id || context.operator_role !== user!.role) throw new Error('Inicia una ronda con la sesión actual.');
      const report = makeReport(context, results);
      task.assertCurrent();
      url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2) + '\n'], { type: 'application/json' }));
      const anchor = document.createElement('a'); anchor.href = url;
      anchor.download = `delivery360-aceptacion-${context.revision.slice(0, 12)}.json`;
      document.body.appendChild(anchor);
      try { task.assertCurrent(); anchor.click(); } finally { anchor.remove(); }
      toast.info('Informe preparado para descargar. Comprueba que guardaste el archivo; sigue pendiente de revisión.');
    } catch { setError('No se pudo descargar el informe. Revisa la sesión y las observaciones de los casos fallidos o bloqueados; después vuelve a intentarlo.'); }
    finally { if (url) { const captured = url; window.setTimeout(() => URL.revokeObjectURL(captured), 1000); } }
  };
  const update = (id: string, patch: { status?: CaseStatus; note?: string }) => {
    if (!context) return;
    try { assertOwner(); setResults(rows => rows.map(r => r.id === id ? { ...r, ...patch } : r)); }
    catch { setError('La sesión cambió. Vuelve a iniciar una ronda.'); }
  };
  const completed = results.filter(r => r.status === 'passed').length;
  return <div className={styles.page}>
    <OperationsHeader icon={ClipboardList} eyebrow="Preparación para producción" title="Aceptación local"
      description="Recorridos de operación, interfaz y finanzas para registrar lo que comprueban los responsables en sus equipos habituales." />
    <section aria-label="Avance verificado" className="grid gap-4 sm:grid-cols-3">
      <div className="rounded-2xl border border-blue-200 bg-gradient-to-br from-blue-50 to-cyan-50 p-5"><p className="text-sm text-blue-800">Preparación productiva verificada</p><p className="mt-2 text-3xl font-bold text-blue-950">{Math.round(baseline.verified / baseline.total * 100)}%</p><p className="text-sm text-slate-700">{baseline.verified} de {baseline.total} criterios</p></div>
      <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5"><p className="text-sm text-amber-900">Criterios pendientes</p><p className="mt-2 text-3xl font-bold">{catalog.pending.length}</p><p className="text-sm text-slate-700">Cada uno necesita evidencia y revisión.</p></div>
      <div className="rounded-2xl border border-violet-200 bg-violet-50 p-5"><p className="text-sm text-violet-900">Conformes declarados en esta ronda</p><p className="mt-2 text-3xl font-bold" data-testid="declared-count">{completed}/{catalog.cases.length}</p><p className="text-sm text-slate-700">Declaración del probador; no es aprobación.</p></div>
    </section>
    <section className={`${styles.panel} space-y-4 p-5`} aria-label="Datos de la ronda">
      <SectionHeading icon={ShieldCheck} title="Identificar la prueba" description="La revisión es una declaración: copia el SHA completo de Git de la versión que estás probando. No se verifica automáticamente contra el servidor." />
      <p className="text-sm text-slate-600">El borrador vive en esta pestaña. Descárgalo antes de salir; cambiar de cuenta o credenciales lo retira. Para probar otros roles usa perfiles de navegador separados. No escribas contraseñas, tokens, OTP ni datos de clientes o bancos.</p>
      <div className="grid gap-4 lg:grid-cols-3">
        <label className="min-w-0 text-sm font-medium">Revisión Git (40 caracteres)<input className={`${styles.field} mt-1 font-mono`} value={revision} onChange={e => setRevision(e.target.value)} maxLength={40} disabled={!!context} autoComplete="off" /></label>
        <label className="min-w-0 text-sm font-medium">Dispositivo<input className={`${styles.field} mt-1`} value={device} onChange={e => setDevice(e.target.value)} maxLength={120} disabled={!!context} autoComplete="off" placeholder="Equipo y sistema operativo" /></label>
        <label className="min-w-0 text-sm font-medium">Navegador<input className={`${styles.field} mt-1`} value={browser} onChange={e => setBrowser(e.target.value)} maxLength={120} disabled={!!context} autoComplete="off" placeholder="Nombre y versión" /></label>
      </div>
      <div className="flex flex-wrap gap-3">
        {!context ? <button type="button" className={styles.primaryButton} onClick={start}>Iniciar ronda</button> : <>
          <button type="button" className={styles.primaryButton} onClick={download}><Download className="h-4 w-4" aria-hidden="true" />Descargar informe JSON</button>
          <button type="button" className={styles.button} onClick={() => setConfirmReset(true)}>Preparar otra ronda</button>
        </>}
      </div>
      <p className="text-sm text-slate-600">Puedes descargar resultados parciales. Un fallo o bloqueo requiere una observación. Ninguna selección modifica órdenes, pagos ni el porcentaje verificado.</p>
    </section>
    {catalog.pending.filter(p => catalog.cases.some(c => c.criterion === p.id)).map((criterion, groupIndex) => <section key={criterion.id} className={`${styles.panel} overflow-hidden`} aria-label={criterion.title}>
      <div className={`border-b p-5 ${['bg-blue-50', 'bg-violet-50', 'bg-emerald-50'][groupIndex]}`}><SectionHeading icon={ListChecks} title={criterion.title} description={criterion.owner} /><p className="mt-3 text-sm text-slate-700">{criterion.required_evidence}</p></div>
      <div className="divide-y divide-slate-200">{catalog.cases.filter(c => c.criterion === criterion.id).map(c => {
        const result = results.find(r => r.id === c.id)!;
        return <article key={c.id} className="space-y-3 p-5" data-case={c.id}>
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
      <SectionHeading icon={ClipboardList} title="Qué falta cerrar" description="13 criterios pendientes. Un informe declarado debe revisarse con el responsable y contrastarse con la revisión probada; completar casillas no cierra criterios." />
      <div className="grid gap-3 lg:grid-cols-2">{catalog.pending.map(p => <article key={p.id} className="min-w-0 rounded-xl border border-slate-200 p-4"><h3 className="font-semibold">{p.title}</h3><p className="mt-1 text-xs font-semibold text-blue-800">{p.owner}</p><p className="mt-2 text-sm text-slate-600">{p.required_evidence}</p></article>)}</div>
    </section>
    <Dialog open={!!error} onOpenChange={open => { if (!open) setError(''); }}><DialogContent className="max-h-[85dvh] w-[calc(100%-2rem)] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle>Revisa la ronda</DialogTitle><DialogDescription>{error}</DialogDescription></DialogHeader><DialogFooter><button className={styles.primaryButton} onClick={() => setError('')}>Entendido</button></DialogFooter></DialogContent></Dialog>
    <Dialog open={confirmReset} onOpenChange={setConfirmReset}><DialogContent className="max-h-[85dvh] w-[calc(100%-2rem)] overflow-y-auto rounded-2xl"><DialogHeader><DialogTitle>¿Preparar otra ronda?</DialogTitle><DialogDescription>Los resultados de esta pestaña se retirarán. Descarga primero el informe si necesitas conservarlos.</DialogDescription></DialogHeader><DialogFooter><button className={styles.button} onClick={() => setConfirmReset(false)}>Conservar ronda</button><button className={styles.primaryButton} onClick={() => { setContext(null); setResults(initialResults()); setRevision(''); setDevice(''); setBrowser(''); setConfirmReset(false); }}>Retirar borrador y continuar</button></DialogFooter></DialogContent></Dialog>
  </div>;
}
