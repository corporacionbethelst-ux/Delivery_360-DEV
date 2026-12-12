# Entrega 168 — cálculo de contraseñas fuera del bucle asíncrono

El registro público de repartidores y el adaptador UserService calculaban bcrypt
directamente en funciones asíncronas. Durante ese cálculo, el mismo proceso no
podía atender otras corutinas. Sus tres puntos de cálculo ahora usan el pool de
hilos de Starlette, ya presente en las dependencias. Solo se envían la función
de hash y la contraseña; las sesiones, consultas y escrituras SQL permanecen en
el bucle que posee la transacción.

Se conservan el algoritmo, el alias de compatibilidad, parámetros, respuestas,
reserva canónica de correo, orden de bloqueos, límites transaccionales y mapeo de
errores documentales. El cambio de contraseña del adaptador sigue anulando los
códigos de recuperación y revocando las credenciales en la misma transacción.
Las ediciones de metadatos no calculan un hash ni revocan contraseñas.

Trece contratos con SQLite observan el hilo de ejecución real, la respuesta de
otra petición durante la pausa, hashes bcrypt compatibles, errores y cancelación
sin cuentas, documentos o archivos parciales. También conservan el rechazo de
correos ocupados y documentos inválidos antes del cálculo. Tres pruebas con
PostgreSQL independiente verifican que la reserva de correo y el bloqueo de fila
se mantengan durante el trabajo en el hilo, que no se pierdan incrementos de
revocación y que un fallo revierta hash, correo y campos de seguridad juntos.

El control temprano conserva los 50 casos anteriores y añade estos 16; la suite
completa conserva ambos grupos. Se requieren 4.187 pruebas backend aprobadas
con solo dos omisiones opcionales de SDK, 4.323 frontend y 152 herramientas,
además de construcción, seguridad, recorridos reales y restauración. El PR y las
evidencias registran el resultado efectivo del commit integrado.

No cambia la interfaz, permisos, esquema, importes, dependencias o configuración
del pool de hilos. No añade límites de admisión ni acredita capacidad para 50
sesiones. Los hashes de login y operaciones administrativas quedan fuera de
este bloque: su traslado requiere revisar además la vigencia de permisos y
credenciales durante la espera. El adaptador conserva su contrato de llamada
interna de confianza; no se convierte en una nueva ruta pública.

Continúan pendientes aceptación operativa, carga/hardware/SLO representativos,
infraestructura/TLS/staging y homologación de proveedores. Sin despliegue.
