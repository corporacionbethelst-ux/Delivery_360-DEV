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
