# Entrega 159 — Instantes UTC en consultas financieras compatibles

Los lectores financieros compatibles interpretaban una fecha con desplazamiento
horario quitándole la zona sin convertir su hora. Por ejemplo, las00:00 de
Venezuela se comparaban como00:00 UTC, cuando corresponden a04:00 UTC.

Los dos lectores de fechas ahora convierten el instante a UTC antes de comparar
con los timestamps almacenados. Afecta los filtros explícitos de resumen,
reporte de órdenes, conciliación, transacciones y desglose de ganancias que
reutilizan esos lectores. `Z`, `-04:00` y `+02:00` equivalentes seleccionan el
mismo instante. Los desbordamientos devuelven HTTP400.

Las fechas sin zona conservan su interpretación UTC. Los días sin hora del
lector de reportes mantienen sus límites00:00–23:59:59.999999; el lector de
transacciones conserva su interpretación anterior de medianoche. No cambia
los contratos exactos que reciben fechas civiles de Caracas, sus importes ni
el cálculo de períodos predeterminados. No añade validaciones de rango nuevas.

Pruebas de HTTP con filas SQLite persistidas verifican las consultas de gerente,
transacciones del propietario y desglose del repartidor, con movimientos a un
microsegundo antes/después del instante. Comparan el libro antes y después de
leer. El lector de reportes también tiene contratos de equivalencia y límites;
las pruebas HTTP de desbordamiento comprueban rechazo antes de SQL.

Esta corrección no migra los importes numéricos de compatibilidad a decimales
exactos, ni modifica dinero, BCV, saldos, pagos, permisos, esquema o dependencias.
No hay cambios visuales ni despliegue. Continúan pendientes aceptación operativa,
capacidad representativa e infraestructura objetivo.
