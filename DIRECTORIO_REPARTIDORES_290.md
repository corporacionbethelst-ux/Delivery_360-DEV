# Directorio operativo paginado de repartidores

La gestión habitual consulta todos los perfiles y ofrece sus datos completos a los
roles autorizados. Esta entrega añade una vista acotada para Gerente y Superadmin en
`/manager/fleet/riders/directory`. El acceso «Directorio paginado y totales» aparece
en la gestión de repartidores para esos roles; la consulta anterior y el acceso del
Operador se conservan.

## Consulta y alcance

GET `/api/v1/riders/directory` devuelve hasta 100 filas (50 en la pantalla) y los
totales de toda la selección. Nombre, estado, conexión registrada y cuenta activa
se filtran en el servidor. La búsqueda de nombre es literal y no distingue mayúsculas;
%, _ y ! no son comodines. Se permiten hasta 100 caracteres y se recortan espacios
exteriores. Un estado o booleano desconocido y un cursor inválido reciben 422.

Filas y totales se calculan en una sola sentencia PostgreSQL, con el mismo snapshot
MVCC para cada página. La navegación usa fecha de alta descendente e ID de perfil
ascendente, con posición canónica ligada a los filtros. Cada página es una lectura
nueva; altas, bajas o cambios concurrentes pueden variar totales y pertenencia. No es
una foto congelada ni una exportación completa de todos los perfiles.

## Datos mínimos y registros antiguos

La fila incluye únicamente ID de perfil, nombre, estado, indicadores de conexión y
cuenta, vínculos registrados a orden/vehículo de empresa y falta de fecha de alta.
No incluye ID de usuario, email, teléfono, CPF/CNH, documentos, notas, saldos, puntos,
coordenadas o placas. El ID de navegación corresponde al perfil Rider, no a User.

NULL en estado, conexión o cuenta se muestra como «Sin dato», sin convertirlo en
inactivo o desconectado. Las altas sin fecha se incluyen al final del recorrido. La
posición interna usa un valor de orden mínimo sin inventar una fecha para el perfil;
la pantalla mantiene el indicador «Sin fecha de alta registrada». La consulta hace
un LEFT JOIN para no descartar un perfil antiguo por falta de su cuenta relacionada.

«Marcado en línea» es un indicador registrado y no prueba una conexión viva. «Cuenta
activa» no certifica el rol ni el desbloqueo de credenciales. Un vínculo a orden no
prueba que la orden siga abierta. El vínculo EMPRESA solo registra propiedad EMPRESA
con assigned_vehicle_id, sin certificar reciprocidad, documentación o elegibilidad.
La asignación mantiene sus verificaciones actuales y los vínculos no se reparan aquí.

## Interfaz y resúmenes

Las consultas y la paginación son explícitas. Cambiar filtros retira resultados y
exportaciones anteriores. Cuenta, credenciales, consulta y montaje se vuelven a
comprobar antes de mostrar datos tardíos o descargar. Los errores aparecen en modal
central y los mensajes informativos abajo a la derecha.

JSON/CSV contienen solo totales, filtros categóricos, indicador de búsqueda aplicada,
instante UTC, alcance y filas de página. Excluyen nombres, IDs, contactos, ubicaciones,
saldos, texto de búsqueda y cursores. No consultan de nuevo ni escriben datos de negocio;
no acreditan elegibilidad, estado posterior o aceptación. Conserva los archivos en
privado. La navegación a la ficha conserva el procedimiento habitual de gestión.

## Actualización y verificación

No se añaden migraciones ni dependencias. Una ruta y cuatro esquemas se validan como
delta aditivo frente a la API anterior. Se conservan todos los handlers, contratos,
pruebas y recorridos existentes. El preflight incluye 505 perfiles, paginación completa,
NULL antiguos, lectura única en transacción de solo lectura, filtros literales, permisos
y cambios entre páginas.

Los navegadores cubren ambos roles a 320/390/1280. El laboratorio real usa 51 pares de
User/Rider de prueba por rol y elimina solo los UUID y nombres de su fixture; las 30
tablas originales protegidas, incluidos ambos historiales de vehículos, deben quedar
idénticas. El último perfil tiene estado, conexión, cuenta y fecha sin informar, para
verificar que no se pierda. Un 503 de lectura se inyecta deliberadamente para comprobar
el modal; el resto de las consultas usa la API real. La recuperación anterior sigue
siendo obligatoria. Las evidencias aprobadas se vinculan al SHA del PR y su CI.

El entorno definitivo, la aceptación de responsables/dispositivos, TLS/secretos,
objetivos de capacidad, RPO/RTO y homologación de proveedores siguen requiriendo
evidencia real. Estas pruebas no actualizan automáticamente esos criterios.
