# Referencia local de latencia — lecturas concurrentes

Este ensayo usa exclusivamente el laboratorio marcado de `compose.testing.yml`.
No admite URL, contraseña, token ni rutas arbitrarias como argumentos. No levanta,
detiene, vacía ni reinicia servicios; requiere el laboratorio ya iniciado mediante
`scripts/local_test.py`. No lo ejecutes mientras otras pruebas o usuarios cambian
los datos de ese laboratorio.

Desde la raíz del repositorio:

```bash
python scripts/local_read_benchmark.py --wait-request-window --output .delivery360-testing/read-baseline-129.json
```

Conserva el informe existente: para otra ejecución elige otro nombre. El archivo
se crea con permisos privados y nunca incluye respuestas, contraseñas, tokens,
correos o textos de excepción. Se usa la cuenta SUPERADMIN del laboratorio desde
su archivo privado existente; no se piden ni se guardan credenciales nuevas.

Desde la entrega 147 también puedes medir las páginas actuales de órdenes y
entregas, junto con zonas, con un archivo nuevo:

```bash
python scripts/local_read_benchmark.py --profile operational-pages --wait-request-window --output .delivery360-testing/operational-pages-147.json
```

El perfil predeterminado `baseline` conserva las rutas anteriores y sus 19 tablas
protegidas. `operational-pages` usa GET `/orders/page` y `/deliveries/page` de la
API, ambos con límite 20 y offset 0; valida metadatos, UUID e IDs duplicados y
protege 26 tablas, incluidos los comprobantes de órdenes y turnos. Un HTTP 200
con página inválida cuenta como fallo. No se guardan las filas recibidas.
Órdenes utiliza una lectura SQL coherente; el conteo y las filas de entregas son
consultas separadas, sin garantía de instantánea.

## Alcance y límites

Antes de cualquier HTTP comprueba el proyecto y servicio del contenedor API,
su ejecución, la publicación exclusiva `127.0.0.1:puerto → 8000` y el marcador
de la base. Registra el identificador de imagen. Omite proxies y rechaza todas
las redirecciones, incluso hacia el mismo host.

Tras comprobar salud, login e identidad, ejecuta dos etapas: un lector y cuatro
lectores como máximo. Por defecto son 12 solicitudes por etapa, repartidas entre
órdenes (página de 20), zonas y configuración monetaria exacta. Solo mide GET.
El login inicial modifica metadatos de autenticación y queda fuera de las
latencias. Los registros de acceso/auditoría pueden crecer normalmente.

`--samples` admite 3..24 solicitudes por etapa, múltiplo de 3; `--workers` admite
2..4 lectores para la segunda etapa. Cada solicitud tiene timeout de 5 segundos
y límite de respuesta de 2 MiB. No hay reintentos, cambios del rate limiter,
vaciado de Redis ni generadores de escrituras. Un 429 queda como fallo explícito.
`--wait-request-window` espera 61 segundos antes del login para respetar el
presupuesto utilizado por los recorridos anteriores. Evita otras consultas
simultáneas: no garantiza disponibilidad si otra sesión consume el mismo límite.

El informe separa solicitudes exitosas/fallidas, estados, latencia por muestra y
percentiles p50/p95/p99 de éxitos mediante rango más próximo. El throughput usa
el tiempo real de toda la etapa, incluida la coordinación del pool; por endpoint
representa su contribución durante esa misma etapa. No excluye fallos del total
de solicitudes completadas. Los hashes de las tablas operativas/monetarias
protegidas se comparan antes y después; el informe enumera las tablas cubiertas.
Conserva sus recuentos y huellas, sin filas ni valores originales, junto con la
fecha UTC de la medición.
Un cambio en ellas o cualquier fallo HTTP/transporte/formato hace fallar el ensayo.
Se conserva el informe de las etapas aunque falle esa aceptación final.

El informe es versión 2: añade perfil, parámetros y rutas del ensayo, denominador
del ritmo y objetivo de latencia. Conserva las métricas anteriores. La latencia
incluye transporte, lectura JSON y validación; excluye preparación y snapshots.
El máximo configurable sigue siendo de 48 lecturas por ejecución.

`--max-p95-ms` permite exigir un objetivo explícito entero entre 1 y 60000 ms,
aplicado a los éxitos de cada endpoint en cada etapa. La igualdad cumple. Cualquier
fallo o cambio de datos sigue haciendo fallar el ensayo, aunque el p95 cumpla.
Las infracciones se conservan en el informe y el proceso termina con error.
Sin esta opción no se aplica ningún objetivo. Un valor de ejemplo no es un SLA.
Los parámetros inválidos se rechazan antes de acceder a Docker o esperar.

## Interpretación

Es una referencia breve de lectura, con pocas muestras, cachés sin normalizar y
la etapa secuencial primero. p95/p99 con muestras pequeñas pueden coincidir con
el máximo. No aplica objetivos de latencia por defecto ni calcula un número de
usuarios soportados. Tampoco mide frontend, escrituras, workers, proveedores,
duración prolongada, aislamiento entre clientes o carga de producción.

CI ejecuta ambos perfiles después del recorrido funcional y antes del
respaldo/restauración, separados por la espera de ventana de peticiones, con un
límite conjunto de cinco minutos. Los informes se conservan en el artefacto
`local-functional-browser-checks`, rutas `performance/read-baseline.json` y
`performance/operational-pages.json`. No establece un objetivo de latencia.
Antes de afirmar capacidad productiva hay que acordar concurrencia, volumen,
mezcla de operaciones, duración, infraestructura y objetivos de latencia/errores,
y repetir con datos representativos en un entorno autorizado.

