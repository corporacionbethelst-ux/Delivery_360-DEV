# Entrega 170 — administración con bcrypt en hilos y permisos vigentes

La creación administrativa de usuarios y repartidores y el cambio administrativo
de contraseña trasladan bcrypt al pool existente. Solo pasan contraseña y función
al hilo; las sesiones SQL y sus modelos permanecen en el bucle de la petición.
Se mantienen respuestas, algoritmo, reglas de correo, altas pendientes de Rider,
auditoría de flota y revocación de tokens en la misma transacción.

Una captura inmutable conserva ID, versión de credenciales y rol del actor antes
de esperar. Una lectura de columnas vuelve a comprobar cuenta activa, misma
versión y mismo rol después del hash. La creación de Rider comprueba nuevamente
al actor tras la posible espera por un vehículo. El cambio de contraseña calcula
antes de bloquear al objetivo y vuelve a revisar su rol bajo ese bloqueo.
La autoedición no puede adoptar una versión nueva por una recarga ORM.

Las comprobaciones no bloquean la fila del actor: así no introducen ciclos entre
dos administradores que se cambian mutuamente la contraseña ni invierten el
orden correo/vehículo/Rider/User. Rechazan cambios confirmados visibles en esa
comprobación final; no convierten la autorización y el commit en una operación
serializable frente a toda revocación futura. No descartan cambios ORM al leer.

Se añaden 15 contratos HTTP/SQLite y 28 PostgreSQL: progreso real, compatibilidad,
errores, cancelación, rollback del commit, conflictos de correo antes de bcrypt,
autoedición, actor revocado/desactivado/eliminado o con rol cambiado, objetivo
eliminado/promovido, metadatos permitidos, esperas reales por usuario/vehículo,
reserva de correo y cambios cruzados entre administradores. Los casos PostgreSQL
conservan las cuentas originales del esquema de prueba.

La fixture de creación del contrato anterior de correo usa ahora un gerente
persistido con versión real; los cuerpos y parámetros de sus pruebas se conservan.
El control temprano añade los 43 casos a los 104 anteriores: 147. La aceptación
exige 4.268 pruebas backend y dos omisiones opcionales de SDK, 4.323 frontend,
152 herramientas, seguridad, cuatro inventarios AMD64/ARM64, 28 recorridos reales
y restauración. El PR registra los resultados del commit exacto aprobado.

No hay migraciones ni cambios de frontend, moneda o dependencias. La 169 y sus
imágenes publicadas quedaron verificadas antes de esta entrega. Continúan
pendientes aceptación operativa, admisión/carga/SLO y hardware representativos,
infraestructura de producción y homologación de proveedores. Sin despliegue.
