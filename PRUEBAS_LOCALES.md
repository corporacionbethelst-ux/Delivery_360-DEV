# Cómo probar Delivery360 localmente

El laboratorio iniciado en la entrega 88 utiliza la API y la interfaz reales, PostgreSQL
con PostGIS y Redis propios. No utiliza las respuestas sintéticas de los smokes
visuales anteriores. Los datos de este laboratorio son de prueba.

## Preparación

Necesitas Git, Python 3.11 o superior y Docker con Compose v2. En Windows, inicia
Docker Desktop con contenedores Linux. No necesitas instalar Node o PostgreSQL
en tu equipo para esta opción. Reserva espacio para imágenes y compilación;
se recomiendan al menos 10 GB libres en el disco de Docker.

Utiliza `main` actualizado para probar las entregas ya integradas. Conserva tus
cambios locales antes de cambiar de rama; no uses reset ni sobrescribas trabajo
pendiente para seguir estos pasos:

```bash
git fetch origin
git switch main
git pull --ff-only
```

Si solo existe la rama remota, utiliza `git switch --track origin/main` antes de
actualizarla. Si el avance directo falla, revisa las diferencias y conserva los
cambios antes de resolver la divergencia. No regreses a ramas históricas para
probar las mejoras actuales. Un PR todavía abierto debe probarse en una copia
separada siguiendo las instrucciones específicas de esa entrega.

Desde la raíz del repositorio:

```bash
python scripts/local_test.py init
python scripts/local_test.py up
```

La primera ejecución compila las imágenes, crea una base independiente, aplica
la cadena real de Alembic, prepara cuentas de prueba y espera las comprobaciones
de salud. **Puedes comenzar cuando el comando termine correctamente y confirme
la interfaz, API, PostgreSQL, Redis y acceso SUPERADMIN.**

El inicializador termina y se retira antes de levantar la API. Al volver a ejecutar
`up`, los contenedores web/API de esta instancia se recrean después de las
migraciones; los volúmenes de datos permanecen intactos.

En Windows puedes sustituir `python` por `py -3` si tu instalación lo requiere.
Si necesitas otros puertos, elige antes de la primera inicialización:
`python scripts/local_test.py init --web-port 3090 --api-port 8090`.

## Acceso

Valores iniciales de puertos:

- Aplicación: <http://localhost:3088/login>.
- Documentación de API: <http://localhost:8088/docs>.
- Verificación de salud: <http://localhost:8088/health/ready>.

Para consultar las credenciales generadas únicamente para tu laboratorio:

```bash
python scripts/local_test.py credentials
```

Los usuarios son `admin.local-test@example.com`, `gerente.local-test@example.com`,
`operador.local-test@example.com`, `repartidor.local-test@example.com`,
`auditor.local-test@example.com` y `cliente.local-test@example.com`. La contraseña
aleatoria está en `.delivery360-testing/credentials.json`, junto con cada cuenta.
No hay una contraseña universal publicada en el repositorio. La carpeta está
excluida de Git. Conservarla permite recuperar la instancia y sus accesos.

Superadministración, gerencia, operador y repartidor son los recorridos iniciales
de la interfaz. Auditor y cliente también permiten comprobar autenticación y
permisos de API; su presencia no garantiza una interfaz completa para esos roles.

La comprobación de arranque realiza un solo login para conservar intentos para
tus pruebas. El límite normal de cinco intentos por minuto sigue activo; si lo
alcanzas al cambiar rápidamente de cuenta, espera el tiempo indicado por la API.

## Primer recorrido recomendado

1. Entra como superadministrador. Revisa usuarios, roles, auditoría y configuración.
2. Revisa la zona de prueba, el perfil del repartidor y las tres órdenes pendientes.
   El repartidor comienza desconectado para evitar asignaciones inesperadas.
3. Crea una orden nueva y comprueba que sigue visible al recargar. Puedes cancelar
   una orden de prueba pendiente y verificar su estado y motivo.
4. En configuración, modifica un campo, revisa la confirmación y cancélala. Luego
   guarda un cambio pequeño y verifica que persiste. Solo SUPERADMIN guarda.
5. Abre configuración en dos pestañas y prueba un conflicto de edición. Una lectura
   anterior no debe sobrescribir silenciosamente un cambio confirmado.
6. Prueba el simulador con bono cero y con otro importe. Al principio no hay entregas
   cerradas de prueba: una muestra vacía y «Sin base porcentual» son resultados
   esperados. El simulador no cambia bonos ni genera pagos.
