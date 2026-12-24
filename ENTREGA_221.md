# Entrega 221: panel coherente mientras cambia la operación

El panel consultaba totales, series y vistas previas en cinco o siete sentencias
independientes. En PostgreSQL READ COMMITTED una creación o finalización confirmada
entre ellas podía mezclar estados distintos. El lector del frontend rechazaba
correctamente los totales contradictorios, pero actualizar no evitaba otra carrera.

La respuesta canónica de gerente y operador ahora se obtiene mediante una sola
sentencia SELECT con agregados independientes y listas acotadas. PostgreSQL usa
la misma instantánea de sentencia para todas sus subconsultas. Se conservan las
cohortes, fechas locales, valores desconocidos, compatibilidad HTTP y permisos.
Las vistas previas mantienen orden explícito, límites de 20 órdenes y 50 posiciones,
y lectura de un elemento adicional para determinar truncamiento.

No se cambia el aislamiento de la sesión ni se confirma o revierte la transacción
del llamador. No hay migraciones, dependencias nuevas o escrituras de negocio.
La consulta siguiente puede ver cambios nuevos: no es una instantánea persistente
entre peticiones, ni una garantía conjunta para todos los lectores heredados.

## Verificación

- Se conservan todos los contratos previos del panel y sus reglas de acceso.
- Doce regresiones con PostgreSQL real: inserción o finalización confirmada en otra
  conexión después de la primera lectura; modos gerente/operador y 1, 7 y 31 días.
  La respuesta conserva el estado leído y la consulta siguiente ve el cambio.
- Conservación de transacción/rollback del llamador; empates, fechas nulas,
  truncamiento, 52 repartidores y forma privada de las vistas previas.
- CI publica el resultado JUnit de los 14 casos nuevos y conserva la suite completa,
  compilaciones, seguridad y los 37 escenarios funcionales existentes.

La integración requiere cerrar la publicación 220 y aprobar el CI de la revisión
final. Los respaldos y worktrees anteriores se conservan; la limpieza de espacio
local afecta solamente cachés regenerables y dependencias de compilación generadas.
La aceptación humana y la infraestructura definitiva continúan pendientes.
