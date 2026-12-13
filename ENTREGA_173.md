# Entrega 173 — admisión de trabajo de contraseñas

Los ocho sitios asíncronos de registro, adaptador de cuentas, login, administración
y recuperación que ya calculaban contraseñas en hilos comparten ahora una cota
por proceso. Incluye trabajo que espera un hilo del pool de AnyIO y trabajo
que ya empezó; no crea una cola ilimitada de peticiones esperando bcrypt.
La reserva es inmediata bajo lock, también entre bucles de eventos distintos.

PASSWORD_WORK_CAPACITY acepta1..32, con4 por defecto, y se documenta en ambos
archivos de entorno de ejemplo. Docker Compose transmite la variable del .env raíz al backend. Los valores fuera del intervalo fallan al cargar
la configuración. Es una cota de seguridad configurable; no una medición del
hardware ni una garantía de capacidad para50repartidores. Los procesos mantienen
contadores independientes y comparten el pool existente con otras tareas.

Al saturarse, devuelve HTTP503 con Retry-After2 y un mensaje de servicio ocupado,
sin ejecutar el cálculo ni reintentarlo automáticamente. Es distinto del429 por
presupuesto de peticiones; el middleware de tasa y sus políticas se conservan.
Los contratos anteriores de éxito/autorización/credenciales permanecen.

La reserva se cuenta antes de esperar un hilo. Si el solicitante se cancela antes
del inicio, se retira una sola vez y un callback tardío no ejecuta trabajo. Si el
hilo ya comenzó, él conserva y libera su reserva al terminar, incluso tras una
cancelación directa de la tarea asyncio. Las excepciones también liberan cupo.
El snapshot solo copia cuatro agregados; no conserva contraseñas ni identidades.
Solo funciones y cadenas cruzan la frontera existente; sesiones y objetos ORM
permanecen en el bucle del solicitante. Se conservan las comprobaciones de
credenciales y permisos después de las esperas y las transacciones anteriores.

Se mantienen los nombres locales run_in_threadpool mediante alias de importación
para conservar los puntos de coordinación PostgreSQL y la compatibilidad de sus
pruebas anteriores. El cuerpo de los seis módulos que los usan queda intacto;
solo cambia la importación hacia el despachador acotado. Las primitivas síncronas
de seguridad, scripts/seed y adaptadores CRUD antiguos no pasan a considerarse
protegidos por esta cota; requieren revisión separada antes de reutilizarlos.

39 nuevos casos:30 de admisión y9 de sobrecarga en rutas/servicios reales. Cubren
capacidad, hilos, progreso del bucle, contextvars, excepciones, ambas fronteras de
cancelación, espera real del pool, bucles independientes,503/Retry-After y
recuperación. Comprueban rechazo sin cambios en cuentas, credenciales, reset,
flota, auditoría o documentos. Se conservan las suites anteriores de hashing,
login, administración, políticas concurrentes y presupuestos.

Se requieren4.396 backend con2 omisiones opcionales SDK,4.323 frontend,152 herramientas,
293 del control temprano, seguridad, inventariosAMD/ARM,28 escenarios y restauración.
El PR registra el commit exacto aprobado. Sin cambios visuales, moneda, esquema,
dependencias o rutas. Sin activar Redis ni despliegue de aplicación.
