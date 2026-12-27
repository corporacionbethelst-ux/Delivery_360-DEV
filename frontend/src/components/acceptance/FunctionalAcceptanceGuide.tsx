"use client";

import { useState } from 'react';
import { CapacityReference } from '@/components/acceptance/CapacityReference';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { Route, ArrowDownRight } from 'lucide-react';
import { operationStyles as styles, SectionHeading } from '@/components/operations/OperationsUI';
import { functionalAcceptance } from '@/lib/functional-acceptance';
import type { CaseResult } from '@/lib/local-acceptance';

const labels = { not_run: 'Sin ejecutar', passed: 'Conforme declarado', failed: 'Falló', blocked: 'Bloqueado' };
export function FunctionalAcceptanceGuide({ results, onSelect }: {
  results: readonly CaseResult[]; onSelect: (id: string) => void;
}) {
  const plan = functionalAcceptance(results);
  const [otpHelp, setOtpHelp] = useState(false);
  return <section aria-label="Guía de validación funcional" className={styles.panel + ' space-y-4 overflow-hidden p-5'}>
    <SectionHeading icon={Route} title="Validar el ciclo funcional" description="Un orden sugerido para probar con tus cuentas y datos de prueba; navegar no ejecuta acciones de negocio ni cambia resultados." />
    <div className="rounded-xl border border-blue-200 bg-gradient-to-br from-blue-50 to-cyan-50 p-4 text-sm">
      <p className="font-semibold text-blue-950">Dos órdenes de prueba: A para entregar y B para devolver</p>
      <p className="mt-2 text-slate-700">Usa perfiles separados para administración, otro responsable y repartidor. No compartas credenciales. Si un enlace no está habilitado para tu rol, usa el perfil autorizado o registra Bloqueado. La guía no recopila referencias de órdenes, OTP ni datos bancarios. No los escribas en los campos ni en el informe.</p>
      <p className="mt-2 font-semibold text-blue-900" data-testid="functional-declared-count">{plan.passed}/{plan.total} recorridos prioritarios conformes declarados</p>
      <p className="mt-1 text-slate-700">La ronda completa conserva {plan.completeRoundTotal} casos. También debes revisar interfaz, incidencias y turnos. Estas declaraciones no cierran criterios ni modifican la preparación productiva.</p>
    </div>
    <CapacityReference />
    <Dialog open={otpHelp} onOpenChange={setOtpHelp}>
      <DialogTrigger asChild><button type="button" className={styles.button + ' max-w-full whitespace-normal'}>¿Dónde recibo el OTP de prueba?</button></DialogTrigger>
      <DialogContent className="max-h-[85vh] overflow-y-auto">
        <DialogHeader><DialogTitle>Recibir el OTP autorizado</DialogTitle><DialogDescription>El código corresponde al destinatario de la orden; la guía no lo genera ni lo muestra.</DialogDescription></DialogHeader>
        <ol className="list-decimal space-y-3 pl-5 text-sm leading-relaxed text-slate-700">
          <li>Con la orden en ruta y su correo válido, Gerente o Superadmin puede usar «Enviar OTP por correo» en Órdenes.</li>
          <li>El destinatario de prueba revisa su correo. En un laboratorio con buzón local privado habilitado, consulta ese buzón usando sus credenciales locales.</li>
          <li>Introduce el código vigente al entregar. Un mensaje de envío aceptado significa que el servidor de correo lo recibió; comprueba también que llegó al buzón.</li>
        </ol>
        <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">Si no hay correo configurado o no llega el código autorizado, registra Bloqueado. Conserva la protección: no cambies la base de datos ni escribas OTP o credenciales en informes o capturas compartidas.</p>
        <DialogFooter><button type="button" className={styles.primaryButton} onClick={() => setOtpHelp(false)}>Entendido</button></DialogFooter>
      </DialogContent>
    </Dialog>
    <ol className="grid gap-3 lg:grid-cols-2">
      {plan.steps.map((step, index) => <li key={step.id} data-functional-step={step.id} className={'min-w-0 rounded-xl border p-4 ' + (step.status === 'failed' || step.status === 'blocked' ? 'border-amber-200 bg-amber-50' : 'border-slate-200 bg-slate-50')}>
        <p className="text-xs font-semibold uppercase tracking-wide text-blue-700">{step.track}</p>
        <h3 className="mt-1 font-semibold">{index + 1}. {step.title}</h3>
        <p className="mt-2 text-sm leading-relaxed text-slate-700">{step.detail}</p>
        <p className="mt-2 text-sm font-semibold">{labels[step.status]}</p>
        <button type="button" className={styles.button + ' mt-3 max-w-full whitespace-normal text-left'} aria-label={'Revisar caso: ' + step.caseTitle} onClick={() => onSelect(step.id)}>Revisar caso<ArrowDownRight aria-hidden="true" className="h-4 w-4 shrink-0" /></button>
      </li>)}
    </ol>
    {plan.next ? <button type="button" className={styles.primaryButton + ' max-w-full whitespace-normal'} onClick={() => plan.next && onSelect(plan.next)}>Revisar próximo caso prioritario</button>
      : <p role="status" className="rounded-xl border border-violet-200 bg-violet-50 p-3 text-sm text-violet-950">Revisa los demás casos de la ronda y descarga el informe para revisión responsable. Los ocho conformes declarados no acreditan aceptación.</p>}
  </section>;
}
