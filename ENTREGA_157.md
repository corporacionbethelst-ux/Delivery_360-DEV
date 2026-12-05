# Entrega 157 — Auditoría coherente, exportación completa y revisión visual

Este bloque reúne mejoras de backend, reportes, interfaz y aceptación de navegador
en `/manager/admin/audit`. No cambia movimientos financieros, órdenes, permisos,
monedas, OTP o esquema de datos.

## Consultas y fechas

El catálogo obtiene total y filas en una sola sentencia SQL. Ordena por fecha de
registro e ID descendentes, con fechas ausentes al final, para estabilizar los
empates. Un offset posterior al último resultado conserva el total. El resumen
también procede de una sola consulta: mantiene `by_action` y `by_success` y añade
`by_status`, usando la misma clasificación de correctos, advertencias y fallos
que el detalle de cada evento.

Las fechas con desplazamiento explícito se convierten a UTC antes de comparar
con los timestamps almacenados. Los instantes equivalentes con `Z`, `-04:00` o
`+02:00` producen el mismo filtro. Se rechazan rangos absolutos invertidos.
Las fechas sin zona y los días sin hora conservan su interpretación UTC anterior;
la interfaz sigue convirtiendo los días de Caracas a límites UTC con microsegundos.
Los filtros usan fecha de registro, no reconstruyen la fecha del evento original.

La búsqueda trata `%`, `_`, `!` y la barra inversa como texto literal. Catálogo,
conteo y CSV comparten los mismos filtros, sin convertir el texto del usuario
en comodines SQL.

## CSV completo

La exportación comprueba el total y las filas en el mismo corte SQL. Si el
conjunto supera el límite solicitado, devuelve HTTP409 y no genera un CSV parcial
ni hidrata una página de exportación recortada. El máximo permanece en5000.
Los clientes que antes descargaban un prefijo deben acotar los filtros o elegir
un límite admitido que cubra el conjunto completo. Un CSV vacío válido conserva
su encabezado. Se mantienen las columnas, Unicode y neutralización de fórmulas.

La pantalla bloquea una descarga cuyo total confirmado ya exceda el límite. Si
el conjunto crece después, conserva el conflicto del servidor en el modal con
los filtros originales. La descarga requiere una nueva acción explícita. No
promete que el archivo coincida con una consulta anterior de la tabla.

## Interfaz y aceptación

El resumen presenta correctos, advertencias y fallos separados, con tarjetas
verdes, ámbar y rojas sobre el diseño existente. No confunde el indicador de éxito
antiguo con la clasificación: si un backend anterior no informa `by_status`,
muestra los valores por confirmar y conserva el resto del resumen. Si el campo
está presente, valida categorías, enteros y suma total.

Los modales de detalle y exportación mantienen márgenes en móvil y desplazamiento
interno. Los conflictos permanecen en el modal central y la descarga confirmada
añade un aviso inferior derecho. Chromium verifica controles a320/390 y espera
la geometría real después de cambiar el viewport, sin sustituirla por una pausa fija.

Se agregan pruebas SQLite y PostgreSQL de empates, offsets, instantes equivalentes,
búsqueda literal, clasificación coherente y exportación completa. El ensayo de
navegador del laboratorio usa tokens y cookie de navegación del login real como
Gerente, confirma su rol, compara el CSV con
el catálogo y conserva27 tablas, incluido el historial de auditoría. No crea
eventos de prueba ni modifica datos operativos. El login puede actualizar
metadatos de autenticación. Se conserva el recorrido anterior de órdenes y los
28 escenarios del resumen de CI; el ensayo se agrega a su fase de gestión.

No añade dependencias, rutas, migraciones o despliegue. La aceptación del usuario,
capacidad representativa e infraestructura siguen siendo cierres independientes.
