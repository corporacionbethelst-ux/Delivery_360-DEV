# Entrega 299: estado de GPS con una lectura bloqueada y recursos observados

Se sustituye la secuencia de bloqueo del repartidor y recarga del estado por una
única selección de estado, conexión y aprobación con FOR UPDATE. Las propiedades
se incorporan como estado persistido, sin descartar campos pendientes del llamador.
Se conserva el bloqueo hasta commit/rollback del llamador y el orden padre/documentos.
Los rechazos mantienen suspensión/inactividad y guardan desconexión; un repartidor
que desaparece sigue respondiendo404. No hay caché de elegibilidad, ampliación de
cuotas o tokens, cambios de modelos, migraciones, permisos, dinero u OTP.

Se añade observación de CPU, memoria, red y disco de API/PostgreSQL/Redis y contadores
agregados de la base, durante el mismo ensayo50repartidores/900segundos/p95≤1000ms.
El observador no guarda consultas, parámetros, tokens, nombres de contenedor,
credenciales ni datos de personas. Su ventana incluye preparación y limpieza y su
propia carga; los contadores incluyen sus consultas. No prueba causalidad ni capacidad
productiva. La revisión recalcula picos/deltas y rechaza datos incompletos/reset/errores.

La publicación298 se verificó primero: main6aef2e3, CI51969600733con18trabajos,
ZIP/digests, exportaciones de caché e inventarios73paquetes AMD64/ARM64.
Su medición main produjo p95GPS964,2ms/global860,014ms; el PR anterior había medido
1225,677ms/1118,453ms con el mismo árbol. Ambos resultados se conservan: falta
estabilidad y contexto de recursos, no basta elegir el favorable. La299 requiere
una nueva medición íntegra y CI completo antes de main. Preparación22/35(63%).
