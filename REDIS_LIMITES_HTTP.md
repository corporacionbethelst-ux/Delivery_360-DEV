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
