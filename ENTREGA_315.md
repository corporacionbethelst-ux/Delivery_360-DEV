# Entrega 315: edición de órdenes con confirmación y revisión explícita

La edición de una orden ahora exige confirmar el borrador antes del PATCH. Una
respuesta perdida, denegada o contradictoria no se presenta como éxito y deja
bloqueados los nuevos guardados. El precio conserva el cálculo decimal exacto,
la revisión esperada y las restricciones por cobros de la API existente.

## Alcance

- La página se limita a SUPERADMIN, GERENTE y OPERADOR, igual que el endpoint.
  Su estado privado se reinicia al cambiar la cuenta, el rol, las credenciales
  o la ruta. Las respuestas tardías no pueden navegar, avisar éxito ni modificar
  el borrador de otra sesión. Un 401/403 retira los campos privados visibles.
- La primera lectura fallida muestra una orden por confirmar. No se reconstruye
  una orden editable con datos vacíos ni con metadatos del usuario almacenado.
- La confirmación central permite volver al borrador antes de enviar. Un cierre
  del modal no cancela una petición que ya se haya iniciado. Un bloqueo síncrono
  impide que dos pulsaciones de confirmación inicien dos escrituras locales.
- Antes del PATCH se comprueba un recordatorio mínimo en sessionStorage, separado
  por cuenta y orden. Solo almacena `{ "version": 1 }`: no contiene direcciones,
  productos, precios, tokens ni el cuerpo de la operación. Si no puede conservarse,
  no se inicia el PATCH. Si el resultado es incierto, persiste al recargar la
  pestaña y bloquea nuevos guardados; nunca provoca reenvíos automáticos.
- El comprobante debe coincidir con la identidad de la orden, los campos de
  dirección, contacto y prioridad enviados, los nombres de productos y las
  comprobaciones compartidas de cantidades, subtotales, total y revisión exacta.
  Un HTTP 200 por sí solo no acredita esos campos. Los errores de actualización
  compartidos ya no se imprimen con el objeto privado de la API en consola.
- Una consulta GET posterior se presenta separada del borrador. Consultar no lo
  reemplaza. Una consulta fallida invalida la versión revisable y bloquea el
  guardado. Solo la adopción explícita descarta el borrador, carga la versión
  consultada y, si existe, retira el recordatorio de esta pestaña. La eliminación
  del aviso también se verifica; si falla, el guardado continúa bloqueado.
- Un conflicto 412 conserva el borrador y solicita revisar el precio. No se
  reintenta el PATCH ni se cambia silenciosamente la revisión esperada.
- Los precios protegidos por cobros se mantienen: el PATCH solo envía metadatos,
  sin artículos, moneda, importes ni revisión de precio. Los campos opcionales
  que se confirman vacíos se envían vacíos explícitamente. El cliente permanece
  de solo lectura. Las órdenes fuera de PENDIENTE/ASIGNADO, la moneda no admitida
  y los datos históricos sin precio exacto conservan sus restricciones.
- Se conserva la estructura visual del formulario con una sección de revisión
  en azul/índigo, etiquetas accesibles, controles de icono identificados y modales
  centrales adaptados a pantallas estrechas. El éxito usa el sistema de avisos
  existente en la esquina inferior derecha.

## Límites del recordatorio

Es un aviso local de cuenta/orden/pestaña, no una cola, un recibo del servidor,
una clave de idempotencia o un mecanismo de exclusión entre dispositivos. Una
nueva pestaña o la pérdida del almacenamiento no proporcionan esa protección.
Consultar o retirar el aviso no cancela una escritura anterior, no demuestra
que fallara y no atribuye la versión leída a la operación incierta. El borrador
privado no se guarda en disco: una recarga pierde sus cambios no confirmados.

La API conserva sus propias autorizaciones, bloqueos y revisión de precios.
Esta entrega no introduce una revisión concurrente para metadatos ni promete
que otros operadores no puedan modificar la orden entre GET y PATCH.

## Verificación y conservación

Antes del desarrollo se verificaron la fuente, el CI y la publicación de la 314:
PR #488, fuente `2370c6c5e3a7746576d693c5cfab5a1f906c87ab`, main
`bcebe248eb4b3c633dc20c125cc8007ba3b42451`, CI `52427856739` aprobado y
publicación `52509513307` con 19/19 trabajos aprobados. Los digests de ambas
imágenes coinciden con los logs de los builders; los inventarios publicados
AMD64/ARM64 contienen los 73 paquetes de la versión fijada. Los ZIP se comprobaron
contra sus SHA256 de metadatos antes de revisar su contenido.

Las pruebas nuevas utilizan la página de producción y una API sintética,
permiten solo tres PATCH predeterminados y cubren confirmación, pérdida de
respuesta, recarga, GET fallido, adopción explícita, conflicto 412 y guardado de
metadatos con precio bloqueado. El escenario nativo de cobros confirma también el guardado de direcciones con
precio protegido, conservando sus mismos PATCH y comprobaciones financieras.
El escenario nativo de precios conserva sus
escrituras y comprobaciones SQL originales; incorpora la confirmación y verifica
que el 412 deje el borrador visible y el guardado bloqueado. El runner sintético
se ejecuta desde el runner de detalle de órdenes ya presente en CI, propagando
cualquier fallo sin cambiar presupuestos ni omitir escenarios.

El cierre del PR registra las cantidades efectivamente aprobadas, el source y
árbol probados, los artefactos independientes, la integración normal en main,
el respaldo de código y el estado separado de publicación de las nuevas imágenes.
No se modifica la infraestructura productiva ni los contenedores locales.