7. Entra como gerente y comprueba consulta y simulación sin guardado administrativo.
   Revisa también el acceso del operador y el perfil propio del repartidor.

Los valores iniciales de tarifas y bonos son fixtures explícitos del laboratorio,
no recomendaciones comerciales. No hay saldos ni pagos de ejemplo fabricados.
Para probar asignación y cierre, completa los requisitos reales de disponibilidad,
perfil y permisos; no se omiten los controles del sistema.

## Volver a comprobar, detener y reiniciar

```bash
python scripts/local_test.py check
python scripts/local_test.py status
python scripts/local_test.py down
python scripts/local_test.py up --no-build
```

`down` conserva los volúmenes de PostgreSQL y archivos subidos. Reiniciar conserva
cuentas, contraseñas, borradores guardados y cambios de datos; el seed no restaura
valores iniciales ni sobrescribe ediciones. Redis es caché temporal.
Si cambias una contraseña durante las pruebas, actualiza tus accesos; el seed no
la revierte. Para recompilar cambios de código utiliza `up` sin `--no-build`.

Si el arranque falla, no se declara que el laboratorio esté listo. Comprueba que
Docker esté iniciado, los puertos libres y el disco de Docker tenga espacio. Los
mensajes de `status` indican qué servicio requiere atención. No borres volúmenes
ni la carpeta de credenciales como primer paso: contienen tus pruebas y accesos.

En redes corporativas que requieren una CA propia para compilar, existe
`up --build-ca /ruta/al/certificado.pem`. Se mantiene la verificación TLS y el
certificado se monta solo durante la compilación.

## Alcance

### Recorrido automático del ciclo operativo

Con el laboratorio iniciado, Playwright y Chromium disponibles:

```bash
python frontend/e2e/local-lifecycle.browser.py --artifacts-dir /tmp/delivery360-lifecycle
```

El ejecutor admite `--chromium /ruta/al/navegador`. Comprueba el marcador de la
base y su identidad de API; requiere los bonos iniciales del laboratorio (2,50
por entrega y 1 por fallo bonificable) y se detiene si se personalizaron. No los
sobrescribe. Crea su propio repartidor, documentos sintéticos y siete órdenes.
Registra una reserva rechazada y otra aprobada contablemente, sin pagos bancarios.
Los datos quedan identificados en `progress.json` y `results.json` de los
artefactos. Son datos de prueba conservados para revisión, sin validez documental.

### Referencias BCV y cotizaciones de la entrega 90

Abre **USD / Bolívares** como superadministrador o gerente. En el laboratorio,
usa una referencia claramente identificada como sintética: revisa y cancela una
vez; después confírmala, guarda un importe pequeño y recarga su enlace. Corrige
la tasa y comprueba que el comprobante anterior conserva el equivalente original.
El operador cotiza, pero no puede registrar referencias ni recuperar las ajenas.

```bash
python frontend/e2e/local-currency.browser.py --artifacts-dir /tmp/delivery360-currency
```

El ejecutor comprueba identidad y marcador antes de escribir, conserva sus datos
sintéticos y verifica que órdenes, contabilidad y configuración no cambien.
Si acabas de ejecutar otros recorridos con varios usuarios, añade
`--wait-auth-window` para respetar el límite de inicio de sesión.

La tasa se registra manualmente tras verificar BCV; no existe consulta automática
habilitada. Es una herramienta de cotización independiente, sin pagos bancarios
ni migración de saldos históricos. El [contrato de moneda](MONEDA_VENEZUELA.md)
describe vigencia, precisión, permisos, comprobantes y pendientes.

### Libro USD de la entrega 91

Si actualizas un laboratorio anterior, los importes sin moneda verificable se
conservan como historial y no se convierten automáticamente a USD. El saldo USD
puede comenzar en cero aunque existan movimientos anteriores. La pantalla indica
cuántos movimientos y retiros requieren revisión; las páginas de transacciones y
pagos conservan su consulta. Las nuevas operaciones de esta versión declaran USD.

El recorrido automático del ciclo operativo comprueba también esa separación:
tras ganar 11 USD y registrar un retiro contable de 10 USD, añade dos fixtures
claramente sintéticas sin moneda. Comprueba que queda 1 USD, que no se pueden usar
los fondos desconocidos para retirar y que la UI impide aprobar ese retiro antiguo.
Las fixtures quedan identificadas en `results.json`; sus inserciones SQL ocurren
solo tras comprobar el marcador y la identidad del laboratorio. No son conversiones.

