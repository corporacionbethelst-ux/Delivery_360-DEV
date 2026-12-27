import { catalog, makeReport, type CaseResult, type RoundContext } from '@/lib/local-acceptance';

const labels = { not_run: 'Sin ejecutar', passed: 'Conforme declarado', failed: 'Falló', blocked: 'Bloqueado' };
const plain = (value: string) => value.replace(/[\\`*_{}[\]<>#|!]/g, '\\$&').replace(/[\r\n]+/g, ' ');

/** A portable plan for all 15 cases; private notes and account IDs stay in JSON. */
export function acceptanceHandoff(context: RoundContext, results: CaseResult[], exportedAt?: string): string {
  const report = makeReport(context, results, exportedAt);
  const lines = ['# Recorrido conjunto de aceptación', '',
    'Declaración del probador pendiente de revisión responsable. Este documento no aprueba producción.', '',
    `Revisión declarada: ${context.revision}`,
    `Rol: ${context.operator_role}. Exportado: ${report.exported_at}.`, '',
    `Cobertura: ${report.counts.passed}/15 conformes declarados; ${report.counts.failed} fallos; ${report.counts.blocked} bloqueos; ${report.counts.not_run} sin ejecutar.`, '',
    'Usa cuentas y datos de prueba. Prueba cada dispositivo y navegador habitual en una ronda distinta. Conserva el JSON privado para revisar incidencias; aquí se omiten observaciones, cuentas y datos del equipo.', '',
    'Para el cierre conjunto deben revisar sus resultados los responsables de operación, interfaz y administración. Un fallo o bloqueo debe resolverse y probarse de nuevo antes de aprobar.', ''];
  for (const criterion of catalog.pending.filter(p => catalog.cases.some(c => c.criterion === p.id))) {
    lines.push(`## ${plain(criterion.title)}`, '', `Responsable: ${plain(criterion.owner)}`, '');
    for (const item of catalog.cases.filter(c => c.criterion === criterion.id)) {
      const status = results.find(r => r.id === item.id)!.status;
      lines.push(`### ${item.id}: ${plain(item.title)}`, '', `Estado declarado: ${labels[status]}.`,
        `Página: ${item.route}`, '', `Acción: ${plain(item.action)}`, '', `Resultado esperado: ${plain(item.expected)}`, '');
    }
    lines.push(`Evidencia que revisará el responsable: ${plain(criterion.required_evidence)}`, '');
  }
  lines.push('## Conservar evidencia', '',
    'Descarga el informe JSON de cada ronda y revísalos juntos en /manager/admin/review. Conserva los archivos originales. El recorrido y los informes mantienen la aceptación humana pendiente.', '');
  return lines.join('\n');
}
