# Entrega 310: historial real y paginado de entregas completadas

Base conservada: entrega 309, PR #483, main
4ea0dbce6e897e22cc01d9518610f2eb485399d0. El cierre registra por separado
su publicación y el CI exacto de esta entrega antes de integrar.

Productividad consultaba diez filas del catálogo heredado de entregas, ordenadas
por creación y mezcladas con órdenes de respaldo. Filtrarlas después podía ocultar
entregas reales recientes. Un fallo en esa lectura también interrumpía los créditos
financieros válidos de la página.

GET /api/v1/deliveries/my/completed deriva la identidad de la sesión REPARTIDOR.
No acepta propietario, estado ni filtros adicionales o duplicados. Admite limit
entre 1 y 50 y offset entre 0 y 2147483647. Después de resolver el perfil, una
sola sentencia PostgreSQL proporciona conteos completos y una proyección acotada
de entregas COMPLETADA reales. No sintetiza órdenes sin entrega ni carga flota,
precios, contactos o importes decimales aproximados.

La selección ordena finalización descendente, creación descendente e ID descendente,
con fechas ausentes al final. Los nulos se conservan y cuentan explícitamente.
Un offset fuera de rango mantiene el total y se distingue de un historial vacío.
Cada respuesta identifica propietario, calendario configurado y momento de lectura.
No promete un corte único con el libro financiero ni con los bonos independientes.
Las páginas sucesivas son consultas nuevas; no constituyen un cursor inmóvil.

Una tarjeta adaptable permite consultar diez entregas por página. Valida identidad,
conteos, tamaño, fechas, orden y zona antes de mostrar los datos. Las fechas usan
el calendario de la respuesta; una fecha ausente queda por confirmar y una futura
se señala para revisión. Cada página consulta únicamente sus diez bonos mediante
el contrato decimal existente. Se contrastan entrega, propietario, fuente y estado.

Un fallo del historial conserva el último corte confirmado de esa cuenta, indica
que la consulta requiere reintento y abre un modal central. Un fallo de bonos
conserva el historial y presenta el importe por confirmar, sin inventar ceros.
Ambos permiten reintento expreso sin mutaciones. Los créditos registrados siguen
visibles. Las respuestas tardías se retiran al cambiar de cuenta o credenciales.

Las pruebas cubren más de dos páginas, orden inverso de creación/finalización,
ausencia de fechas, propietario rival, permisos, consultas estrictas, proyección,
conteos y paginación HTTP con PostgreSQL. Un delta exacto declara solo la ruta,
sus dos esquemas y dependencias de autorización; las referencias históricas de API
no se regeneran y las pruebas negativas rechazan desviaciones de contrato.

Los recorridos de navegador existentes contrastan el historial real, errores GET
controlados, créditos conservados y recuperación. La selección del bono de prueba
se hace por identidad de orden. El ensayo adicional con API sintética de solo lectura
cubre 23 entregas, tres páginas y vistas de 1440, 390 y 320 píxeles.

No hay migraciones, nuevas dependencias, cambios de cuotas, presupuestos de carga
ni escrituras de negocio adicionales. Los ensayos existentes de 50 repartidores,
15 ciclos de órdenes y worker SLA durante 900 segundos conservan el objetivo de
p95 global por endpoint de un segundo. El cierre registra sus resultados reales.
No se despliega producción ni se sustituye la aceptación de responsables.