Las órdenes sin moneda no permiten modificar sus importes como si fueran USD.
Las nuevas órdenes mantienen el formulario colorido y los precios indicados en USD.
Los reportes suman operaciones con unidad identificada; las cotizaciones BCV siguen
sin confirmar pagos. La migración se niega a revertirse si perdería evidencia de
moneda nueva. Conservar un saldo anterior requiere revisión, no cambiar etiquetas.

### Precios y comprobantes BCV de las entregas 92–93

La entrega 93 continúa desde main, que ya incluye los precios exactos de la
entrega 92. Utiliza la rama indicada arriba mientras su PR siga abierto; no es
necesario fusionar ramas manualmente para este laboratorio.

Crea una orden con cantidad 3, precio 0.10 y envío 0.20: el total debe ser 0.50 USD.
Una edición simultánea en otra pestaña debe recibir 412 y conservar el borrador.
En el detalle, abre **USD y bolívares de esta orden** y revisa la cotización antes
de guardar. Necesita una referencia BCV de hoy: usa solo referencias claramente
sintéticas en el laboratorio, nunca una tasa de prueba como dato productivo.

Con una referencia sintética de 1.50 Bs./USD, el comprobante debe conservar
0.50 USD y 0.75 VES. Cancela la revisión una vez para confirmar que no se guarda.
Después guarda, conserva su enlace y recarga. Corrige la tasa y el precio de la
orden: el documento anterior debe mantener sus importes y mostrar su revisión.
Una carrera durante la revisión exige actualizar antes de guardar otro documento.

```bash
python frontend/e2e/local-order-pricing.browser.py --artifacts-dir /tmp/delivery360-pricing
python frontend/e2e/local-order-currency.browser.py --artifacts-dir /tmp/delivery360-order-currency
```

El segundo runner realiza escrituras solo tras comprobar el marcador e identidad
del laboratorio. También corta deliberadamente una respuesta ya guardada por la
API: el reintento debe recuperar el mismo comprobante, sin duplicarlo. Verifica
que los libros y saldos permanezcan idénticos. No ejecuta pagos bancarios.
Si vienes de ejecutar varios recorridos con la misma cuenta, añade
`--wait-request-window` para respetar la cuota compartida de solicitudes; CI
aplica esa espera antes del recorrido.

### Límites del laboratorio

Este entorno escucha únicamente en la máquina local. No reutiliza el Compose
anterior, bases existentes, archivos `.env` del backend ni credenciales reales.
El inicializador comprueba entorno, host, nombre de base, conexión de migración
e identificador antes de escribir. Rechaza destinos ajenos al laboratorio.

Correo, notificaciones externas, emisión fiscal y tareas automáticas de tracking
están deshabilitados. No certifica proveedores reales, pagos bancarios, rendimiento,
restauración, staging o producción. Esas pruebas requieren una etapa posterior.

La revisión `20261113_runtime_schema` completa las tablas mapped de productividad,
SLA y eventos webhook, y añade AUDITOR al enum PostgreSQL. El laboratorio la aplica
solo a su propia base. En instalaciones existentes debe revisarse y aplicarse por
el procedimiento de migraciones correspondiente; esta entrega no migra producción.
El downgrade se niega si esas tablas contienen historial y conserva AUDITOR.

La suite automática debe usar otra base PostgreSQL `test_*` vacía y sus esquemas
privados. No ejecutes la suite completa contra los datos del laboratorio manual.

## Cobros y revisión manual — entrega 94

En el detalle de una orden con precio exacto USD, abre **Cobros de clientes**.
Declara efectivo USD/VES, transferencia o pago móvil VES con un alias interno y
referencia única. Revisa y confirma: el abono queda pendiente, sin acreditar cobro.
Entra con **otra cuenta** GERENTE/SUPERADMIN, comprueba la evidencia y verifica o
rechaza con una nota. La misma cuenta no puede revisar su propia declaración.
Para VES, conserva primero la cotización de esa orden y actualiza el panel de
cobros. El importe recibido debe coincidir con el abono USD y la tasa acordada.

Usa exclusivamente importes y referencias sintéticos en el laboratorio. Las
cuentas están en `.delivery360-testing/credentials.json`; no publiques ese archivo.
El precio se protege con cobros pendientes o verificados. Al cancelar la orden,
el panel expone una devolución pendiente sin ejecutar pagos. Todavía faltan el
flujo de devolución y la conciliación externa; una revisión manual no es una
confirmación automática del banco.

