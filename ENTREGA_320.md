# Entrega 320: continuidad verificable de cambios de entrega

El detalle del repartidor conservaba un bloqueo en memoria ante un resultado
incierto. Al recargar se perdía ese aviso, y las respuestas de recolección,
ruta y fallo no se verificaban con el mismo rigor que el cierre completado.

## Cambios

- Se reserva un recordatorio mínimo por cuenta/orden antes de enviar desde
  este detalle. Contiene versión, cuenta, orden, entrega, estado solicitado y
  nonce local. No contiene OTP, notas, direcciones, teléfonos ni credenciales.
  La reserva se comprueba por lectura y nunca sobrescribe un aviso anterior.
- Una respuesta perdida, contradictoria o no confirmada conserva el aviso
  después de recargar en la misma pestaña. Un fallo del almacenamiento bloquea
  nuevos envíos; si no se pudo reservar, no se inicia la petición.
- Los acuses de recolección, ruta, completado y fallo deben coincidir en
  Delivery.id, order_id y estado solicitado. La consulta posterior debe
  confirmar la misma entrega/estado para retirar automáticamente ese aviso.
  Un cambio de sesión o de bytes impide retirar una reserva ajena o posterior.
- Recuperación separada: GET explícito, revisión visible y modal de retiro
  local. El GET inicial, la recarga, una consulta fallida o una lectura posterior
  distinta no autorizan por sí solos el retiro. Se puede conservar el aviso.
  Incluso una entrega cambiada o ausente se describe como lectura actual,
  sin atribuir ese resultado a la solicitud anterior.
- Los avisos mal formados se conservan sin mostrar su contenido. Pueden
  revisarse y retirarse de forma explícita tras una consulta válida de la
  misma orden/cuenta. Se comparan sus bytes exactos antes de retirarlos.
- El reporte de fallo pasa a un diálogo compartido centrado, con foco
  controlado, desplazamiento móvil y estética roja/naranja. Se conservan
  causas y notas; cancelar las descarta. Confirmar queda ligado a la apertura,
  orden, entrega y sesión originales. El envío impide cancelar o repetirlo.
- Se preservan aliases terminales históricos en lectura, el OTP con ceros
  iniciales, fechas de Caracas, ruta registrada y consulta del bono conservado.
  El error de consulta incorpora reintento explícito.

## Validación

Se amplían los contratos de almacenamiento/identidad y el recorrido de
componentes del repartidor: pérdida de respuesta y recarga, retiro separado,
cambios de cuenta/ruta/credenciales, acuses contradictorios, almacenamiento
indisponible, bytes cambiados, lecturas fallidas/tardías y notas privadas.

El navegador de producción conserva el ensayo anterior de OTP y agrega
persistencia tras recarga, revisión/retención/retiro a 320/390 px, recolección
y ruta confirmadas, y reporte de fallo con doble clic y respuesta retenida.
La API es sintética de loopback; no se prueban pagos con datos de negocio.
El recorrido con API real conserva los rechazos de OTP vacío/incorrecto y sus
snapshots monetarios; comprueba GET y retiro separados y recarga tras un cierre
real con respuesta perdida, sin reenviar la petición. Los resultados efectivos
y SHA de CI se registrarán en el cierre del PR.

## Límites y conservación

El recordatorio es local a cuenta, orden y pestaña. No es idempotencia del
servidor, comprobante, cola de reenvío ni bloqueo entre pestañas/dispositivos.
Retirarlo no confirma rechazo, no modifica la entrega y no cancela una
petición en curso. Puede permitir preparar un envío nuevo y explícito; el
backend conserva la autorización, OTP, transiciones y concurrencia.

No se cambian backend, finanzas, cuotas, dependencias o umbrales de CI/carga.
La referencia sigue siendo 50 repartidores, 900 s, 15 órdenes y 30 tareas SLA
con worker, p95 global por endpoint ≤ 1000 ms; no certifica hardware productivo.

Antes de esta entrega se verificaron CI y publicación de la 319:
main 33e7b9e741a858dc789061b54a7f5075cd554026, PR #493,
CI 52662149131 y publicación 52678801241 con 19 trabajos aprobados,
digests e inventarios base AMD64/ARM64 de 73 paquetes.
El cotejo usa logs/metadatos, sin descarga/hash independiente de ZIP.

Cloud volvió a fallar al consultar capacidades del ejecutor. El checkout
local y sus respaldos no se modifican; no se afirman nuevas pruebas locales
ni sincronización. La integración requiere CI completo aprobado y merge
normal conservando el historial. Preparación productiva: 23/35 (66%);
doce criterios de aceptación humana, entorno definitivo y proveedores.
