# Presupuesto HTTP compartido con Redis

La configuración predeterminada sigue siendo local por proceso. Para ensayar
el modo compartido en tu instalación local, usa Redis dedicado al entorno y
activa `RATE_LIMIT_REDIS_ENABLED=true`. En Docker Compose de desarrollo, la
variable del archivo `.env` se transmite a la API; recrea ese servicio siguiendo
tu procedimiento habitual. No es necesario modificar la base de datos.

La API usa `REDIS_URL` y mantiene un cliente asyncio durante su ciclo de vida.
La URL puede incluir autenticación y TLS (`rediss://`) cuando corresponda. No
compartas bases Redis entre entornos que deban tener presupuestos independientes.
No publiques credenciales ni el puerto de Redis para habilitar este modo.

La política de cada ruta sigue igual: por ejemplo, cinco intentos de login por
minuto y dos recuperaciones de contraseña por cinco minutos. La identidad de
las rutas de autenticación sigue basada en IP y no cambia al rotar un JWT.
Una sola operación Lua retira eventos vencidos, decide y contabiliza. Usa el
reloj de Redis, miembros aleatorios y claves con identidad/política separadas.
Los relojes de las máquinas API no determinan la ventana compartida.

Antes de habilitarlo para usuarios, prueba:

1. El umbral exacto y los encabezados X-RateLimit/Retry-After con dos instancias
   API conectadas a la misma base Redis.
2. La conectividad, ACL y latencia de Redis. EVAL/TIME, ZREVRANGE,
   ZREMRANGEBYSCORE, ZCARD, ZADD, PEXPIRE y ZRANGE deben estar permitidos.
3. Una caída controlada en un entorno de prueba: las rutas limitadas devuelven
   429 con espera de un segundo, sin ejecutar la operación de negocio. Las
   exenciones de salud y los preflights CORS conservan su comportamiento.
4. El restablecimiento de Redis y los márgenes de latencia/carga. El máximo de
   operaciones Redis pendientes es 64 por proceso y el plazo es 250 ms. No es
   una certificación de capacidad para el servidor definitivo.

Si Redis no responde o se pierde su confirmación, la API rechaza la petición y
no intenta gastar otra cuota. El comando podría haberse confirmado en Redis;
por eso no se repite automáticamente ni se devuelven créditos al cancelar.
Redis es efímero: reinicios sin persistencia, pérdida de datos o cambios entre
modo local y Redis pueden iniciar presupuestos nuevos. Esto no protege contra
pérdida de datos de Redis ni reemplaza controles de infraestructura.

Para probar el auxiliar con Redis temporal de laboratorio, selecciona explícitamente
`TEST_RATE_REDIS_URL=redis://127.0.0.1:PUERTO/15` y ejecuta desde `backend`:

```sh
PYTHONDONTWRITEBYTECODE=1 pytest tests/test_async_rate_budget.py -v
```

Son 46 casos, siete con Redis real. Las pruebas solo eliminan sus claves bajo
un prefijo aleatorio; no ejecutan FLUSHDB ni borran presupuestos compartidos.
El CI selecciona su servicio Redis aislado. El laboratorio de negocio y sus
ensayos de 50 repartidores conservan el modo local por defecto; no se confunden
sus métricas con una medición de este nuevo modo.


## Ventana fija asíncrona — entrega 176

Los consumidores de `RateLimiter.is_allowed_async` pueden seleccionar
`strategy="fixed_window"`. Con el cliente Redis opcional activo, la decisión
fija se realiza en un EVAL atómico; con el modo local se conserva el presupuesto
local anterior. El middleware HTTP sigue seleccionando `sliding_window`, de
modo que no se modifican las cuotas ni la estrategia de las rutas existentes.

Las ventanas fijas se alinean a múltiplos de su duración según TIME de Redis.
Usan claves terminadas en `:fixed` y conservan intactas las claves deslizantes.
El hash retiene solo período y contador: los rechazos no incrementan el consumo
ni prolongan la vida de la clave. Al llegar al siguiente período empieza una
cuota nueva; un retroceso del reloj al período anterior rechaza sin reiniciarla.
El estado incompleto, incorrecto o de tipo inesperado rechaza y se conserva.

Fija y deslizante comparten el mismo cliente, el máximo de 64 operaciones
pendientes y el plazo de 250 ms. Una confirmación perdida no se reintenta ni
consume un presupuesto local alternativo; cancelar no devuelve un crédito
que Redis podría haber confirmado.

