# Entrega 187 — observación del ciclo de vida de los presupuestos Redis

La186 quedó verificada antes de aplicar esta entrega al checkout: main `c36d8df`,
CI50187716336 con17jobs aprobados, publicación por digest, inventarios AMD64/ARM64
de73paquetes coincidentes con el lock auditado y ambas exportaciones GHA completadas.

## Estado visible sin consumir cuotas

Once gauges adicionales con prefijo `delivery360_rate_limiter_redis_` describen
los propietarios capturados en este proceso. No llevan etiquetas de cuentas,
IPs, claves, namespaces, políticas ni mensajes de error. No consultan Redis,
admiten trabajo, cierran clientes, avanzan relojes ni registran collectors globales.
Las siete series locales y las nueve del pool de contraseñas se conservan.

Async expone `present`, `pending`, `capacity` y `retired`. Sync añade
`close_started`, `close_completed` y `close_failed`, en una copia protegida por
su bloqueo. `close_started` significa que un hilo reclamó la responsabilidad de
cerrar; `close_completed` indica que el cierre retornó correctamente. No certifican
un EVAL, petición HTTP, orden o transacción financiera completados.

Un propietario ausente genera ceros en todas sus series; no es una lectura de la
configuración ni de los clientes legacy. Cada propietario se captura por separado:
no se promete una instantánea global simultánea entre ambos. Una referencia recién
cerrada puede observarse una vez antes de desaparecer. Los límites y operaciones
de admisión y los cierres185/186 se conservan sin modificar sus funciones previas.

La retirada async con cero reservas puede representar cierre en curso o una
barrera conservada tras un fallo; no se inventa una distinción que ese adaptador
no ofrece. `present=1` no prueba conectividad Redis. La dependencia se verifica
por el mecanismo existente de readiness, que continúa fallando durante la caída.

## Lectura HTTP y pruebas

El lector `scripts/check_redis_rate_metrics.py` solo acepta HTTP de loopback con
puerto explícito. Hace un GET a `/metrics`, sin credenciales, proxy, redirecciones,
reintentos ni cuerpo. Exige status200, formato Prometheus, `no-store`, once gauges
únicos sin etiquetas, números enteros finitos y estados de cierre coherentes.
El fallo de CLI no refleja URL, respuesta ni error de transporte. El cuerpo está
acotado como los lectores anteriores. `--expect-async-owner` verifica el propietario
estable de las dos API con Redis compartido; la lectura ordinaria verifica ausencia
de propietarios en la API predeterminada.

27 contratos backend cubren capacidad, reservas, retirada, errores de cierre,
ocho trabajadores, copias, lectura HTTP, privacidad y ausencia de mutaciones.
Tres usan Redis real para confirmar un débito y un rechazo independiente después
de observar repetidamente las reservas. El plazo de ACK controlado pertenece solo
al ensayo; el predeterminado de producción sigue en250ms. Los14contratos del lector
cubren transporte real de loopback, estados inválidos, límites y errores privados.

CI añade16lecturas sobre las imágenes reales de ambos perfiles: API predeterminada
con/sin Redis y dos API con propietario async en disponibilidad, caída y recuperación.
No modifica los informes66HTTP, los cuatro apagados ni los seis casos de trabajador
de la186. Se requieren4718backend más dos omisiones previstas de SDK,591controles
tempranos,4384frontend/192suites y297herramientas antes de integrar el commit exacto.

## Operación y límites

Las métricas son por proceso: la API no informa el estado de un trabajador Celery
distinto. Ese trabajador necesita su propio exporter/scrape si se habilita. No se
instala un servidor Prometheus ni se configuran alertas externas en esta entrega.
Un fallo sync puede localizarse con la serie `sync_close_failed`; la alerta y su
ventana deben configurarse y aceptarse en la infraestructura definitiva.

No cambian cuotas, Lua, transporte, flags, claves, frontend, dinero, OTP, dependencias
ni esquema. Siguen SLO/hardware, infraestructura, alertas y aceptación. No se
despliega la aplicación ni se certifica capacidad productiva; rendimiento2/4 y
global22/35 se conservan. Ver REDIS_LIMITES_HTTP.md.