Prueba automatizada con Chromium y la API real:

```bash
python frontend/e2e/local-customer-collections.browser.py --wait-request-window --artifacts-dir browser-real/customer-collections
```

El runner exige el marcador de la base y dos identidades verificadas antes de
escribir. Comprueba efectivo y pago móvil parciales, revisión independiente,
recuperación de una respuesta perdida, bloqueo del precio, enlace conservado,
cancelación y diseño móvil. Compara los libros de repartidores antes y después.
Respeta los límites reales de solicitudes sin desactivarlos.

## Devoluciones — entrega 95

En una orden cancelada o fallida con cobro verificado, abre **Devoluciones de
clientes**. Selecciona el cobro, indica el parcial USD y revisa su equivalente en
la moneda original. Otra cuenta GERENTE/SUPERADMIN debe aprobar. Esa aprobación
no devuelve dinero: después se registra una salida ya realizada fuera del
sistema y otra persona distinta del ejecutor verifica la evidencia. En el
laboratorio usa exclusivamente importes y referencias sintéticos; no envíes dinero.

Una ejecución observada conserva la reserva. Solo se permite otro intento tras
una comprobación independiente que confirme que no hubo salida. Las referencias
anteriores permanecen reservadas para evitar reutilizarlas. La pantalla muestra
el saldo neto pendiente separado del total bruto de cobros.

```bash
python frontend/e2e/local-customer-refunds.browser.py --wait-request-window --artifacts-dir browser-real/customer-refunds
```

El runner comprueba identidades, cobro original, aprobación y verificación por
otra cuenta, respuesta perdida, devolución parcial, observación y conciliación
manual, cambio BCV posterior, centavos acumulados y vista móvil. Respeta las
ventanas de solicitudes y no altera los límites de la aplicación. El historial
y los documentos de prueba se conservan al detener el laboratorio sin borrar
sus volúmenes.

Esta rama incorpora la entrega 94. Mientras su PR336 siga abierto, el nuevo PR
se apoya en esa rama para revisar solamente las devoluciones. La rama de pruebas
contiene ambas entregas y puede probarse directamente sin fusionar PRs.


## Buzón privado para el OTP (297)

Después de arrancar y comprobar el laboratorio, `python scripts/local_mail.py up`
habilita el canal local opcional con TLS y autenticación. Consulta
CORREO_LOCAL_297.md para obtener credenciales privadas, recibir el OTP de una orden
en ruta y desactivar el canal conservando datos. No usa proveedores de correo ni
sustituye la aceptación humana o la configuración SMTP productiva.


Para el ensayo sostenido de cincuenta repartidores y la referencia de p95≤1segundo,
consulta CAPACIDAD_REFERENCIA_298.md. Usa una salida privada nueva y comprueba el
resultado de la referencia por separado de la validez funcional de la medición.


## Recursos del ensayo sostenido299

Ver CAPACIDAD_RECURSOS_299.md para medir CPU/memoria/actividad agregada mientras
se ejecuta la misma referencia de50repartidores/900segundos/p95≤1000ms.


### Entrega 300: elegibilidad documental de GPS

La batería `tests/test_document_readiness_projection.py` comprueba consulta de
cuatro campos, lectura real sin precarga, metadata y archivos actualizados y el
lector administrativo completo. El CI incluye también las carreras y cambios
documentales de `tests/test_rider_reporting_postgresql.py` con PostgreSQL real.
El ensayo y la observación de recursos conservan 50 cuentas, 900 segundos y
p95 máximo de 1.000 ms; revisar cada resultado sin presumir estabilidad.

Las pruebas `test_database_pool.py` y `test_database_pool_postgresql.py` verifican
reutilización entre ráfagas, rollback, invalidación y 50 solicitudes dentro del
límite de 30 conexiones. PostgreSQL requiere TEST_DATABASE_URL explícita y base
test_*. Solo ejecutan SELECT 1; no modifican tablas del negocio. El pool ahora
puede conservar 30 conexiones ociosas por proceso: evaluar el presupuesto de
conexiones y memoria en el servidor definitivo antes de escalar procesos.

## Entrega 301: lectura acotada de perfiles y órdenes

Ejecutar desde `backend`:

```sh
pytest tests/test_rider_read_graphs.py -q
```