El nuevo presupuesto fijo no migra consumos locales o de los adaptadores
síncronos anteriores. Coordina la actualización de los consumidores antes de
adoptarlo en un entorno compartido. Los adaptadores síncronos y token_bucket
no quedan migrados por esta entrega. No se activa Redis automáticamente.

Las 33 pruebas nuevas incluyen 19 casos con Redis real, usando el mismo requisito
explícito de loopback/base15 y prefijos exclusivos. Algunas controlan únicamente
TIME dentro del script para verificar límites exactos; el almacenamiento, Lua
y las operaciones son reales. Otra comprueba el reloj del servidor sin sustituirlo.
Desde `backend`, con `TEST_RATE_REDIS_URL` del laboratorio:

```sh
PYTHONDONTWRITEBYTECODE=1 pytest tests/test_async_fixed_rate_budget.py -v
```

No constituye carga sostenida ni certificación del servidor definitivo.

## Entrega 177: token bucket asíncrono

`RateLimiter.is_allowed_async(..., strategy="token_bucket")` usa el cliente Redis
opcional compartido y una operación Lua atómica. Dos clientes comparten la cuota;
TIME de Redis gobierna el débito y la reposición fraccional por milisegundos. Solo
las admisiones escriben el débito y renuevan su TTL hasta recuperar toda la cuota.
Los rechazos no cambian el estado ni prolongan su retención. Reloj atrás, estado
corrupto, tipo incorrecto o resultado incierto rechazan sin reparar ni reintentar.

El débito se expresa en milisegundos por token mediante enteros en base 10^6.
Cada operación intermedia está por debajo de 2^51: conserva exactamente las
políticas enteras positivas de 32 bits, incluso cuando su producto supera 2^53.
El número de dígitos retenidos está limitado a 22. La lectura de tokens restantes
usa como máximo 31 pasos de búsqueda; no recorre eventos ni claves. Retry-After
y recuperación se redondean hacia arriba. Una frontera nativa demuestra que
usar solo doubles admitiría una petición con un déficit de una unidad.

Las tres estrategias comparten 64 reservas, cliente y plazo de 250 ms. Cancelar
libera la reserva, conservando el consumo que Redis podría haber confirmado.
La clave termina en `:token`, separada de `:fixed` y de cualquier clave deslizante
válida. No migra las cuotas locales/síncronas antiguas. Los scripts y claves de
175/176, las políticas HTTP y la configuración predeterminada se conservan.

Añade 43 contratos, 28 con Redis real: dos clientes/50 llamadas, frontera fraccional,
rechazo sin escritura/renovación, reloj atrás, corrupción y tipo incorrecto,
aislamiento de identidad/política/estrategia/namespace, pérdida de confirmación,
cancelación tras commit, TIME real, caducidad y HTTP429/CORS. Seis políticas se
comparan en 150 pasos cada una con un modelo independiente de enteros Python.
Los casos controlados sustituyen solo TIME, manteniendo Lua y almacenamiento
reales; otro usa el reloj del servidor. Las pruebas eliminan solo sus claves
exclusivas en Redis de laboratorio loopback/base15; no usan FLUSHDB.

El CI exige 4.520 pruebas backend, 417 controles tempranos, 4.323 frontend y 171
herramientas, además de 28 escenarios, restauración, 50 repartidores, cobertura,
seguridad e inventarios AMD64/ARM64. Se integrará el commit exacto aprobado.

El middleware sigue seleccionando ventana deslizante y el modo local sigue por
defecto. No cambia frontend, JWT, moneda, esquema, dependencias ni despliegue.
Los adaptadores Redis síncronos permanecen pendientes. Continúan carga sostenida,
SLO de negocio, hardware definitivo, infraestructura y aceptación. Rendimiento
sigue 2/4 y el cuadro global 22/35; esta mejora no certifica capacidad productiva.

## Entrega 178: trabajadores síncronos con cuota compartida

`RateLimiter.sync_redis_session(enabled, url, namespace=...)` incorpora una sesión
optativa para consumidores síncronos. Usa los mismos scripts Lua, TIME, claves
opacas y políticas de las tres estrategias asíncronas: fija, deslizante y token.
Los clientes síncronos y asíncronos comparten cuota cuando identidad, política
y espacio de nombres coinciden. No migra contadores del adaptador legado.

