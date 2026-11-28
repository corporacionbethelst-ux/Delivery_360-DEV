# Delivery360 — entrega 135

## Turnos: programación, consulta y asistencia verificables

El botón «Nuevo turno» llevaba a `/operator/shifts/new`, una página inexistente
que el enrutador interpretaba como el identificador `new`. El catálogo ocultaba
los fallos de carga y podía mostrarlos como una lista vacía. El detalle aceptaba
respuestas sin comprobar su identidad, retenía consultas de sesiones anteriores
y ofrecía cancelar un turno activo, operación que las reglas del servidor rechazan.

La entrega completa la ruta de programación y renueva catálogo y detalle con un
controlador compartido, servicios de lectura/escritura verificados y separación
entre horario informado y asistencia. Conserva los endpoints y reglas existentes;
no introduce cambios de backend, dependencias ni migraciones.

## Programación sin reenvíos automáticos

El formulario carga el catálogo real de repartidores, exige inicio y fin y admite
notas opcionales de hasta 500 caracteres. Ambas horas se interpretan explícitamente
en Venezuela (UTC−04:00), independientemente de la zona horaria del dispositivo.
Valida fechas reales y duración positiva de hasta 24 horas, incluidas jornadas que
cruzan medianoche. Envía UTC explícito y presenta una revisión central antes del
POST. La zona posterior procede del perfil: no ofrece editar un campo que el
endpoint de creación ignora.

La API actual no ofrece idempotencia para crear turnos. La interfaz no inventa
una clave de servidor ni promete creación exactamente una vez. Antes de enviar,
conserva un recordatorio por cuenta en el almacenamiento de sesión de la pestaña,
con identificador local, repartidor y horario; no guarda notas ni credenciales.
Si no puede conservarlo, no envía el POST. Si queda un resultado sin confirmar,
el formulario bloquea otra creación, también después de recargar. No reenvía al
montar la página ni ante un error HTTP.

La revisión consulta hasta 50 turnos del repartidor y ofrece coincidencias por
horario. Una coincidencia no acredita que ese envío la creara; la ausencia no
prueba que no se completara, incluyendo cambios posteriores del turno. El usuario
puede revisar el catálogo y cerrar explícitamente su recordatorio. Esa decisión
no cancela ni elimina un turno. El recordatorio no es una autorización ni una
restricción distribuida: otras pestañas/dispositivos o una nueva sesión pueden
programar turnos independientemente. La idempotencia duradera de creación queda
pendiente si el negocio exige ese alcance. Una respuesta correcta debe coincidir
con repartidor, horario, notas y estado planificado antes de mostrarse confirmada.

## Consulta y cambios de estado

El catálogo consulta páginas reales de 50 registros, permite filtrar por los cinco
estados aceptados y buscar dentro de la página visible. Explica el alcance y no
presenta la página como un total global. Rechaza páginas duplicadas, sobredimensionadas,
fuera del filtro o con DTO inválidos. Un fallo transitorio conserva la lectura;
una denegación de acceso oculta los datos hasta una consulta autorizada. Los fallos
iniciales se distinguen de una consulta vacía.

Las pantallas se montan solo para Operador, Gerente y Superadmin activos y
verificados. Credenciales, revisión de sesión, usuario, rol y recurso delimitan
el estado. Las consultas tardías no se publican en otra identidad o página; las
acciones retenidas comprueban también cambios directos de credenciales. Una
actualización de metadatos de la misma cuenta conserva el formulario.

El detalle consulta de nuevo antes de ejecutar una confirmación y detiene el envío
si cambió el estado observado. Las transiciones siguen bajo los bloqueos y reglas
del servidor; esta lectura previa no sustituye un control CAS ni garantiza que
no ocurra otra transición después. Un turno activo ofrece finalizar; los estados
planificado/incompleto ofrecen iniciar o cancelar. No ofrece cancelación activa.
Las respuestas se vinculan al mismo turno, repartidor y horario, y los inicios y
cierres comprueban marcas de asistencia válidas. Tras un resultado incierto, las
acciones quedan bloqueadas hasta consultar por GET; no se repite PATCH automáticamente
ni se atribuye un estado recuperado a la operación anterior.

Se muestran inicio programado, fin informado, entrada y salida por separado.
El endpoint puede devolver el fin programado o la salida registrada en `end_time`;
la pantalla lo explica. La ausencia se presenta como no informada y no como «en
curso». No muestra `total_earnings` Float como dólares ni deduce pagos, ganancias,
ubicación o presencia física a partir de estas acciones administrativas.

## Presentación y validación

Encabezados violeta/índigo/celeste, tarjetas adaptables, identificadores que se
ajustan al ancho, estados legibles y revisión/errores en modal central. Los
resultados informativos usan los avisos inferiores derechos existentes.

Pruebas de DTO, calendario, duración, permisos, paginación, concurrencia de lecturas,
identidad, almacenamiento de recuperación y acuses perdidos. Chromium usa las
pantallas de producción con API sintética y zona del dispositivo Tokio, y verifica
controles sin obstrucción en 320/390px, revisión central y ausencia de reenvíos.

CI añade un recorrido con autenticación/API/PostgreSQL reales como Operador:
crea un único turno, pierde su acuse, recarga y revisa por GET; pierde el acuse de
inicio y recupera sin duplicar asistencia; finaliza y cancela otro turno planificado
desechable. Solo permite un POST y tres PATCH sobre esas filas. Retira fixtures y
compara 24 tablas originales, incluidos turnos, asistencia, repartidores, preferencias
e historial de avisos. Conserva los demás controles, benchmark y restauración.

Continúan pendientes aceptación del usuario, todos los recorridos/dispositivos,
idempotencia distribuida de creación si se requiere, carga representativa,
proveedores externos e infraestructura/RPO-RTO. No hay despliegue de aplicación.
