# Inventario completo de vehículos

La gestión habitual de flota carga hasta500vehículos. Sus indicadores describen esa
lista. Desde «Inventario completo y totales» se abre una vista de lectura en
`/manager/fleet/vehicles/inventory`, disponible para Gerente y Superadmin.

El usuario selecciona placa/modelo, tipo, estado y disponibilidad y consulta de forma
expresa. Cambiar filtros retira resultados y exportaciones anteriores. Se muestran
los totales de TODA la selección y hasta50filas por página, con navegación explícita.
Los indicadores incluyen activos, mantenimiento, bajas, disponibles, seguros vencidos
y sin fecha. El vencimiento se compara con el día UTC de la consulta; una fecha de
seguro no certifica por sí sola la validez documental o la elegibilidad del conductor.
La disponibilidad conserva la regla existente: vehículo activo, sin vínculo desde
Vehicle.rider_id ni desde Rider.assigned_vehicle_id. No repara vínculos contradictorios.

## Consistencia y navegación

GET `/api/v1/vehicles/inventory` devuelve totales y filas desde UNA sentencia PostgreSQL,
con el mismo snapshot MVCC para esa página. Filtrar no reduce los totales a500filas.
El límite API es1–100; la pantalla usa50. Tipo/estado desconocidos reciben422; los
caracteres%,_ y! de búsqueda se interpretan literalmente. La búsqueda se recorta en
sus extremos y tiene un límite de100caracteres.

La navegación usa una posición canónica por created_at descendente e ID ascendente,
ligada a los filtros originales. No es una firma ni una autorización. Cambiar filtros
requiere comenzar de nuevo. Una nueva página consulta un NUEVO snapshot: altas,
bajas, cambios de estado o filtros concurrentes pueden variar totales y pertenencia.
El recorrido completo no constituye una foto congelada ni un export de toda la flota.
Los cursores inválidos o de otros filtros reciben422. Las respuestas son privadas,
no se almacenan en caché HTTP y la pantalla verifica su forma, límites y coherencia.

## Exportación y privacidad

JSON/CSV descargan solo el resumen de la consulta visible: totales completos, alcance,
instante UTC, filtros categóricos, indicador de búsqueda aplicada, filas retornadas
y existencia de otra página. No incluyen placas, IDs, nombres, modelos, notas, texto
de búsqueda ni cursor. No certifican autenticidad, aceptación o estado posterior.
Los archivos se preparan localmente sin otro GET ni escritura de negocio y deben
conservarse en privado. Si cambia la cuenta, sesión, consulta o se desmonta la pantalla,
las respuestas tardías y las descargas anteriores dejan de ser válidas. Los errores
se muestran en modal central; los mensajes informativos aparecen abajo a la derecha.

## Actualización y pruebas

No hay migraciones nuevas ni cambios de dependencias. Se conservan los handlers y
contratos anteriores, así como los comprobantes y migraciones de la270. La API añade
exactamente una ruta y cuatro esquemas, con delta independiente y regresiones previas.
Los ensayos incluyen507vehículos, paginación completa sin duplicados, ambos vínculos,
filtros literales, una sola sentencia en transacción de solo lectura y cambios entre
páginas. El navegador cubre ambos roles en320/390/1280; el laboratorio real incorpora
51fixtures por rol y elimina solo sus UUID/placas propios, conservando las30tablas
protegidas originales, incluidos ambos historiales de comprobantes de vehículos.
Se inyecta un fallo503 de lectura para comprobar el modal: no es una prueba de caída
real del proveedor. La recuperación y las pruebas anteriores siguen siendo obligatorias.

Las evidencias aprobadas se vinculan al SHA del PR y al pipeline. La aceptación del
negocio, dispositivos, servidor definitivo, TLS, secretos, SLO, RPO/RTO y homologación
de proveedores siguen pendientes; un aumento de pruebas no los acredita.