La sesión posee su cliente, con máximo 64 conexiones/reservas, timeout de conexión
y lectura de 200 ms por fase, sin reintentos y sin cola de admisión. Cada adaptador
conserva su propio límite de operaciones pendientes; el transporte síncrono no
promete el plazo total asíncrono de 250 ms. El hilo del consumidor ejecuta todo
el IO: no se crean hilos, reintentos ni trabajos separados. Saturación, fallo,
confirmación incierta o respuesta inválida rechazan sin gastar crédito local.

El cierre retira el adaptador y rechaza nuevas reservas. Las operaciones ya
reservadas conservan el cliente hasta finalizar; la última lo cierra una sola vez.
No cierra/reabre una conexión debajo de un EVAL activo. Las excepciones liberan
las reservas. El bloqueo de propietario evita dos sesiones activas simultáneas;
un fallo de inicio libera ese bloqueo y cierra el cliente parcial.

HTTP continúa usando su cliente asíncrono opcional o el presupuesto local acotado.
Un ContextVar por instancia, vinculado al hilo, protege el callback local existente: se puede conservar
la selección de estrategia sin invocar IO bloqueante, incluso si el callback abre
una sesión síncrona. El contexto se restaura en finally y no afecta las llamadas
síncronas siguientes. El modo local, los adaptadores legados, los scripts/claves
asíncronos, las rutas, las cuotas y los contratos anteriores se conservan.

Añade 46 contratos, 12 con Redis real loopback/base15 y claves exclusivas. Incluyen
50 llamadas mixtas con cuota exacta en las tres estrategias, pérdida de confirmación,
tipo Redis incorrecto conservado, reposición fraccional compartida, sesión real,
propiedad/cierre/drenaje concurrente, sobrecarga sin cola, liberación ante excepción,
respuestas inválidas y aislamiento HTTP/callback. No usan FLUSHDB ni datos originales.
Local: 275 contratos de cuotas aprobados, incluidos todos los anteriores.

El CI exige 4.566 backend, 463 controles tempranos, 4.323 frontend y 171 herramientas,
además de 28 escenarios, 50 repartidores, restauración, cobertura, seguridad,
inventarios AMD64/ARM64 y revisión visual antes de integrar el commit probado.

Uso interno explícito:

```python
with limiter.sync_redis_session(True, redis_url):
    allowed, info = limiter.is_allowed("worker:owner", 100, 60, "token_bucket")
```

No se activa por configuración HTTP ni se despliega la aplicación. Los consumidores
legados siguen disponibles: su migración explícita y retiro continúan pendientes,
igual que carga sostenida, SLO, hardware definitivo, infraestructura y aceptación.
Rendimiento permanece 2/4 y el cuadro global 22/35; no certifica capacidad productiva.

El contexto copiado a otro hilo no fuerza allí el presupuesto local: la marca
identifica el hilo del callback y el trabajador conserva sus consumos Redis.

Las pruebas nuevas fijan temporalmente el loop de sesión declarado por pytest y
restauran la asociación anterior después de limpiar sus fixtures. Una regresión
ejecuta primero la integración que cambia el loop global, reproduciendo el fallo
de la suite completa; la secuencia corregida pasa sin modificar fixtures antiguas
ni código de aplicación. Se comprueba explícitamente que Redis y la prueba
utilizan el mismo loop.


## Entrega 184: comprobación HTTP real entre dos API

El CI ensaya el modo optativo sobre dos procesos de cada imagen backend, misma
base Redis 15 temporal y sin tabla de usuarios. El modo local predeterminado y
las cuotas de las rutas permanecen. `scripts/check_shared_rate_budget.py` exige
exactamente dos URLs HTTP loopback con puertos explícitos distintos, una fase
(`available`, `outage` o `recovered`) y `--allow-isolated-rate-test`.

El lector envía exclusivamente JSON incompleto `{`: las admisiones terminan en
422 y nunca incluyen credenciales ni una operación válida. Estos POST consumen
cuota; usar únicamente el laboratorio temporal preparado para este ensayo. No
reinicia ni vacía presupuestos. No sigue redirecciones, usa proxies o reintenta
cuotas. Cuerpos acotados a 256 KiB y timeout de transporte por fase de 4 s; no
promete plazo total para un servidor que entregue datos lentamente. Sus errores
no reflejan respuestas, URLs ni excepciones privadas.

