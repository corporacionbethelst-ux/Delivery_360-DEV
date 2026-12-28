# Entrega 307: calendario operativo de Venezuela y períodos visibles

La base conservada es la entrega 306, PR #480, main
`4cf0471c60985b64708f21db08cef64e22c79a23`. Antes de integrar esta entrega
se verifica su publicación 52202581777, incluidos manifiesto e inventarios.

El resumen diario de órdenes usaba la fecha UTC, mientras los reportes y los
cierres usaban otra zona predeterminada. Por ejemplo, a las 03:30 UTC del 30 de
octubre todavía es 29 de octubre en Venezuela. Ahora el resumen consulta el día
civil completo de la zona de negocio mediante límites UTC [inicio, fin), sin
aplicar funciones a created_at. Conserva la respuesta y los filtros de propiedad
por rol, con una consulta para gerencia y dos para repartidor.

Un módulo puro comparte conversión UTC, fecha local, validación IANA y límites
del día entre configuración, reportes y workers. La zona predeterminada pasa a
America/Caracas y .env.example la documenta. Una configuración explícita sigue
respetándose. Las fechas persistidas sin zona significan UTC incluso si la
máquina usa otra zona. Se contemplan días de 23/25 horas y los cambios históricos
de media hora de Venezuela. El dashboard heredado convierte un datetime a la
fecha de negocio antes de calcular productividad.

El dashboard operativo incorpora una tarjeta adaptable con acentos turquesa,
los límites confirmados por el servidor y la zona horaria. Identifica inicio
incluido y fin excluido; mantiene separada la explicación del estado actual.
No usa el reloj del navegador para inventar el período. El preflight valida la
zona IANA opcional y rechaza errores con RUNTIME_TIMEZONE sin revelar su valor.

La validación incluye límites de medianoche, años bisiestos, otra zona del
sistema, horario estacional e histórico, aislamiento por repartidor y consultas
reales PostgreSQL en CI. Las pruebas del componente comprueban Caracas, UTC,
cambio estacional e intervalo vacío. Se mantienen los ensayos funcionales y de
carga existentes, los locks, los límites de CI y el objetivo p95 de un segundo.

## Aplicación en instalaciones existentes

Si una instalación ya materializó productividad o cierres sin definir
CELERY_TIMEZONE, debe revisar y fijar explícitamente la zona usada en esos
históricos antes de activar los workers. El cambio del valor predeterminado no
reescribe registros ni convierte cierres anteriores: regenerarlos con otra
zona podría alterar sus límites. Los valores explícitos previos se conservan.
No se ejecutan migraciones, liquidaciones ni despliegues durante esta entrega.

La preparación productiva mantiene 23/35 (66%) y 12 criterios pendientes. La
corrección del calendario no sustituye aceptación por responsables, pruebas en
el servidor definitivo, recuperación ni configuración real de proveedores.
