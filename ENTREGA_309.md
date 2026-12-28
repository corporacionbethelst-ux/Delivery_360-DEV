# Entrega 309: resumen completo y privado de órdenes del repartidor

Base conservada: entrega 308, PR #482, main
e75efa4801523b9e97418c26b99c310aa6e430b2. Su publicación 52227003527 se verificó
con 19/19 controles aprobados, manifiesto y ambos inventarios conformes.

El panel elegía la próxima orden entre las últimas cien y transformaba un fallo
de consulta en una lista vacía. Un pedido activo antiguo podía quedar oculto.
Ahora GET /orders/my/overview deriva el repartidor de la sesión, rechaza filtros
y devuelve conteos completos y la orden activa más antigua de toda su selección.
Solo lo consume el rol REPARTIDOR; no admite identidad indicada por el cliente.

Después de resolver el perfil, conteos y vista previa pertenecen a una única
sentencia PostgreSQL. La vista previa hidrata como máximo una orden, con los
mismos precios, relaciones y serializador existentes; no carga la flota. La
selección ordena creación e ID ascendente, con fechas nulas al final. Es orden
cronológico y no una optimización de ruta. Se conservan catálogos y escrituras.

El conteo de órdenes entregadas usa delivered_at del día local y límite superior
excluido en el corte del servidor. No usa fecha de creación, facturación ni
abonos del libro. La respuesta identifica propietario, zona, inicio y corte.
No declara un snapshot común con las consultas financieras independientes.

El frontend valida contadores enteros seguros, metadatos temporales y zona,
precio e identidades de la vista previa, estado activo y coherencia entre cero
órdenes y ausencia de vista previa. Retira respuestas tras cambiar credenciales
y compara el propietario con el perfil antes de mostrarlas. Reemplaza la consulta
muestreada sin aumentar las cuatro lecturas habituales del panel.

Una tarjeta adaptable distingue conteos operativos y cifras financieras. Si falla
la lectura, muestra datos por confirmar y un modal central con reintento expreso,
sin afirmar que no existen asignaciones. Los créditos confirmados y el control de
presencia conservan su independencia. Solo una consulta correcta permite mostrar
el mensaje de ausencia de órdenes activas en el corte. Las rutas y cobros de la
vista previa conservan su comportamiento.

La regresión cubre una orden activa detrás de 180 recientes, desempate, pertenencia,
medianoche de Venezuela, fin excluido, ausencia de fechas, filtros no admitidos,
consulta acotada y lectura HTTP real PostgreSQL. Comprueba errores, identidad,
credenciales tardías, reintento y dinero exacto. El recorrido nativo existente
contrasta la respuesta y las capturas 1440/390/320; provoca un fallo GET aislado y
comprueba el modal y la recuperación sin escrituras de negocio adicionales.

No se cambian modelos, migraciones, locks, dependencias, cuotas ni presupuestos.
Los ensayos existentes de 50 repartidores, 15 órdenes y worker SLA durante 900
segundos mantienen p95 global por endpoint de un segundo. No se ejecuta despliegue
productivo. Preparación: 23/35 (66%), con doce criterios externos pendientes.

El primer CI detectó que faltaba declarar la ruta nueva en las comparaciones
de compatibilidad. Se conserva ese intento y se fija un delta específico de
GET/REPARTIDOR con todo su grafo de autenticación. Las referencias históricas
no se regeneran. Pruebas negativas rechazan cambios no revisados de seguridad,
parámetros e identidad OpenAPI; el CI completo se repite sobre el source corregido.

El simulador de presencia también incorpora el contrato del nuevo resumen. Se
reprodujo con el build local de producción: se conservan sus nueve controles de
GPS, serialización, desconexión y cambio de credenciales. Se comprobó además
el resumen, el modal a 320 px y la recuperación con API sintética de solo lectura.