Redis disponible debe compartir cinco intentos de login entre ambas API y
rechazar después en las dos. Durante la caída, la política de registro aún sin
gastar también rechaza: no admite crédito local alternativo. Readiness 503,
liveness 200 y las nueve métricas de contraseñas se verifican en ambos procesos.
Al recuperar únicamente Redis, dos intentos de una política nueva se comparten
sin reiniciar API. Las capturas de IDs/PIDs, arranque y restricciones deben ser
idénticas antes/después. La política nueva evita afirmar continuidad de cuotas
anteriores ante pérdida de memoria de Redis.

Son 33 solicitudes por perfil, 66 entre imágenes base/SDK: 36 GET y 30 POST
inválidos. Los artefactos `shared-rate-http-false/true` conservan las tres fases
y los hechos de procesos filtrados, sin variables de entorno. Los 27 contratos
del lector detectan cuotas locales independientes, fallback, inconsistencias,
replays, proxies/redirecciones y restricciones debilitadas.

El aviso 429 del middleware ahora contiene solo política estable, cuota, ventana
y espera. Conserva identificador interno, decisión, cuerpo y cabeceras. Ocho
contratos comprueban la ausencia de IP, sujeto JWT y ruta arbitraria en ese aviso;
no cambia la política independiente de logs de acceso o auditoría.

La intermitencia numérica de CI observada en la 183 sigue sin causa confirmada.
Los seis modelos nativos conservan sus expectativas y plazos. Un observador solo
de pruebas añade al fallo la última respuesta numérica/tipos o tipo de error,
duración y coincidencia de loops, sin claves, scripts, miembros, mensajes ni
valores no enteros. Reenvía EVAL exactamente una vez y conserva excepciones y
cancelación; siete contratos lo verifican. No se modifica el rechazo seguro de
la aplicación para hacer pasar el ensayo. Continúan SLO/hardware e infraestructura.


## Entrega 185: retirada y cierre del cliente asíncrono

Al salir de `redis_session`, el presupuesto se retira antes de esperar sus EVAL.
No admite reservas nuevas ni permite fallback local, incluida una estrategia
no reconocida. Una confirmación positiva posterior a la retirada se rechaza;
el débito que Redis pudo confirmar no se devuelve ni reintenta. El propietario
conserva el cliente hasta que todas las reservas terminan, y lo cierra una vez.
Un evento reemplaza el sondeo de pendientes; cuotas, claves, Lua y plazo de
250 ms permanecen. El adaptador sigue perteneciendo a un único event loop.

La limpieza se espera aunque el llamante reciba cancelaciones repetidas durante
el drenaje o el cierre. La cancelación del propietario se propaga después, sin
abandonar su tarea de limpieza. Una petición cancelada mantiene las garantías
anteriores de EVAL y liberación de reservas. Un error/cancelación interna de
`aclose` conserva el propietario retirado y propaga el fallo; requiere resolverlo
y reiniciar el propietario/proceso, sin habilitar crédito local silencioso.
La espera no promete un plazo total para clientes que no terminen su limpieza.

Los 18 contratos nuevos incluyen tres Redis reales con ACK retenido tras commit:
un segundo cliente comprueba el débito y el propietario no repite EVAL. El plazo
controlado de 2 s de ese ensayo utiliza una opción existente y no cambia el
predeterminado. Prefijos exclusivos y Redis loopback/base15; sin FLUSHDB.

Las imágenes conservan las tres fases HTTP anteriores y añaden un apagado por
SIGTERM de ambas API. `shared-rate-shutdown-false/true` conserva hechos filtrados
vinculados a los IDs/imagen/arranque previos. PID cero, sin OOM/error/reinicio y
marcadores de aplicación/servidor completos son obligatorios. Se acepta 0 o 143
solo con esos marcadores: Uvicorn puede propagar SIGTERM tras limpiar. SIGKILL,
crash o terminación incompleta fallan. Ocho contratos verifican esa distinción.
No se capturan variables de entorno o mensajes privados del runtime.

El modo local por defecto, los adaptadores síncronos y sus cuotas, el protocolo
HTTP existente y la causa todavía no confirmada de la intermitencia numérica de
la 183 permanecen. No certifica infraestructura, capacidad ni aceptación.

