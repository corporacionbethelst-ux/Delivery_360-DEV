# Entrega 178 — adaptador Redis síncrono atómico para trabajadores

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

Una regresión reproduce un contexto HTTP copiado a un trabajador. La marca lleva
la identidad del hilo del callback: el trabajador conserva su cuota Redis y no
consume crédito local por heredar ese contexto. El caso falla antes de corregirse.

Las pruebas nuevas fijan temporalmente el loop de sesión declarado por pytest y
restauran la asociación anterior después de limpiar sus fixtures. Una regresión
ejecuta primero la integración que cambia el loop global, reproduciendo el fallo
de la suite completa; la secuencia corregida pasa sin modificar fixtures antiguas
ni código de aplicación. Se comprueba explícitamente que Redis y la prueba
utilizan el mismo loop.
