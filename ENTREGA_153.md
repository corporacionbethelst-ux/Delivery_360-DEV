# Entrega 153 — Progreso y diagnóstico del laboratorio

El laboratorio agrupaba 19 recorridos en un mismo paso de GitHub Actions. Durante
gran parte de su ejecución no era posible identificar el recorrido activo desde
la lista de pasos. Cada uno tiene ahora su propio nombre e identificador, en el
mismo orden y con los mismos argumentos, esperas y rutas de resultados.

Un resumen registra los resultados de los 28 recorridos del laboratorio: los
19 separados y las nueve fases siguientes, incluidas lecturas y restauración.
Distingue aprobado, fallido, cancelado, omitido y sin ejecutar. Un paso ausente
no se considera aprobado. El resumen se añade a GitHub y a los artefactos como
`ci-summary.json` y `ci-summary.md`, vinculado al commit fuente y al ID del CI.
Sólo contiene nombres conocidos y estados, sin cuerpos de respuesta, códigos
OTP, tokens ni datos de las órdenes. Metadatos inesperados se rechazan sin
reproducir el contenido recibido.

Se conservan los comandos y su secuencia, la interrupción ante fallos, las
ventanas de rate limit, límites de tiempo existentes, auditorías, permisos,
artefactos, limpieza del laboratorio y gate de release. El resumen describe los
recorridos; el resultado del trabajo y del CI sigue determinado por sus pasos.
No acorta la prueba ni certifica capacidad productiva.
Si el runner termina antes de ejecutar el resumen, éste puede faltar; se conserva
la condición anterior que impide subir artefactos en una ejecución cancelada.

Se añaden seis pruebas del resumen: ejecución completa, fallos/cancelaciones,
pasos ausentes, rechazo de metadatos, conexión real con los IDs del workflow y
salida de CLI sin filtración de contenido. También se cubren la espera de
readiness y la recuperación acotada de artefactos. Las herramientas pasan de
93 a 106 pruebas. La integración requiere el CI completo de la fuente exacta y revisión
de sus artefactos.

El CI detectó además una búsqueda sin resultado justo después de finalizar la
subida de un artefacto y una respuesta de arranque no JSON. La descarga tiene
un único reintento tras dos segundos; el segundo intento y la comparación byte
a byte siguen siendo obligatorios cuando corresponden. Un fallo persistente
bloquea el release. El smoke test mantiene su límite de 60 segundos y acepta
el arranque sólo con readiness estructurada; las comprobaciones de dependencias,
liveness, acceso anónimo y límites de cuerpo conservan sus exigencias.

La entrega 152 también quedó comprobada en main: publicación de backend y
frontend aprobada, con ambos digests legibles en GHCR para linux/amd64 y
linux/arm64. Esa verificación no ejecutó contenedores ni desplegó la aplicación.

Una resolución nueva incorporó OpenTelemetry API 1.46, incompatible con la
telemetría nativa de FastAPI 0.162.2: una petición ASGI falla al llamar
`get_logger` con argumentos posicionales. La misma petición pasa con 1.45.3.
Se fija explícitamente esa versión previamente comprobada, sin bajar FastAPI
ni Starlette. Una regresión HTTP mínima se ejecuta antes de los contratos API y
dentro de la suite completa; un fallo bloquea la batería y la publicación.

No cambia la lógica de frontend o backend, migraciones ni políticas monetarias.
La única especificación nueva de dependencia es el pin de OpenTelemetry API.
Continúan la aceptación local y preparación externa de producción.