## Entrega 186: cierre del trabajador sin liberar antes su propiedad

`SyncRedisRateBudget.close()` conserva el retiro inmediato y el cierre diferido
por el último hilo reservado. El contexto ahora mantiene adaptador y bloqueo
hasta recibir una notificación única de cierre exitoso. Mientras drena o cierra,
las llamadas del trabajador rechazan sin IO, crédito local ni sustitución del
propietario. Las confirmaciones tardías no autorizan trabajo ni devuelven cuota.

El contexto puede retornar antes del cierre si quedan reservas, igual que antes;
no se añade una espera síncrona al bucle HTTP ni un hilo de limpieza. HTTP conserva
su cliente separado y los contratos de la185. Un fallo del cierre se observa en
el llamante que lo ejecuta (incluido el último trabajador) y mantiene la barrera
retirada. Un cierre posterior observa ese fallo sin repetir el transporte; el
operador debe resolverlo y reiniciar el propietario/proceso.

El auxiliar `scripts/check_sync_rate_shutdown.py` exige
`--allow-isolated-rate-test`, Redis de loopback o `backend-redis-ci`, base15 y
ninguna credencial/parámetro adicional. Sus tres estrategias conservan la respuesta
real de débito y de rechazo independiente; las pausas de ACK/cierre pertenecen
solo al proxy del ensayo. Los métodos y destructor del cliente real se conservan.
Elimina únicamente sus claves aleatorias, sin FLUSHDB ni SQL. CI lo ejecuta en
ambas imágenes con UID10001/readonly/cap-drop/no-new-privileges y enlaza los hechos
Docker al informe en `worker-rate-shutdown-false/true`, sin modificar los artefactos
HTTP/apagado anteriores. Los21contratos backend y14de herramientas conservan todos
los casos185. No cambian Lua, cuotas, plazos, reintentos ni flags predeterminados.
Ver ENTREGA_186.md; no certifica capacidad ni infraestructura productiva.

## Entrega 187: métricas por proceso sin etiquetas ni IO Redis

`/metrics` conserva sus familias anteriores y `no-store`, y añade11gauges
`delivery360_rate_limiter_redis_{async|sync}_...`. Async informa `present`,
`pending`, `capacity`, `retired`; sync añade `close_started`, `close_completed`,
`close_failed`. Cada propietario se captura por separado, con bloqueo en sync.
No son una instantánea global ni un diagnóstico de conectividad. Los ceros de un
propietario ausente no describen flags de configuración ni clientes legacy.

La observación no consulta Redis, admite trabajo, cierra clientes, avanza relojes,
registra collectors globales ni expone claves, namespaces, identidades o errores.
`close_started` indica responsabilidad de cierre reclamada; `close_completed`
solo confirma retorno normal de `client.close()`, sin certificar HTTP, EVAL o SQL.
Async retirado sin reservas puede estar cerrando o conservar una barrera fallida;
no se inventa un resultado de cierre que el adaptador no expone.

El lector `scripts/check_redis_rate_metrics.py` hace un GET de loopback acotado,
sin autenticación/proxy/redirección/reintento, exige formato/tipos/once familias y
estados coherentes y oculta errores privados en CLI. CI verifica16lecturas reales
en ambas imágenes: API predeterminada antes/durante caída, más dos API con
propietario async durante disponibilidad/caída/recuperación. `--expect-async-owner`
verifica el propietario estable, no afirma salud Redis. Se conservan66HTTP,
cuatro apagados y seis casos del trabajador186.

El scraping de la API no observa un trabajador Celery de otro proceso; requiere
su propio exporter si se habilita. Una alerta sobre `sync_close_failed` y su ventana
deben configurarse y aceptarse en infraestructura definitiva. No se instala ni
activa monitoreo externo. Ver ENTREGA_187.md; no certifica capacidad productiva.

## Diagnóstico combinado de la entrega 188

El comando de loopback `scripts/operational_snapshot.py` combina salud,
dependencias y las series existentes sin cambiar admisión ni cierre. Distingue
ocupación instantánea de reservas, retiro y fallo sync; no inventa conectividad,
resultados de negocio ni visibilidad entre procesos. Sus lecturas no son atómicas.
Ver DIAGNOSTICO_OPERATIVO_LOCAL.md para límites, códigos de salida y el ensayo de
caída Redis. Umbrales, scraping por proceso y alertas externas siguen pendientes.
