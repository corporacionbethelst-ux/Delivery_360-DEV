# Entrega 144 — creación de órdenes con revisión y resultado incierto

El formulario `/manager/operations/orders/new` conserva sus campos, artículos,
resumen de precios y estructura colorida. Antes de crear, muestra un modal con
cliente, recogida, destino, contacto, artículos y total exacto en USD. Cancelar
vuelve al formulario sin solicitudes de creación. Gerente, Superadmin y Operador
conservan el acceso operativo existente; los demás roles no montan el formulario.

La confirmación bloquea inmediatamente el doble clic, conserva la propuesta y
deshabilita sus campos durante el envío. El servicio sigue comprobando identificador,
precio versionado, revisión inicial y artículos de la respuesta. Un éxito válido
muestra ID y precio registrados, con aviso abajo a la derecha. Abrir la orden o
preparar una nueva es explícito; se retira la redirección diferida que podía actuar
sobre una pantalla abandonada. Los errores y confirmaciones aparecen centrados.

## Recordatorio local y revisión

Antes del POST se escribe y comprueba un recordatorio en `sessionStorage`, ligado
a la cuenta y a la pestaña. Contiene únicamente versión, ID de cuenta y un nonce
local; no almacena datos del pedido, precios, direcciones, nombres ni credenciales.
Si no puede conservarse, el formulario no solicita crear la orden. Una escritura
anterior o un recordatorio no verificable bloquea otro envío. Su cierre compara
el valor original para impedir retirar un recordatorio que haya cambiado.

Un fallo de red, 408, 5xx o una respuesta de éxito cuyo contenido no se puede
validar deja el resultado incierto: la orden puede haberse creado. Se conserva el
recordatorio al recargar y no se reenvía automáticamente. La revisión del catálogo
es una ayuda manual; no prueba la autoría ni el resultado de esa solicitud.

Las respuestas explícitas 400/401/403/409/422/429 de esta API rechazan la operación
antes del commit y permiten corregirla mientras la sesión siga vigente. Si la
sesión cambia o la pantalla se desmonta, una respuesta tardía no muestra éxito,
no navega y no retira el recordatorio del titular anterior. Los detalles internos
del servidor y del transporte dejan de mostrarse o registrarse desde la creación.

Cerrar un recordatorio exige revisión explícita y confirmación de sus límites;
retira solo el marcador local y vacía el formulario. No cancela una orden, no
acredita que la solicitud haya fallado y no ejecuta otra creación. Un rechazo
explícito conserva los campos para corregirlos. Una creación confirmada permite
preparar un formulario nuevo sin reenviar el anterior.

## Alcance y validación

Este mecanismo protege el flujo de esta pestaña. El nonce no se envía al servidor
y no es una clave de idempotencia ni un comprobante de creación. No garantiza una
única creación entre pestañas, navegadores o clientes distintos, ni recupera por
sí solo una respuesta perdida después del commit. Cerrar la pestaña puede perder
el recordatorio según el navegador. La recuperación automática necesita después
un comprobante del servidor ligado a actor, clave y huella de la solicitud, con
transacción, permisos y pruebas concurrentes. No se añade ese contrato aquí.

Las pruebas cubren confirmación y cancelación, precios exactos, bloqueo inmediato,
rechazos y resultados ambiguos, recarga, almacenamiento inaccesible o modificado,
respuestas tardías, cambio de cuenta y permisos. Chromium comprueba modales en
320/390 px, tres POST explícitamente simulados y ausencia de reenvíos. El recorrido
con PostgreSQL real confirma la creación desde el modal, el precio almacenado,
la apertura explícita del detalle y la edición por revisión anterior.

Sin cambios de backend, modelos, migraciones, API, dependencias, finanzas u OTP.
Se conserva la validación completa y la restauración aislada antes de integrar
la entrega. Las pruebas locales y de CI no sustituyen aceptación del usuario,
capacidad representativa, infraestructura o homologación de proveedores.
