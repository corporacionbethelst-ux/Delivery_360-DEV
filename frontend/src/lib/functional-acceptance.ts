import { catalog, type CaseResult } from '@/lib/local-acceptance';

export const FUNCTIONAL_STEPS = [
  { id: 'fin.bcv', title: 'Referencia vigente', track: 'Preparación', detail: 'Revisa la referencia BCV verificada y la cotización de la orden. La base es USD; una cotización no acredita un cobro.' },
  { id: 'op.create', title: 'Orden A: registrar', track: 'Entrega', detail: 'Crea una orden de prueba y conserva su referencia en la aplicación. Revisa artículos, envío y total antes de confirmar; no dupliques el envío.' },
  { id: 'op.assign', title: 'Orden A: asignar', track: 'Entrega', detail: 'Continúa con la misma orden A. Usa un repartidor habilitado y vehículo disponible; comprueba el detalle y las identidades.' },
  { id: 'op.deliver', title: 'Orden A: entregar', track: 'Entrega', detail: 'Usa un perfil separado de repartidor. Prueba un OTP incorrecto y el autorizado por el destinatario de prueba. En Órdenes existe «Enviar OTP por correo» si el canal está configurado. Si el código autorizado no está disponible, registra Bloqueado; no omitas la protección ni copies el OTP al informe.' },
  { id: 'fin.cash', title: 'Abonos en efectivo', track: 'Cobros', detail: 'Prueba USD y VES con abonos parciales o con órdenes distintas. No excedas el total; conserva la moneda y la tasa de cada cobro. Pendiente de verificar no significa dinero acreditado.' },
  { id: 'fin.mobile', title: 'Transferencia o pago móvil', track: 'Cobros', detail: 'Usa una referencia de prueba y otro responsable para verificar cuando corresponda. No te autoverifiques ni supongas confirmación bancaria automática. No copies cuentas, teléfonos ni referencias bancarias al informe.' },
  { id: 'fin.refund', title: 'Orden B: devolver', track: 'Devolución', detail: 'Usa otra orden B cancelada o fallida con un cobro verificado. No conviertas la orden A entregada en un caso de devolución. Solicita, autoriza, declara ejecución y verifica con las cuentas habilitadas; conserva la moneda y tasa originales.' },
  { id: 'fin.reconcile', title: 'Comparar cierres', track: 'Conciliación', detail: 'Compara el mismo snapshot del libro y sus CSV. Separa USD/VES, pendientes y verificados, cobros y devoluciones. El saldo del repartidor no es el cobro del cliente ni la utilidad.' },
] as const;

export function functionalAcceptance(rows: readonly CaseResult[]) {
  const steps = FUNCTIONAL_STEPS.map(step => {
    const item = catalog.cases.find(c => c.id === step.id);
    if (!item) throw new Error('El recorrido funcional no coincide con el catálogo.');
    return { ...step, caseTitle: item.title, status: rows.find(r => r.id === step.id)?.status ?? 'not_run' };
  });
  return { steps, passed: steps.filter(s => s.status === 'passed').length,
    next: steps.find(s => s.status !== 'passed')?.id ?? null, total: steps.length,
    completeRoundTotal: catalog.cases.length };
}
