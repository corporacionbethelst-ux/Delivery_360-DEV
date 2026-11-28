# Delivery360 — entrega 133

## Configuración de operador con efectos verificables

La página `/operator/settings` ofrecía interruptores de sonido, notificaciones de
escritorio, seguimiento cada cinco segundos y aceptación automática de turnos.
La búsqueda de sus claves y de sus consumidores comprobó que solo se leían y
guardaban en esa misma página; no controlaban los paneles operativos. Guardar podía
además solicitar permiso del navegador sin una entrega de avisos vinculada a esa opción.

La pantalla sustituye esos controles por preferencias reales de la cuenta y
accesos a la bandeja, mapa y turnos. El editor compartido de notificaciones usa la
API canónica y los mismos permisos, validación de DTO, escrituras parciales,
confirmación por consulta y recuperación GET sin repetir PUT de la entrega 131.
Permitir un canal no configura un proveedor ni acredita entrega externa.

Se monta únicamente para Operador, Gerente y Superadmin verificados. Su estado
queda ligado a generación de credenciales, revisión de sesión, usuario y rol. Una
actualización de metadatos conserva el borrador; una identidad distinta desmonta
el editor. La comprobación previa al envío también cubre cambios de almacenamiento
antes de que React los observe. Los demás roles no montan consultas privadas.

No lee, reinterpreta, migra ni elimina las claves antiguas `operator_preferences_*`.
No convierte sus valores en permisos reales de correo/SMS/PUSH. No solicita permiso
de notificaciones del navegador ni presenta una confirmación local como guardado
de cuenta. No cambia la actualización del mapa ni acepta turnos automáticamente.
Los enlaces llevan a los paneles existentes para realizar sus operaciones.

## Presentación y comprobación

Encabezado esmeralda/celeste/índigo, tarjetas operativas adaptables y el editor de
cuenta violeta/índigo. La variante embebida del editor usa título de segundo nivel
y evita doble relleno, conservando el título principal y el comportamiento de la
página de preferencias independiente. Errores y decisiones usan modal central;
confirmaciones, aviso inferior derecho. La desactivación de notificaciones conserva
los accesos operativos y evita cargar el editor.

Las pruebas de integración comprueban los tres roles admitidos, los roles rechazados,
claves antiguas intactas e ignoradas, datos del servidor, escritura parcial, fallo
de carga, respuesta perdida, refresco de metadatos, cambio de identidad y respuestas
tardías. Se conservan las pruebas del editor independiente.

Los scripts de navegador existentes añaden una opción explícita para esta página,
manteniendo su recorrido anterior por defecto. Chromium verifica controles en
320/390px, enlaces, un solo título principal y ausencia de permisos de navegador.
CI añade login real como Operador, una preferencia propia y otra de Gerente para
el mismo evento: un único PUT parcial con respuesta perdida, recuperación por GET,
comprobación de la fila ajena y comparación de 21 tablas protegidas después de
retirar las filas de prueba. Se mantienen las suites completas y la restauración.

No cambia backend, esquema, dependencias, importes, pagos ni configuración de
proveedores. Continúan los requisitos externos, de aceptación, capacidad e
infraestructura indicados en PRODUCCION_PENDIENTES.md.

## Sincronización de la base

La entrega incorpora el commit de GitHub `c6c65cf` sin conflictos con las mejoras.
Conserva su entrada opcional de compilador para Windows en el lockfile y regenera
`next-env.d.ts` con el Next.js actual durante la compilación. Se verifica el lockfile
en una copia aislada y se revalida la aplicación sobre la base sincronizada.
