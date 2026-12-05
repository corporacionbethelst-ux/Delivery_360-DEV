# Lecturas exploratorias para preparar las pruebas de capacidad

La referencia de operación es **50 repartidores**. Siguen pendientes la cantidad
conectada simultáneamente, los pedidos diarios, las cuentas de gestión activas,
el hardware y los objetivos de rendimiento. Estos datos se necesitan para una
prueba representativa y su criterio de aceptación.

El ensayo nuevo permite explorar una ráfaga de hasta 50 lectores usando **una
cuenta SUPERADMIN** del laboratorio. No crea cuentas ni órdenes, no reproduce
sesiones de repartidores y no mide una jornada de operación. No certifica
capacidad de producción ni reemplaza la aceptación por roles.

En un laboratorio aislado ya iniciado mediante `scripts/local_test.py`, ejecutar:

```sh
python scripts/local_capacity_burst.py --workers 50 --wait-request-window --output /tmp/delivery360-capacity-burst.json
```

El comando rechaza contenedores ajenos, puertos distintos, exposición pública y
bases sin el marcador de su laboratorio. No admite una URL de producción. Usa
los mismos controles de identidad, peticiones permitidas, bloqueo de redirecciones,
límites de respuesta y tiempo de espera que el benchmark existente. No inicia
ni detiene servicios o contenedores. Conserva los volúmenes originales.

Primero realiza tres lecturas secuenciales y después una ráfaga balanceada sobre
órdenes paginadas, entregas paginadas y zonas. Con 50 lectores configurados son
51 lecturas en la ráfaga: **54 lecturas medidas**, 18 por ruta entre ambas etapas.
Se mantiene por debajo de los límites actuales de cada ruta tras esperar una
ventana nueva. La disponibilidad, el login y la identidad se consultan por
separado; la latencia de login no forma parte de las muestras medidas.

`configured_workers` es el máximo de trabajadores solicitado.
`observed_peak_client_calls` registra el solapamiento observado de las llamadas
del cliente; puede ser menor y no mide solicitudes activas dentro del servidor.
Se conservan las muestras sanitizadas, códigos HTTP, errores, p50/p95/p99/máximo
de solicitudes correctas, errores totales y peticiones completadas por segundo
con la duración total de cada etapa como denominador. Los percentiles de esta
ráfaga pequeña son exploratorios, especialmente la etapa secuencial.

Un HTTP 429, otro error o una alteración de las tablas protegidas hace fallar el
ensayo. El informe registra el fallo y se guarda con permisos 0600 antes de
terminar con código distinto de cero. No se sobrescriben archivos o enlaces ya
existentes. No se guardan tokens, contraseñas ni filas de negocio en las muestras.
El login sí actualiza metadatos de autenticación; no se afirma ausencia absoluta
de escrituras en toda la base.

El objetivo de latencia es opcional: `--max-p95-ms N` exige un entero entre 1 y
60000 y se aplica por ruta y etapa a las muestras correctas. Un error sigue
fallando aunque los percentiles de las solicitudes exitosas cumplan. No se
inventa un umbral predeterminado para declarar aprobado un objetivo de negocio.

CI conserva los dos benchmarks anteriores y agrega este ensayo dentro del paso
obligatorio del laboratorio, con la espera de ventana y los límites existentes.
El artefacto funcional añade `performance/capacity-burst.json`. Las versiones de
runtime, permisos, reglas financieras, OTP y datos de aplicación no cambian.

Para cerrar capacidad después de esta exploración: acordar concurrencia y
volumen, usar datos representativos aislados, definir objetivos antes de medir,
ejecutar sesiones autorizadas por rol y carga sostenida, observar CPU/RAM,
conexiones de base de datos y errores, y conservar evidencia de la versión y del
hardware. Hasta entonces `production_capacity_verified` y
`rider_sessions_verified` permanecen en `false`.

## Lecturas con cuatro sesiones autenticadas

La entrega 156 añade un ensayo complementario:

```sh
python scripts/local_role_reads.py --wait-request-window --output /tmp/delivery360-role-reads.json
```

Autentica las cuatro cuentas existentes del laboratorio: SUPERADMIN, GERENTE,
OPERADOR y REPARTIDOR. Verifica sus roles e identidades distintas mediante la
API y vincula el perfil del repartidor con su sesión. No crea cuentas, órdenes
o asignaciones. El login sí cambia metadatos de autenticación.

Realiza 24 lecturas medidas: dos etapas de 12 peticiones, con uno y cuatro
trabajadores, tres lecturas por rol y etapa. Los roles de gestión consultan
`/orders/page`; el repartidor consulta `/orders/my/page`. Se exige que el
propietario de la página y las dos referencias de asignación de cada fila
coincidan con el perfil autenticado. Una contradicción hace fallar la muestra
sin guardar la fila en el informe. Una página vacía válida también se admite.

Comprueba aparte cuatro rechazos HTTP403: los tres roles de gestión no pueden
usar la consulta propia del repartidor, y éste no puede usar el catálogo de
gestión. Un HTTP200 inesperado, HTTP401, HTTP429 u otro resultado hace fallar la
comprobación de acceso. Estas cuatro respuestas esperadas no se incluyen en los
percentiles de las 24 lecturas autorizadas.

Se conservan los mismos controles de laboratorio, peticiones permitidas,
proxies desactivados, bloqueo de redirecciones, límites de respuesta y timeout.
El informe privado conserva métricas por rol, errores y pico observado de
llamadas del cliente, y compara las mismas 26 tablas protegidas. No registra
tokens, contraseñas, identidades, perfiles o filas de pedidos. Los percentiles
excluyen login y comprobaciones auxiliares; el objetivo p95 sigue siendo
opcional y explícito mediante `--max-p95-ms`.

Son cuatro sesiones verificadas, una de ellas de repartidor. No representan
50 sesiones de repartidores ni carga sostenida o datos de producción. Los
indicadores `production_capacity_verified` y `fifty_rider_sessions_verified`
siguen en `false`. El CI añade `performance/authenticated-roles.json` junto a
los tres informes anteriores, con la misma espera y sin ampliar rate limits.
