# Entrega 301: lecturas de perfil y órdenes sin cargar flota innecesaria

La referencia se mantiene en 50 repartidores simultáneos, 15 minutos y p95
máximo de un segundo por operación. La entrega 300 cumplió en su PR y en main;
su publicación debe verificarse antes de integrar esta entrega.

El perfil propio conserva todos sus datos y revisiones. Selecciona los 21 campos
del repartidor utilizados por la respuesta y sus revisiones, evitando cargar
geometría PostGIS, notas, metadata documental y saldos que no muestra esta vista.
Los lectores de finanzas y documentos conservan sus consultas anteriores.
Del vehículo asignado
lee los nueve campos necesarios para la ficha y su revisión, sin notas privadas,
fechas administrativas ni consultas adicionales al propietario del vehículo.
El usuario del perfil sigue cargándose completo y fresco como antes.

Las listas de órdenes, incluida `/orders/my/page` utilizada por el ensayo,
cargan solo la identidad, contacto y estado visibles del repartidor. Evitan
el vehículo y su propietario. Las búsquedas internas de perfil usadas para
delimitar estas lecturas seleccionan únicamente su identificador. Se conservan
las consultas de autorización y los errores de filtros ajenos o perfil ausente.

Las pruebas comparan la respuesta completa con entidades administrativas,
precios exactos, entregas y bonos congelados. Comprueban también revisiones
actualizadas después de cambios confirmados desde otra sesión, manteniendo
entidades anteriores en memoria. La lectura administrativa completa sigue
disponible.

No cambian autenticación, tokens, documentos, bloqueos GPS, pool de conexiones,
moneda, OTP, mutaciones, esquema, dependencias ni frontend. El perfil y el
ejecutor de capacidad permanecen iguales; una reducción de consultas no
demuestra por sí sola una ganancia temporal entre runners diferentes.

Se añaden 17 regresiones SQLite y siete PostgreSQL con autenticación HTTP real.
El control temprano conserva los 66 casos de la 300 y pasa a 90. Antes de
integrar se exige el CI completo y se recalcula el ensayo desde sus muestras.
Las cifras finales y la publicación se documentan en el PR de esta entrega.

Preparación productiva: 22/35 criterios (63%), trece pendientes. R3 requiere
estabilidad con la mezcla completa de negocio y workers; R4, servidor definitivo.
