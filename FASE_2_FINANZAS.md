# Fase 2: finanzas USD/VES

Continuidad de la fase 1, integrada mediante PR #495. El bloque de fase 2
se revisa en PR #496. El cierre registra la revisión probada, CI completo,
artefactos, publicación previa y merge real; las declaraciones locales no
certifican aceptación humana.

## Alcance técnico

- Recuperación de cuatro tipos: declaración y revisión de cobro, solicitud
  de devolución y evento de devolución. Se conserva por cuenta, orden y pestaña
  una referencia mínima: identificadores, tipo y revisión/acción esperada.
  No contiene importes, notas, referencias bancarias ni el cuerpo para reenviar.
- El GET /api/v1/financial-requests/orders/{order_id}/{kind}/{request_key}
  busca una referencia inmutable de la cuenta original y orden exactas.
  Reutiliza índices únicos existentes y una consulta de búsqueda, sin mutaciones ni migraciones.
  El operador conserva el alcance de sus propios cobros. Referencias y ausencias sin caché.
- La interfaz consulta primero esa referencia y después el comprobante vigente
  mediante otro GET. Son lecturas independientes: el comprobante puede incluir
  decisiones posteriores. La acción/revisión localizada de devolución sigue
  siendo la original aunque el estado haya evolucionado.
- Una respuesta 404 no prueba que un envío haya fallado. El aviso se conserva.
  Puede consultarse por separado el estado actual y revisar con el responsable
  antes de retirar solo el aviso local. Los listados recientes pueden ser parciales.
- Retirar el aviso exige una lectura vigente y confirmación central, compara
  exactamente los bytes guardados y no cancela solicitudes iniciadas, no acredita
  rechazo ni verifica dinero. No constituye un bloqueo entre dispositivos.
- En la misma pantalla se conserva el reintento explícito del mismo cuerpo y
  clave cuando siguen disponibles en memoria. La recuperación tras recarga
  nunca reconstruye ese cuerpo ni repite una escritura.
- Se comprueban cuenta, rol, perfil activo, revisión de sesión y credenciales
  antes de enviar y después de esperar. Una denegación retira los datos privados;
  un error transitorio posterior no restablece acceso sin lectura autorizada.
- El libro agrupa todos los movimientos del snapshot por caja/cuenta, medio y
  moneda. Suma importes originales con enteros exactos, sin promediar tasas ni
  reconvertir al BCV actual. Conserva netos negativos y monedas separadas.
- Búsqueda y páginas del resumen son locales. Su CSV incluye todos los grupos
  del rango confirmado; el CSV original conserva todos los movimientos.
  Ambos corresponden al mismo snapshot. Ninguno acredita saldo bancario o utilidad.
  El exportador conserva los negativos como texto literal protegido con apóstrofo;
  el ensayo contrasta exactamente esa representación, sin convertir a flotantes.
- Las alertas del libro y de recuperación se presentan en modales centrales.
  Los mensajes informativos se muestran abajo a la derecha. Se conservan los
  estilos financieros esmeralda/violeta y controles verticales/horizontales.
- Aceptación local ofrece Trabajar fase 2: cinco casos de la misma ronda.
  Cambiar de fase no borra resultados; los informes mantienen los quince casos.

## Matriz para aceptación administrativa

| Caso | Comprobación | Revisión humana |
|---|---|---|
| fin.bcv | Fecha de Caracas, referencia verificada y cotización con tasa conservada; cotizar no registra cobro | Pendiente |
| fin.cash | Efectivo USD/VES, importes exactos, revisión independiente, respuesta perdida y recuperación | Pendiente |
| fin.mobile | Transferencia/pago móvil VES, alias y referencia, duplicados y prohibición de autoverificación | Pendiente |
| fin.refund | Solicitud, autorización, salida y verificación separadas; moneda/tasa originales, parcial y ejecución observada | Pendiente |
| fin.reconcile | Libro completo, grupos/CSV del mismo snapshot, clientes separados de bonos y retiros | Pendiente |

## Procedimiento por responsables

1. Instalar la revisión integrada en una instalación controlada. Abrir
   /manager/admin/acceptance con Gerente o Superadmin e indicar SHA Git completo,
   equipo y navegador realmente utilizados.
2. Iniciar ronda y seleccionar Trabajar fase 2. Usar perfiles de navegador
   separados para declarar y revisar; no compartir credenciales.
3. Probar los cinco casos con órdenes y cuentas de prueba autorizadas.
   Base USD; VES utiliza BCV de la cotización conservada. Efectivo USD/VES,
   transferencia y pago móvil se verifican manualmente.
4. La devolución conserva moneda y tasa del cobro original, incluido redondeo
   acumulado en parciales. No confundir autorización con salida ejecutada ni
   declaración de ejecución con verificación independiente.
5. Comprobar libro por fechas de Caracas, caja/cuenta, medio y moneda; comparar
   CSV de detalle y resumen. Una búsqueda local no restringe el CSV del resumen.
6. Declarar resultado real y nota breve de fallos/bloqueos, sin datos privados.
   Descargar la ronda completa y el recorrido compartible para revisión.
7. Contrastar revisión, dispositivos y evidencia con administración.
   Cinco conformes declarados no cierran finance.acceptance.

La conciliación bancaria automática y proveedores externos requieren habilitación
y credenciales reales. Esta fase no las configura ni afirma confirmaciones bancarias.

La regresión preserva el reintento idempotente previamente probado y añade
consultas de copias retenidas reales tras recarga para los cuatro tipos.
Esas copias contienen solo la referencia capturada antes del acuse; el ensayo
no reconstruye cuerpos. Se comparan seis tablas de negocio/auditoría durante
la recuperación y se conservan los controles originales de libros de repartidores.
La guía se verifica con cuentas reales y datos originales protegidos.

Cloud no pudo utilizarse. No se escribió sobre el checkout local ni respaldos;
la evidencia automatizada procede de GitHub Actions. El cierre del PR registra
los resultados efectivos y la sincronización local que sigue pendiente.
