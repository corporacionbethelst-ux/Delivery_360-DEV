import { capacityPlan } from '@/lib/capacity-plan';
import mixed from '@/data/business-worker-reference.json';
import reads from '@/data/capacity-reference.json';

it('exports the approved mixed workload and distinguishes the independent read reference', () => {
  const before = JSON.stringify({ mixed, reads });
  const plan = capacityPlan();
  expect(plan).toContain(`${mixed.order_cycles} órdenes completas`);
  expect(plan).toContain(`${mixed.order_cycles * mixed.sla_tasks_per_cycle} tareas SLA`);
  expect(plan).toContain(`una cada ${mixed.order_cycle_interval_seconds} segundos`);
  expect(plan).toContain(`cierre previsto ${mixed.order_completion_offset_seconds} segundos`);
  expect(plan).toContain(mixed.id); expect(plan).toContain(reads.id);
  expect(plan).toContain('no sustituye la evidencia de carga combinada');
  expect(JSON.stringify({ mixed, reads })).toBe(before);
});

it('exports planning rather than a result or a shortcut to productive acceptance', () => {
  const plan = capacityPlan();
  expect(plan).toContain('No contiene mediciones'); expect(plan).toContain('Servidor definitivo: pendiente');
  expect(plan).toContain('antigüedad SLA sintética'); expect(plan).toContain('muestras iniciales');
  expect(plan).toContain('no cambia los criterios verificados'); expect(plan).toContain('resultado incierto impide aprobar');
  expect(plan).not.toContain('operator_id'); expect(plan).not.toContain('access_token'); expect(plan).not.toContain('Conforme declarado');
});
