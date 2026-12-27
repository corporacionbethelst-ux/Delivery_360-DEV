"use client";

import { useRef, useState } from 'react';
import reads from '@/data/capacity-reference.json';
import mixed from '@/data/business-worker-reference.json';
import { capacityPlan } from '@/lib/capacity-plan';
import { toast } from '@/lib/feedback';
import { operationStyles as styles } from '@/components/operations/OperationsUI';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';

export function CapacityReference() {
  const [open, setOpen] = useState(false), [error, setError] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const download = () => {
    let url: string | undefined;
    try {
      url = URL.createObjectURL(new Blob([capacityPlan()], { type: 'text/markdown;charset=utf-8' }));
      const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'delivery360-plan-capacidad-v1.md';
      document.body.appendChild(anchor);
      try { anchor.click(); } finally { anchor.remove(); }
      toast.info('Plan de capacidad preparado. Comprueba la descarga; no contiene resultados ni cambia el avance.');
    } catch { setOpen(false); setError(true); }
    finally { if (url) { const captured = url; window.setTimeout(() => URL.revokeObjectURL(captured), 1000); } }
  };
  return <><Dialog open={open} onOpenChange={setOpen}>
    <aside aria-label="Referencia de capacidad" className="rounded-xl border border-indigo-200 bg-gradient-to-br from-indigo-50 via-blue-50 to-cyan-50 p-4 text-sm">
      <h3 className="font-semibold text-indigo-950">Referencia para la prueba de capacidad</h3>
      <dl className="mt-3 grid gap-3 sm:grid-cols-3">
        <div className="min-w-0 rounded-lg border border-white bg-white/80 p-3"><dt className="text-slate-600">Sesiones de prueba</dt><dd className="mt-1 text-lg font-bold text-blue-800">{mixed.riders} repartidores</dd></div>
        <div className="min-w-0 rounded-lg border border-white bg-white/80 p-3"><dt className="text-slate-600">Respuesta acordada</dt><dd className="mt-1 text-lg font-bold text-indigo-800">p95 ≤ {mixed.maximum_p95_ms / 1000} segundo</dd></div>
        <div className="min-w-0 rounded-lg border border-white bg-white/80 p-3"><dt className="text-slate-600">Duración acordada</dt><dd className="mt-1 text-lg font-bold text-cyan-800">{mixed.minimum_duration_seconds / 60} minutos</dd></div>
      </dl>
      <section aria-label="Carga combinada acordada" className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/80 p-3">
        <h4 className="font-semibold text-emerald-950">Órdenes y SLA junto a los repartidores</h4>
        <dl className="mt-2 grid gap-3 sm:grid-cols-2">
          <div><dt className="text-emerald-900">Ciclo operativo</dt><dd className="font-bold text-emerald-950">{mixed.order_cycles} órdenes · 1 por minuto</dd></div>
          <div><dt className="text-emerald-900">Trabajo en segundo plano</dt><dd className="font-bold text-emerald-950">{mixed.order_cycles * mixed.sla_tasks_per_cycle} tareas SLA · {mixed.worker_concurrency} worker real</dd></div>
        </dl>
        <p className="mt-2 leading-relaxed text-slate-700">Crear, asignar, recoger, iniciar, completar con OTP y consultar el cierre. Cada orden recibe una evaluación SLA y una repetición sin duplicar alertas. El laboratorio declara una antigüedad SLA sintética.</p>
      </section>
      <p className="mt-3 leading-relaxed text-slate-700">Se mide ubicación GPS, perfil, órdenes propias y renovación de sesiones. El 95% se calcula por tipo de consulta usando todas las rondas; también se informa la peor ráfaga y se conservan las muestras iniciales.</p>
      <p className="mt-2 leading-relaxed text-slate-700">La referencia independiente de lecturas conserva {reads.riders} repartidores durante {reads.minimum_duration_seconds / 60} minutos; esa referencia no incluye órdenes completas ni worker SLA. Identifica cuál perfil se ejecutó.</p>
      <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-950">Una medición válida puede incumplir el segundo acordado: conserva la incidencia y revisa el resultado. La capacidad productiva requiere repetir la carga combinada en el servidor definitivo; este plan no cambia los criterios verificados.</p>
      <DialogTrigger asChild><button ref={trigger} type="button" className={styles.button + ' mt-3 max-w-full whitespace-normal'}>Preparar prueba de capacidad</button></DialogTrigger>
    </aside>
      <DialogContent className="max-h-[85vh] overflow-y-auto">
        <DialogHeader><DialogTitle>Plan de capacidad acordado</DialogTitle><DialogDescription>Comparte la planificación con los responsables. La descarga no inicia un ensayo ni acredita resultados.</DialogDescription></DialogHeader>
        <ol className="list-decimal space-y-3 pl-5 text-sm leading-relaxed text-slate-700">
          <li>Operación prepara {mixed.riders} cuentas dedicadas y {mixed.order_cycles} órdenes de prueba durante {mixed.minimum_duration_seconds / 60} minutos.</li>
          <li>Administración e infraestructura comprueban el respaldo, la conservación de datos y las {mixed.order_cycles * mixed.sla_tasks_per_cycle} tareas SLA, sin desactivar controles de OTP o bonos.</li>
          <li>Infraestructura identifica el servidor definitivo y repite la carga combinada con monitoreo, alertas y margen de capacidad. Esa validación sigue pendiente.</li>
        </ol>
        <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">El archivo contiene solo el plan: no incluye cuentas, observaciones de esta ronda ni mediciones. No acredita aceptación ni capacidad productiva.</p>
        <DialogFooter><button type="button" className={styles.button} onClick={() => setOpen(false)}>Cerrar plan</button><button type="button" className={styles.primaryButton} onClick={download}>Descargar plan de capacidad</button></DialogFooter>
      </DialogContent>
    </Dialog>
    <Dialog open={error} onOpenChange={setError}>
      <DialogContent onCloseAutoFocus={event => { event.preventDefault(); trigger.current?.focus(); }}><DialogHeader><DialogTitle>No se pudo descargar el plan</DialogTitle><DialogDescription>El navegador no pudo preparar el archivo. Vuelve a intentarlo; los resultados de la ronda se conservan.</DialogDescription></DialogHeader><DialogFooter><button type="button" className={styles.primaryButton} onClick={() => setError(false)}>Entendido</button></DialogFooter></DialogContent>
    </Dialog>
  </>;
}
