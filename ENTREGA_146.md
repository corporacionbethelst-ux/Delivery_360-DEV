# Entrega 146 — recuperar la creación desde el formulario

El formulario de órdenes consume el protocolo de comprobantes incorporado en la
entrega145. Antes de enviar guarda y verifica una clave de solicitud, ligada a la
cuenta y esta pestaña, sin contactos, direcciones, importes ni credenciales en el
recordatorio. La confirmación conserva la propuesta con precios USD exactos.

## Creación y recuperación

La creación usa POST /orders/creation-requests/{UUID}; la recuperación usa GET de
esa ruta y nunca vuelve a enviar la propuesta. El servicio valida versión,
cuenta, clave, identidad de orden, fecha UTC real, revisión original uno, moneda
USD y suma decimal exacta. No confunde el comprobante con la orden actual.

Una respuesta perdida, inválida o rechazada conserva la clave y bloquea otra
creación. También se conserva ante GET404/401/403/409/5xx o fallo de red: una
lectura sin comprobante no demuestra que la transacción haya fallado. La consulta
es una acción explícita. No existen reenvíos automáticos ni navegación con timer.
El bloqueo inmediato evita dobles eventos de submit; una respuesta tardía no
puede confirmar otra cuenta, sesión o un recordatorio local reemplazado. También
se bloquean acciones conservadas de una pantalla retirada: no pueden enviar,
consultar ni cerrar el recordatorio usando credenciales posteriores.

El éxito muestra ID e importes originales y permite abrir el detalle vigente.
Los campos anteriores se ocultan para no presentarlos como datos actuales.
La clave se conserva incluso después del éxito, hasta Preparar otra orden o un
cierre explícito: una recarga permite consultar el comprobante. Preparar otra
orden verifica y retira exactamente ese recordatorio y abre un formulario vacío.
El cierre manual de un resultado incierto mantiene checkbox y modal centrado;
solo retira el aviso local, sin cancelar, borrar ni crear una orden.

## Compatibilidad y presentación

El formato local2 comparte el espacio del recordatorio1 para impedir que se
sobrescriban dos envíos. Los recordatorios antiguos siguen en revisión manual:
su nonce nunca se envió al protocolo y no se consulta como una clave registrada.
Los formatos corruptos bloquean; un fallo de almacenamiento impide el POST.
Se mantienen Gerente, Superadmin y Operador, modales centrados, avisos abajo a la
derecha y estructura/color del formulario. A320px las acciones del catálogo se
ordenan en una columna para conservar etiquetas completas; desde360px vuelven
a dos columnas. Durante GET se indica que se consulta sin reenviar.

## Verificación y restauración

Las pruebas de interfaz cubren confirmación, cancelación, doble envío, recarga,
GET ausente o contradictorio, sesión/cuenta, marcador cambiado, formato antiguo,
precios y preparación explícita de otra orden. El navegador de producción usa
API expresamente simulada; distingue sus tres POST y sus consultas GET.

El recorrido con PostgreSQL hace un POST real, recibe su201 dentro del transporte
de prueba y pierde deliberadamente esa respuesta antes de entregarla al navegador.
Después recarga y recupera por GET el comprobante idéntico, comprobando que hubo
un solo POST y una sola fila de comprobante. Conserva las verificaciones previas
de precio0,50, edición por revisión y rechazo412. Deja ese comprobante de laboratorio
para el respaldo aislado. Los lectores de catálogo, entregas y turnos protegen
además order_creation_receipts junto a las tablas originales.

La restauración conserva el hash de esa tabla y consulta el comprobante restaurado
por API, con la cuenta propietaria del laboratorio, sin POST de creación. Los
respaldos anteriores sin comprobantes conservan sus recorridos previos. Una
restauración con otras cuentas conserva sus filas por hash sin atribuirlas al
Superadmin; el ensayo CI exige comprobar el caso poblado de su cuenta de prueba.

Sin cambios de backend de aplicación, modelos, migraciones, dependencias, cobros,
BCV o entrega OTP. Se exige CI del commit exacto, artefactos por SHA256, capturas
y conservación del historial antes de integrar. Continúan pendientes aceptación
de usuario, capacidad representativa e integraciones/infraestructura externas;
esta entrega no despliega la aplicación ni certifica100% de producción.
