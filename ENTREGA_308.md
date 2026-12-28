# Entrega 308: integridad de períodos y productividad sin datos ficticios

Base conservada: entrega 307, PR #481, main
`113cefcde694a1004f1314e16a114ef84751a6fe`. Antes del merge de esta entrega se
verifican su CI y su publicación 52215471965, manifiesto e inventarios incluidos.

Los cierres diarios solo detectaban métricas con límites idénticos. Un período
con otra zona, parcial o contenido podía registrar otra vez la misma actividad.
Ahora el worker busca cualquier solapamiento después de adquirir el bloqueo del
repartidor y antes de leer entregas o modificar métricas. La repetición exacta
sigue actualizando la misma fila; límites distintos requieren revisión. Los días
adyacentes, otros repartidores y filas de turnos conservan su tratamiento.
El rollback protege históricos e importes, sin reparación o migración automática.

La lectura histórica también comprueba los solapamientos, incluidos los que
quedan fuera del límite solicitado. Usa una subconsulta correlacionada en la
misma sentencia y devuelve 409 con un mensaje fijo cuando el histórico requiere
revisión. Conserva permisos, alias, orden y respuesta de los casos válidos.
Esta protección cubre el servicio de consolidación y la lectura; no impone una
restricción nueva a escrituras SQL externas ni convierte los períodos antiguos.

La pantalla Mi Rendimiento calculaba resultados sobre hasta 200 órdenes y los
presentaba como actividad completa. Convertía ausencias a cero, mezclaba días
UTC y del navegador, mostraba una valoración fija de 4.8 y otorgaba visualmente
insignias sin fuente. Ahora identifica muestra, límite, calendario de Venezuela
y alcance independiente de los créditos USD históricos. Los siete días usan la
referencia de fecha de la consulta financiera; no constituyen un snapshot
transaccional de órdenes y finanzas. Fechas UTC heredadas sin zona se interpretan
como UTC; fechas inválidas o posteriores a la referencia no generan puntuaciones.

La duración usa aceptación o creación hasta entrega y el SLA solo evalúa órdenes
con fechas válidas. Cero minutos válidos se distingue de ausencia. La distribución
incluye órdenes sin SLA confirmado. Valoración, insignias y regla de progreso
quedan por confirmar, manteniendo nivel y puntos cuando el perfil los proporciona.
Se conservan estructura, colores, créditos exactos y lectura de bonos originales.
La nueva tarjeta es adaptable y explica el alcance sin añadir solicitudes.

La regresión cubre intervalos parciales, anidados, cambio de zona, límites de
página, repetición, pertenencia y bloqueos concurrentes reales en PostgreSQL.
Incluye pruebas ejecutables SQLite y componentes; el recorrido de navegador
existente comprueba la tarjeta en 1440/390/320 píxeles y conserva los anteriores.
No se cambian dependencias, locks, migraciones, cuotas o presupuestos de CI.
Se mantienen el ensayo de 50 repartidores, 15 órdenes y 30 tareas SLA, 900 segundos
y p95 global por endpoint de un segundo.

Preparación productiva: 23/35 (66%). Los doce criterios de responsables,
infraestructura definitiva y proveedores requieren su propia evidencia real.
