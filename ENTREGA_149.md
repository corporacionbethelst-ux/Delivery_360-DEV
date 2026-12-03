# Entrega 149 — Órdenes propias del repartidor

`/rider/my-orders` consulta páginas del servidor en lugar de reconstruir un catálogo completo con hasta diez lecturas de 50 filas. La nueva ruta `GET /orders/my/page` admite búsqueda literal, estado, límite y desplazamiento. Obtiene el perfil de repartidor desde la sesión autenticada y aplica su identificador tanto al conteo como a las filas mediante la consulta SQL existente. Rechaza filtros de propietario enviados por el cliente, otros roles y perfiles ausentes. La ruta administrativa y los permisos anteriores permanecen separados.

El cliente valida metadatos, precios y la asignación canónica de cada fila contra el propietario informado. La interfaz distingue filtros editados de la consulta confirmada, permite navegar sin descargar el catálogo entero y limita la corrección de un desplazamiento inválido a una lectura adicional. Los cambios de sesión y respuestas tardías quedan protegidos por el mecanismo existente. Las denegaciones de acceso y la pérdida de perfil retiran los datos; los errores temporales conservan la última página identificada, con navegación de detalle bloqueada hasta recuperarla.

Las tarjetas adaptables conservan la dirección de destino, los precios exactos USD, fechas de Venezuela y botones de detalle accesibles por teclado. Los errores se muestran en un modal central; los avisos informativos aparecen abajo a la derecha. El precio de una orden no se presenta como ganancia del repartidor.

La validación añade aislamiento entre dos repartidores con PostgreSQL, consultas posteriores a 500 filas, permisos, filtros, datos incompletos y pruebas de interfaz. El recorrido real de precios conserva sus 21 comprobaciones y verifica también el catálogo propio con API real y las tablas originales protegidas. El navegador de producción incorpora un recorrido sintético independiente con 2.047 órdenes y controles a 320 y 390 píxeles.

No requiere migraciones ni modifica estados, OTP, cobros, devoluciones o ganancias. La integración requiere CI completo de la fuente final y revisión de sus artefactos; este documento no certifica capacidad de producción ni constituye un despliegue.
