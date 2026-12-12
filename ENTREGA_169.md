# Entrega 169 — login sin bloquear y credenciales revalidadas

El login público y el servicio de autenticación compatible verificaban bcrypt en
el bucle asíncrono. Ahora utilizan el pool de hilos existente para verificar solo
la contraseña y el hash capturado; las sesiones y objetos ORM permanecen en su
bucle original. No se cambia el algoritmo ni se recalculan hashes almacenados.

Tras una verificación correcta se vuelve a consultar la misma identidad, hash,
versión de credenciales, correo, rol y estado que se capturaron antes de esperar.
Si alguno cambió, el intento se rechaza sin actualizar el último login. La lectura
no añade bloqueos de fila. Los cambios de nombre u otros metadatos no impiden
autenticarse si las credenciales siguen siendo las mismas.
Si se detectan cambios de cuenta aún no guardados en la sesión del llamador,
el intento se rechaza sin forzar su guardado ni borrarlos al recargar el usuario.

Ambas entradas conservan la versión verificada antes de consultar la política de
sesión. Si durante esa espera se confirma una revocación y se refresca el objeto
ORM, los tokens mantienen la versión anterior y no obtienen la nueva por error.
Se conservan los errores públicos 400, los errores compatibles 401 y su cabecera,
los rechazos de repartidores no habilitados y el contrato de último login.

Dieciocho contratos SQLite verifican el hilo real, progreso de otra petición,
compatibilidad de tokens, contraseñas erróneas, errores y cancelación sin
escrituras, finalización del hilo entre bucles de eventos distintos, cuentas ausentes/inactivas y repartidores pendientes. Veinte casos
PostgreSQL utilizan sesiones independientes: seis cambios durante la verificación
en ambas entradas, identidades precargadas, revocación tardía y edición de
metadatos. Comprueban rechazo sin escribir, tokens antiguos inutilizables y la
conservación de cuentas ajenas y de cambios locales todavía no guardados.

El control temprano conserva los 66 casos de la entrega 168 y añade estos 38.
La suite completa conserva ambos grupos. Se requieren 4.225 pruebas backend
aprobadas con solo dos omisiones opcionales de SDK, 4.323 frontend y 152
herramientas, además de imágenes, seguridad, recorridos y restauración. El PR
registra el resultado efectivo del commit integrado.

El registro y adaptador de cuentas de la entrega 168 permanecen intactos. No hay
cambios de frontend, esquema, importes o dependencias. Las operaciones
administrativas con cálculo de contraseñas siguen pendientes de revisar sus
permisos en vivo y orden de bloqueos antes de trasladarlas. No se añaden límites
de admisión, detección de reutilización de refresh tokens o capacidad certificada.

Continúan pendientes aceptación operativa, hardware/carga/SLO representativos,
infraestructura/TLS/staging y homologación de proveedores. Sin despliegue.
