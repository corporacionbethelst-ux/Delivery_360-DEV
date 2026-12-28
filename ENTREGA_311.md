# Entrega 311: bandeja privada coherente y notificaciones del repartidor

Base conservada: entrega 310, PR #484, main
f461a7821ea9a55b7734580a12ecb6fd3c29ddef. Antes de integrar se comprueban
su CI y su publicación 52344188757, manifiesto e inventarios incluidos.

La página /rider/notifications seguía consultando alertas operativas heredadas,
limitadas a cincuenta, con cambios optimistas y fallos de lectura silenciosos.
Podía indicar que no había avisos o que estaban todos leídos tras una consulta
fallida. Ahora usa la misma bandeja personal persistida que /notifications,
con una frontera adicional REPARTIDOR y un componente de sesión compartido.
Los datos se retiran al cambiar cuenta, rol o credenciales; cambios de perfil
que conservan la identidad no vuelven a montar el lector.

La bandeja canónica obtenía total, filas y no leídas mediante tres sentencias.
Una escritura concurrente podía producir una respuesta internamente contradictoria.
Ahora GET /notifications/inbox obtiene los tres resultados mediante una única
sentencia PostgreSQL. El propietario sigue derivándose de la sesión y el contador
de no leídas continúa limitado a IN_APP con estado distinto de LEIDO. El alcance
IN_APP o todos los canales, parámetros, permisos y campos públicos se conservan.
La proyección no carga payload_json, identificadores de proveedor, errores internos
ni relaciones de órdenes, repartidores o pagos.

La selección ordena creación descendente e ID descendente, con fechas nulas al
final. El desempate estable evita saltos arbitrarios entre avisos simultáneos.
Un offset fuera de la selección conserva los contadores completos. Los offsets
que desbordan el entero PostgreSQL se rechazan con un error fijo de validación.
Cada consulta tiene su corte; páginas sucesivas no constituyen un cursor inmóvil.
No se alteran datos históricos, envíos, colas, preferencias ni alertas operativas.

El cliente rechaza páginas incompletas, contadores contradictorios, duplicados
y fechas imposibles. Una hora heredada sin zona se interpreta como UTC conservado,
no como hora del navegador; las fechas de creación y lectura se muestran en Caracas.
Las fechas ausentes se señalan sin inventarlas. La marca de lectura se muestra
solo después del comprobante y la fecha procede del registro consultado.

Se conservan confirmación de eliminación, recuperación GET después de respuestas
inciertas, protección de historial externo y ausencia de reenvíos automáticos.
Los fallos se muestran en modal central y los avisos informativos en la esquina
inferior derecha. El encabezado se adapta a 320 píxeles sin recortar el título.
Los filtros siguen aplicándose a la página visible y mantienen su explicación.

La regresión contrasta más de dos páginas, propietarios distintos, canales,
empates, nulos, proyección, contadores y el formato histórico. Incluye HTTP real
con PostgreSQL y un esquema de prueba aislado; la metadata productiva no se relaja.
Los contratos históricos de API se mantienen byte a byte. Los recorridos sintéticos
cubren ambas rutas, error, reintento, respuesta perdida, credenciales y controles
móviles. El recorrido nativo agrega lectura del repartidor con zona de navegador
distinta, conserva las dos mutaciones anteriores sobre fixtures y verifica que
la historia original quede intacta.

No hay migraciones, dependencias, cambios de locks, cuotas ni presupuestos.
Los ensayos existentes de cincuenta repartidores durante 900 segundos, quince
ciclos de órdenes y treinta tareas SLA mantienen el objetivo de p95 global por
endpoint de un segundo. La capacidad productiva y la aceptación humana requieren
su evidencia propia. Preparación: 23/35 (66%), doce criterios externos pendientes.
