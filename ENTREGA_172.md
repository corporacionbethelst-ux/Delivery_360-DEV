# Entrega 172 — token_bucket local y observabilidad del limitador

El fallback local de token_bucket devolvía siempre permitido, también cuando
fallaba Redis. Ahora consume una capacidad inicial real y repone crédito de
forma continua. Conserva la fracción de reposición mediante deuda entera en
nanosegundos por token: consultar repetidamente no vuelve a acreditar el tiempo
ya consumido. Remaining, reset y Retry-After reflejan el crédito local disponible.

Comparte con las ventanas fija/deslizante de la 171 la cota de presupuestos y
longitud de identidad. Usa estado constante por bucket, sin registro individual
de eventos, y mantiene un temporizador por presupuesto. Una alarma anterior se
revisa antes de liberar un bucket que recibió consumos posteriores; solo se
retira cuando está completamente repuesto. Las denegaciones no añaden timers ni
expulsan presupuestos activos. El lock, la separación de políticas y la defensa
ante retrocesos del reloj se conservan.

La caída de Redis utiliza este mismo fallback contabilizado. No se migra deuda
entre Redis y memoria local, entre procesos o tras reinicios: no se garantiza una
cuota global durante failover. La rama Redis sana permanece intacta y no se
activa; su I/O asíncrono y atomicidad siguen pendientes antes de distribuir cuotas.

Siete nuevas series Prometheus muestran solo agregados locales de presupuestos,
eventos, timers, token buckets y cotas configuradas. No tienen etiquetas de IP,
identidad, JWT o política. Se obtiene una sola instantánea bajo lock; consultar
/metrics no consume cuota, no avanza el reloj del limitador y no elimina datos.
Los valores son memoria retenida, que puede incluir entradas vencidas hasta la
siguiente admisión local. Se preservan las series existentes y el formato; los
colectores nuevos usan un registro temporal para no duplicarse al consultar.

40 contratos nuevos (34 token_bucket y 6 métricas) cubren ráfagas, reposición,
fracciones, expiración y rescheduling, saturación, límites, reloj, concurrencia,
fallo Redis, 429/CORS real, privacidad y lectura de métricas sin efectos laterales.
Se conservan los 67 contratos de tasas/autenticación de la 171. El control temprano
pasa de 214 a 254 casos; se requieren 4.357 backend con dos omisiones opcionales
SDK, 4.323 frontend, 152 herramientas, seguridad, imágenes, 28 escenarios y
restauración. El PR registra el resultado del commit exacto aprobado.

Sin cambios de rutas, políticas del middleware, frontend, moneda, esquema o
dependencias. No se certifica capacidad del negocio. Continúan pendientes
Redis asíncrono/atómico, admisión de bcrypt, carga/SLO/hardware representativos,
aceptación operativa e infraestructura de producción. Sin despliegue.
