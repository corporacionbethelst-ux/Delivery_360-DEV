# Entrega 161 — Rangos financieros inválidos con respuesta explícita

Las consultas financieras compatibles de transacciones, ganancias propias,
reporte de órdenes y conciliación ahora rechazan con HTTP400 un inicio posterior
al final. Evitan presentar un período inválido como una consulta vacía válida.
El resumen financiero conserva su validación de rangos anterior.

La comparación ocurre después de interpretar los instantes UTC con los lectores
de159. No se ordenan los textos de las horas ni se intercambian automáticamente
las fechas. Se conservan los límites inclusivos, los instantes iguales y las
consultas con sólo inicio o sólo final. Los días de reportes mantienen su final
23:59:59.999999; los contratos exactos de fechas civiles no cambian.

Se mantienen la autorización y la resolución del perfil propio antes de validar
el período. Un rol sin acceso sigue recibiendo403; las consultas del repartidor
siguen limitadas a su perfil. El rechazo ocurre antes de consultar movimientos,
órdenes o retiros financieros; la lectura de identidad del repartidor puede
precederlo. No cambia firmas públicas, filtros de moneda, importes, saldos,
fórmulas, paginación, orden de filas o reglas de pagos y devoluciones.

Las pruebas HTTP usan filas SQLite persistidas: diez rechazos de períodos
invertidos, cuatro denegaciones de acceso conservadas, doce lecturas con límites
abiertos que preservan USD o moneda ausente y tres rangos con desplazamientos
cuya hora local textual tiene un orden distinto al de sus instantes UTC.
Comprueban el libro antes/después y las consultas emitidas al rechazar el rango.
Los casos de instantes iguales de159 continúan comprobando la inclusión exacta.

No añade migración, dependencia, ruta, interfaz o despliegue. No transforma los
importes de compatibilidad a contratos monetarios exactos. Continúan pendientes
aceptación operativa, capacidad representativa e infraestructura objetivo.
