# Comprobar la mejora documental y la referencia de un segundo

Se mantiene el perfil confirmado: 50 cuentas simultáneas, 900 segundos,
p95 máximo de 1.000 ms por operación durante toda la ejecución. El ejecutor
de capacidad y el observador de recursos heredados permanecen sin cambios:
se conservan todas las muestras, renovaciones, cuotas y caducidades.

La consulta de elegibilidad selecciona cuatro de las ocho columnas del
documento y no materializa entidades administrativas. Los valores se leen
nuevamente en cada petición; no hay caché de elegibilidad. Los archivos se
abren otra vez y se comprueba un byte sin precarga en el búfer de usuario.
Una prueba con archivos reales observa la posición del descriptor inferior:
el lector anterior adelantaba contenido adicional y el nuevo consume un byte.
No se equipara ese dato con lectura física de disco ni con una ganancia de p95.

Se mantienen el resolver de archivos privados, reglas de aprobación, errores,
transacción y bloqueos del repartidor. Las comprobaciones con PostgreSQL deben
rechazar cambios documentales confirmados aunque exista una entidad ORM vieja,
sin guardar coordenadas y dejando al repartidor desconectado.

La revisión del ensayo exige fuente e imagen correctas, hashes, cincuenta
identidades distintas, todas las rondas y restauración de datos originales.
Los recursos incluyen preparación, limpieza y carga del observador. Se informa
el resultado real, incluso cuando una medición válida incumpla el segundo.

La 299 mostró GPS p95 de 968,582 ms en PR y 1.200,378 ms en main, con el mismo
código. No elegir únicamente el favorable. Los runners no forman una comparación
controlada. R3 requiere estabilidad y carga completa con escrituras y workers;
R4 requiere el servidor definitivo. Ningún ensayo aislado cierra esos criterios.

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
