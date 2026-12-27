import reads from '@/data/capacity-reference.json';
import mixed from '@/data/business-worker-reference.json';

/** A public plan only: no round, account, observation or measured result is accepted. */
export function capacityPlan(): string {
  return [
    '# Plan de capacidad acordado', '',
    'Planificación para revisión responsable. No contiene mediciones ni acredita aceptación o capacidad productiva.', '',
    '## Carga combinada', '',
    `Perfil: ${mixed.id}.`,
    `${mixed.riders} repartidores simultáneos durante ${mixed.minimum_duration_seconds / 60} minutos.`,
    `GPS cada ${mixed.gps_interval_seconds} segundos; perfil y órdenes propias en las mismas rondas.`,
    `${mixed.order_cycles} órdenes completas: una cada ${mixed.order_cycle_interval_seconds} segundos, con cierre previsto ${mixed.order_completion_offset_seconds} segundos después de abrir cada ciclo.`,
    `${mixed.order_cycles * mixed.sla_tasks_per_cycle} tareas SLA en un worker real con concurrencia ${mixed.worker_concurrency}: una evaluación y una repetición por orden, sin duplicar alertas.`,
    `Objetivo: p95 ≤ ${mixed.maximum_p95_ms} ms por GPS, perfil y órdenes propias sobre toda la ejecución.`,
    'Conservar las muestras iniciales, las renovaciones normales de sesión y la peor ráfaga. No seleccionar solo las rondas rápidas.', '',
    '## Laboratorio y conservación', '',
    'Responsables: operación, administración e infraestructura.',
    'Usar exclusivamente cuentas y datos de prueba en un laboratorio autorizado. Conservar una copia verificada y comprobar recuperación antes del ensayo prolongado.',
    'El laboratorio declara una antigüedad SLA sintética; las transiciones, el OTP y los bonos conservan sus controles. No trasladar esa simulación a órdenes reales.',
    'Comprobar propiedad de las órdenes, tareas persistidas, ausencia de duplicados y conservación de datos y documentos originales. Un resultado incierto impide aprobar.', '',
    '## Referencia de lecturas', '',
    `Perfil independiente: ${reads.id}. Comparte ${reads.riders} repartidores y ${reads.minimum_duration_seconds / 60} minutos, pero no incluye ciclos completos ni worker SLA.`,
    'Identificar cuál perfil se ejecutó; un informe de lecturas no sustituye la evidencia de carga combinada.', '',
    '## Servidor definitivo: pendiente', '',
    'Identificar revisión, servidor y ventana autorizada; disponer de cuentas dedicadas, respaldo y monitoreo.',
    'Repetir la misma carga combinada, medir recursos y margen de capacidad, comprobar alertas y recuperación.',
    'Conservar evidencia saneada y revisión responsable. No incluir contraseñas, tokens, OTP, cuentas bancarias ni datos de clientes.',
    'Este plan no ejecuta tareas, no modifica órdenes y no cambia los criterios verificados.', '',
  ].join('\n');
}
