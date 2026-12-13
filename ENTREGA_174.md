# Entrega 174 — cincuenta sesiones de repartidor y capacidad comprobable

El usuario confirmó 50 repartidores simultáneos. El ensayo anterior de 50 lectores
compartía una cuenta SUPERADMIN; se conserva como referencia y se añade una
comprobación con 50 usuarios, perfiles activos y órdenes distintas de prueba.
Cada JWT se valida por HTTP y cada cuenta debe ver exactamente su pedido propio;
los intentos de consultar pedidos ajenos deben rechazarse con 403.

El nuevo paso exige cero fallos de carga, p95 de hasta 2.000 ms por endpoint y
etapa, limpieza completa y huellas originales iguales en 28 tablas. Conserva los
cuatro ensayos previos, los 28 escenarios y todos los controles del CI. Su informe
se liga al artefacto del commit probado; no contiene tokens ni filas de negocio.
Añade 19 pruebas de herramientas y requiere 171 en total, además de 4.398 backend,
4.323 frontend y los controles de seguridad, imágenes, recuperación y revisión visual.

La preparación solo funciona en el laboratorio propio marcado y en modo testing.
Inserta 50 usuarios, 50 perfiles y 50 órdenes en una transacción. Las lecturas de
carga son GET. La limpieza por IDs deterministas y etiquetas de propiedad se
intenta incluso ante un fallo de preparación o pérdida de su salida. Una limpieza
incompleta, un cambio de datos originales, un 429, un catálogo vacío o un propietario
incorrecto hacen fallar el informe. No se desactivan cuotas ni se cambian permisos.

Las sesiones usan JWT emitidos por la primitiva oficial en la preparación, con
usuarios persistidos; no se simula ni mide una ráfaga de 50 logins HTTP. Se declara
este alcance en el informe. Los lectores configurados y las llamadas cliente en
curso observadas se distinguen de la concurrencia interna de PostgreSQL.

OBJETIVOS_CAPACIDAD.md fija cuatro controles del frente: referencia local,
concurrencia local de repartidores, carga sostenida de negocio e infraestructura
definitiva. El segundo solo queda cerrado al aprobar el CI exacto de esta entrega;
entonces el frente pasa de 1/4 a 2/4, conservando pendientes los otros dos.
El umbral de 2.000 ms es técnico de laboratorio; los SLO productivos deben acordarse.
No se certifican hardware final, GPS/escrituras, logins, WebSocket o carga prolongada.

Sin cambios de aplicación backend, frontend, moneda, esquema, dependencias,
políticas o rutas. Sin despliegue de aplicación. El PR registra la evidencia
aprobada y la integración en main; las publicaciones anteriores se conservan.

La preparación importa Vehicle de forma explícita. Un contrato adicional del backend
arranca un proceso limpio, ejecuta las importaciones reales del auxiliar y exige
que todas las relaciones ORM se resuelvan sin depender de app.main o de otras
fixtures. El control temprano suma ese contrato y requiere 295 casos.

Los pedidos se preparan con calculate/apply del servicio oficial de precios, que
genera tanto los importes exactos como los artículos compatibles. Una regresión
con PostgreSQL y el trigger real exige 50 sesiones distintas, 50 pedidos válidos,
limpieza completa y conservación de las filas originales.
