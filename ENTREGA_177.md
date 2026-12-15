# Entrega 177 — token bucket Redis atómico y asíncrono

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