## Entrega 174: cincuenta sesiones distintas de repartidor

El nuevo ensayo complementa los anteriores sin reemplazarlos:

```sh
python scripts/local_rider_capacity.py --rounds 3 --max-p95-ms 2000 --wait-request-window --output .delivery360-testing/fifty-riders-174.json
```

Requiere el laboratorio marcado ya iniciado, sin otros usuarios o ensayos que
modifiquen sus datos. Crea y elimina sus propias 150 filas temporales; no es una
prueba de solo lectura durante la preparación. Las solicitudes medidas son GET.
Comprueba 50 cuentas HTTP distintas, 50 perfiles activos/en línea y una orden
propia no vacía por repartidor; rechaza accesos a órdenes ajenas. Se conservan
las huellas originales de 28 tablas, incluidos usuarios y auditoría.

No solicita URLs o credenciales arbitrarias. Los JWT se emiten en la preparación
de los datos dentro de la API de prueba y se verifican por HTTP; no mide logins
ni altera su cuota por IP. Los informes no incluyen tokens, contraseñas, IDs,
correos o filas de negocio. Los archivos existentes no se sobrescriben.

`--rounds` admite 1..5: 100 lecturas secuenciales más 100 por ronda concurrente,
con hasta 50 lectores. El informe separa errores de carga y los 50 rechazos 403
esperados; conserva percentiles por endpoint y etapa, throughput por tiempo total
y el máximo de llamadas cliente observado. No equipara lectores a concurrencia
interna del servidor. El p95 de 2.000 ms es un objetivo técnico del laboratorio.

CI ejecuta este control en un paso separado de hasta cinco minutos y conserva
`performance/fifty-riders.json` en `local-functional-browser-checks`. El límite
máximo del trabajo funcional pasa de 45 a 50 minutos para incluirlo; los cuatro
ensayos anteriores, sus límites, los 28 escenarios y la restauración permanecen.
Los criterios de aceptación y los límites del resultado están en
[OBJETIVOS_CAPACIDAD.md](OBJETIVOS_CAPACIDAD.md).

## Entrega 180: lecturas sostenidas de 50 cuentas distintas

Con el laboratorio propio marcado ya iniciado mediante scripts/local_test.py:

```sh
python scripts/local_rider_sustained.py --duration-seconds 120 --interval-seconds 10 --max-p95-ms 2000 --wait-request-window --output /tmp/lecturas-sostenidas-180.json
```

No sobrescribe informes. Solo admite el laboratorio marcado en loopback y usa
sus credenciales efímeras exclusivas; no admite una URL productiva arbitraria.
Crea 50 usuarios/perfiles/órdenes de prueba, verifica sus identidades y 50 rechazos de
órdenes ajenas y mide 13 rondas/1.300 lecturas. Los inicios se separan al menos10 s;
la última ronda comienza después de120 s medidos. Preflight/seed y limpieza no se
cuentan como latencia de login o lecturas medidas. La espera previa de 61 s respeta
las cuotas actuales; no modifica la identidad por IP ni reduce controles.

El transporte conserva timeout de 5 s por operación de socket del lector existente.
La admisión de rondas se revisa entre ellas: no se promete un límite total estricto
para una petición que ya está en curso. No se lanzan tareas sueltas ni reintentos.
Una ronda fallida o lenta detiene las siguientes. El informe conserva muestras
parciales, clasificaciones seguras, latencias por endpoint/ronda, tiempos reales
y limpieza; un reloj sin avance no produce una tasa inventada.

Se limpian solo las 150 filas exclusivas de esta ejecución y se comparan28 tablas
originales. Fallos de limpieza o diferencias impiden aprobar. Los JWT y las filas
HTTP permanecen en memoria y no se copian al informe. Este es un control de
lecturas prolongadas de laboratorio: no certifica GPS, escrituras, login bajo
carga, conexiones WebSocket ni capacidad productiva. R3/R4 siguen abiertos.

# Entrega 182: mezcla GPS y lecturas de cincuenta cuentas

`scripts/local_rider_mixed.py --duration-seconds 120 --interval-seconds 15
--max-p95-ms 2000 --wait-request-window --output <archivo-nuevo>` requiere el
laboratorio marcado y el volumen de documentos inicializado por el ciclo real.
Mide 450 heartbeats y 900 GET propios en 9 rondas, con elegibilidad física, ACK/fecha y
coordenadas leídas verificadas. No sustituye los ensayos 400/1300 anteriores.
Comprueba limpieza y conservación de 28 tablas y del volumen completo. Un archivo
desconocido impide cascadas y aprobación. Es un ensayo técnico local, sin login,
WebSocket ni certificación empresarial/productiva. Ver ENTREGA_182.md.

## Revisar objetivos explícitos (216)

Después del ensayo local_rider_mixed.py puede revisarse su informe sin red:

    python scripts/capacity_review.py informe.json --expected-image sha256:IMAGEN_VERIFICADA --minimum-duration-seconds 120 --maximum-p95-ms 2000 --output revision-nueva.json

Obtén la imagen esperada independientemente del informe. Se recalculan p95 por
ronda/endpoint y cobertura de50cuentas; no se mezclan rondas para ocultar picos.
La salida es privada y nueva. Un objetivo incumplido conserva el informe de
revisión y devuelve error. 120s/2000ms son ejemplos del laboratorio; acordar la
mezcla, duración y SLO reales de R3, workers/login y hardware de R4 sigue pendiente.