Los 17 casos SQLite comparan las respuestas completas con entidades
administrativas, precios y bonos congelados; cuentan consultas con y sin
vehículo, comprueban errores de propietario y verifican que cambios confirmados
desde otra sesión actualicen las revisiones incluso con entidades antiguas en
memoria. El lector administrativo de notas y propietario sigue disponible.

Con `TEST_DATABASE_URL` hacia una base PostgreSQL `test_*`, ejecutar también
`pytest tests/test_rider_read_graphs_postgresql.py -q`. Sus siete casos incluyen
HTTP con JWT real y esquemas desechables. Sin esa configuración los casos se
omiten localmente; el CI debe ejecutarlos realmente, sin omisiones.

El ensayo de capacidad mantiene 50 cuentas, 900 segundos y p95 máximo de un
segundo. No se cambian la cadencia, las cuotas ni la duración de sesiones.
Ver CAPACIDAD_LECTURAS_301.md para el alcance de los contadores de consultas.
# Ensayo combinado de la entrega 302

En un laboratorio exclusivo y marcado, ya iniciado con `local_test.py`, ejecutar:

```bash
mkdir -p evidencia-302
python scripts/business_worker_capacity.py run --output-dir evidencia-302/medicion --revision "$SOURCE_REVISION" --wait-request-window --restore-laboratory
image=$(python -c "from scripts.recovery import Recovery; from scripts.local_read_benchmark import verify_target; print(verify_target(Recovery()))")
python scripts/business_worker_capacity.py review evidencia-302/medicion --expected-revision "$SOURCE_REVISION" --expected-image "$image" --output evidencia-302/revision.json
```

`SOURCE_REVISION` debe ser el SHA completo que se está ejecutando. El resultado
se vincula también a la imagen inspeccionada y al hash del perfil acordado.
Se necesitan al menos 15 minutos de medición, además de preparación y limpieza.
El ensayo anterior `business_capacity.py` se mantiene separado para comparar.
No iniciar otro consumidor `capacity-worker` en el mismo laboratorio durante
la prueba. Los diagnósticos `.private` permanecen fuera de los artefactos públicos.
Ante una limpieza incierta, conservar el laboratorio y la evidencia para revisar.

En `/manager/admin/acceptance`, iniciar una ronda por responsable, dispositivo y
navegador. Descargar el recorrido para coordinar los 15 casos y conservar los
JSON originales para consolidarlos en `/manager/admin/review`. Ninguna descarga,
importación ni declaración acredita aprobación humana o capacidad productiva.

La carga combinada requiere uso exclusivo del laboratorio marcado: conserva un dump privado, rechaza cambios ajenos y restaura la base inicial sin desactivar triggers históricos. No se ejecuta sobre producción.

## Plan de capacidad compartido (303)

En `/manager/admin/acceptance`, «Preparar prueba de capacidad» abre el modal del plan. La descarga Markdown describe las dos referencias y la repetición pendiente en el servidor definitivo; no incluye datos de la ronda ni resultados medidos. Conserva el JSON privado de aceptación para revisar incidencias por separado. La mezcla acordada y la referencia de lecturas deben conservar participantes, duración, cadencia GPS y objetivo compatibles.


### Entrega 304: revisar el resumen de capacidad

En `/manager/admin/review`, Gerente o Superadmin puede leer `public-summary.json` del artefacto **business-worker-capacity** del CI de la revisión probada. Indica ese SHA completo antes de seleccionar el archivo. El panel no carga el archivo al servidor, no autentica su procedencia ni recalcula las muestras; conserva el resultado desfavorable y la peor ráfaga cuando existan.

Para generar el resumen junto al informe completo en un laboratorio autorizado, usa el verificador habitual con `--public-output ruta/public-summary.json`. Conserva `--expected-revision`, `--expected-image` y `--output` del informe completo. El destino adicional debe ser distinto y estar fuera del directorio de mediciones. Si la referencia no se cumple, el resumen se conserva y el comando sigue rechazando la aprobación.

Comprueba lectura y descarga, comparación con SHA conocido, resultado desfavorable, retirada confirmada y cambio de cuenta. Los errores aparecen en un modal central, sin mostrar el nombre ni el contenido privado del archivo. La descarga comparte solo el agregado permitido y muestra un aviso informativo inferior derecho. No uses los agregados sintéticos de las pruebas de interfaz como si fueran mediciones reales: los resultados del navegador los identifican expresamente.
