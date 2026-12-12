# Entrega 167 — credenciales y comprobantes bajo concurrencia

Una renovación que ya leyó la cuenta puede terminar después de un cambio de
seguridad. La prueba conserva ese orden y verifica que tanto el token de acceso
como el de renovación emitidos con la versión anterior sean rechazados. Ahora
cubre cierre de sesión, recuperación de contraseña y cambio administrativo de
contraseña, con sesiones PostgreSQL independientes y cambios confirmados.

Las carreras de cierre de sesión y revocaciones incondicionales parten de una
barrera y usan TaskGroup con un plazo común de 30 segundos. Conservan un solo
ganador por versión y los veinte incrementos sin pérdidas. El hash de preparación
de los casos de rollback se calcula fuera del bucle asíncrono.

Los comprobantes de creación conservan tres carreras: cuatro consumidores de la
misma clave, contenidos distintos en conflicto y aislamiento entre actores y
claves. Todas coordinan el inicio y esperan sus tareas antes de cerrar recursos;
los conflictos HTTP esperados son resultados explícitos, y otros errores fallan.
Las tres revocaciones durante una creación usan OperationPause y solo aceptan el
rechazo después de alcanzar la pausa. Siguen comprobando que no se conserven ni
la orden nueva ni su comprobante.

El control temprano de políticas conserva los 45 casos de la entrega 166 y añade
cinco de credenciales; el control de comprobantes mantiene sus doce casos. La
suite completa conserva ambos grupos y añade los dos escenarios de renovación.
No cambian servicios, API, interfaz, permisos, datos, migraciones o dependencias.
Otros mecanismos concurrentes fuera de estos dos módulos permanecen; este bloque
no acredita estabilidad absoluta o capacidad de producción.

Validación prevista para el commit publicado: 4.171 pruebas backend (dos skips
opcionales de SDK), 4.323 frontend y 152 de herramientas, controles PostgreSQL,
análisis y construcción de imágenes. Los resultados efectivos y el commit
integrado se registran en el PR y las evidencias de la entrega.

Continúan pendientes la aceptación operativa del usuario, carga y hardware
representativos, infraestructura/TLS/staging y homologación de proveedores.
