# Entrega 300: lectura documental acotada para GPS

La elegibilidad consulta únicamente propietario, tipo, estado y referencia de
archivo del documento. Usa tuplas tipadas e inmutables en lugar de cargar las
entidades ORM y sus campos administrativos. El lector administrativo completo
se conserva. Cada petición vuelve a consultar los valores confirmados y a
comprobar los archivos después del bloqueo del repartidor.

La comprobación de archivo mantiene el mismo resolver privado y el primer byte,
abriendo sin búfer para evitar precarga de contenido en memoria de usuario.
No cambia la lectura física de páginas que pueda realizar el sistema operativo.
Se conservan errores y prioridades, desconexión ante rechazo, suspensiones,
permisos, orden de bloqueo, dinero, OTP y el frontend completo.

Las pruebas verifican columnas seleccionadas, posición del descriptor real,
metadata y archivos modificados entre llamadas y el lector administrativo.
PostgreSQL añade cambios documentales confirmados desde otra transacción,
conservando las carreras de suspensión y las lecturas bloqueadas anteriores.
El CI mantiene el mismo artefacto temprano y todos los pasos y presupuestos previos.

La publicación 299 se cerró primero: main f01ed12566b01b8c3ae7260b3f4a4f000c87fbca,
pipeline 51995821553, 18 trabajos aprobados, ZIP/digests/cachés e inventarios
AMD64/ARM64 con 73 paquetes bloqueados verificados. Su PR midió GPS p95 de
968,582 ms; main, con el mismo código, 1.200,378 ms. Ambos se conservan.
La 300 exige nueva medición y CI completo antes de main; no presume cumplir
el segundo ni atribuye causalidad temporal entre runners distintos.

Preparación productiva: 22/35 criterios (63%), trece pendientes.

El pool conserva hasta 30 conexiones para reutilizarlas entre ráfagas, en lugar de
conservar 10 y descartar las 20 adicionales. Mantiene el máximo anterior de 30,
pre-ping, transacciones, timeouts y autenticación. Las pruebas cuentan conexiones
reales abiertas/cerradas, verifican rollback e invalidación y comprueban 50
solicitudes con PostgreSQL sin superar 30 conexiones. Mantener más conexiones
ociosas tiene coste de memoria que deberá evaluarse por proceso en producción.

La primera medición 300 registró GPS p95 de 1.295,763 ms y no cumplió el segundo.
Se conserva completa; el ajuste del pool requiere un nuevo ensayo independiente.
La reproducción de su ciclo de conexiones no demuestra por sí sola causalidad
sobre la latencia HTTP.

La revisión del pool obtuvo GPS p95 de 696,201 ms/global de 595,095 ms y cumplió
la referencia. La batería completa detectó dos fallos del doble de persistencia
Fase8, que no devolvía filas para la consulta documental proyectada. Se actualiza
solo ese doble y se incluye su archivo en el control temprano; se conservan las
comprobaciones de persistencia y HTTP429 en la petición21. El código del producto
no cambia por esta corrección de pruebas. Se conserva el registro del fallo y
se exige de nuevo todo el CI y un ensayo vinculado a la fuente final.
