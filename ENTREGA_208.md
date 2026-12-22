# Entrega 208: recuperación manual de comprobantes de creación de órdenes

El formulario conserva su estructura y colores. Ahora muestra la clave de
creación que ya guardaba la pestaña, durante un envío pendiente o confirmado,
para que pueda conservarse antes de cerrarla. Tras confirmar, la clave aparece
después de las acciones para mantenerlas accesibles en móvil con las
notificaciones inferiores. No muestra un nonce antiguo como
si fuera una clave del servidor ni almacena nuevos borradores o credenciales.

La consulta independiente permite introducir una clave y leer su comprobante
con la cuenta original, sin crear ni reenviar órdenes y sin cerrar o sustituir
recordatorios. No consulta al abrir ni genera claves. Un 404 no demuestra que
una solicitud anterior haya fallado o terminado.

La clave escrita manualmente se normaliza a minúsculas sin cambiar su UUID,
y el campo evita las mayúsculas automáticas del teclado móvil.

La respuesta usa el validador existente de identidad, fecha, versión y precios
decimales exactos. Presenta subtotal, envío y total USD originales, revisión uno,
fecha en Caracas e identidad. No acredita cobro, precio vigente ni estado actual.
La navegación al estado actual es explícita y respeta la ruta del Operador o
de Gerencia. La acción anterior «Ver orden creada» también usa el detalle del
Operador; ya no lo envía a una pantalla reservada a Gerencia. No atribuye al comprobante cambios posteriores.

La consulta verifica rol, cuenta y credenciales al pulsar; reserva un solo GET,
retira datos privados al cambiar sesión y descarta respuestas tras cerrar,
desmontar o iniciar una consulta nueva. Los errores permanecen acotados dentro
del modal central. Los controles móviles quedan fuera del cuerpo desplazable.

Un nuevo escenario con API real recupera el comprobante de USD 0,50 después de
que el ensayo de precios existente cambie la orden a USD 0,70. Comprueba lectura
privada del propietario a 320/390 px, denegación a otra cuenta, conservación del
recordatorio y hashes de todas las tablas protegidas sin escrituras de negocio.
Se conservan los 30 recorridos anteriores y se añade el trigésimo primero.

Backend, API, permisos del servidor, SDK, migraciones, dependencia y protocolos
de creación permanecen intactos. No hay respaldo automático, reenvío, firma
digital ni cambio de importes. La clave debe conservarse manualmente si se
cierra la pestaña; el comprobante se verifica en línea con su cuenta original.

La integración exige cerrar primero CI y publicación de la 207, main
`d93215016510b0a55485d52ea7a78d9af7bd9434`, ejecución 50935576804, y aprobar el CI
completo de esta fuente. La rama se prepara aislada mientras termina aquella
ejecución. No se declara cerrada una publicación pendiente.
