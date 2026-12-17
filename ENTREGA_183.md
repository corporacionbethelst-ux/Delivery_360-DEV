# Entrega 183 — trabajo de contraseñas observable sin consumir capacidad

La entrega 182 quedó verificada antes de editar: main `24a85e9`, CI 49928839501
aprobado en sus 17 jobs, imágenes publicadas por digest inmutable, inventarios
AMD64/ARM64 de 73 paquetes coincidentes con el lock auditado y ambas exportaciones
GHA completadas. El PR #424 conserva el cierre de esa publicación.

## Monitoreo y protección de datos

El pool de contraseñas conserva el snapshot anterior de cuatro campos. Añade una
copia independiente con ocupación y cinco contadores de ciclo de vida. Todos se
leen y actualizan bajo el mismo bloqueo: una lectura nunca mezcla una admisión
con una liberación posterior. La identidad del resultado, las excepciones, la
capacidad, HTTP 503/Retry-After y la cancelación de trabajos permanecen iguales.

Una reserva retirada antes de empezar se distingue de un trabajo que termina
con excepción. Cancelar una petición con CPU todavía activa no anuncia liberación
ni finalización prematura. Verificar una contraseña incorrecta devuelve `False`
y cuenta como CPU completada, sin inventar un fallo de autenticación o SQL.

Prometheus recibe cuatro gauges y cinco counters, sin etiquetas de cuenta, IP,
credenciales ni mensajes privados. Los colectores son locales a cada respuesta;
no se registran globalmente ni se ejecuta trabajo para observar el pool. Se
conservan las métricas anteriores y se añade `Cache-Control: no-store`.

## HTTP real y comprobaciones requeridas

El lector de laboratorio usa solo GET `/metrics` de loopback con puerto explícito.
No usa autorización, proxies, redirecciones ni reintentos. Verifica nueve familias
exactas, tipos, cardinalidad, ocupación y contabilidad de reservas, cuerpo acotado
y valores enteros finitos. Sus fallos no reflejan respuestas ni detalles privados.
El CI añade dos comandos al smoke de cada imagen backend: con Redis disponible
y tras detenerlo. Son cuatro observaciones reales sin iniciar contenedores locales
originales, migrar datos, introducir credenciales o hacer escrituras de negocio.

Los 21 casos nuevos de backend comprueban CPU real, hashing/verificación,
excepciones/BaseException, saturación, cancelación antes y después del inicio,
cola real de AnyIO, múltiples event loops, snapshots independientes y ASGI bajo
carga. Junto con los anteriores del pool, sobrecarga y métricas locales, pasaron
66 casos locales. Los 14 contratos del lector incluyen HTTP real, rechazo de
redirección/proxy, límites, esquema/tipos, incoherencias y salida sin secretos.

Antes de integrar se exige el CI del commit exacto: 4.637 backend y únicamente
dos omisiones previstas de SDK opcionales, 510 controles tempranos, 4.384 frontend
en 192 suites y 234 herramientas. Se mantienen los 28 escenarios reales,
400/1.300 lecturas y 1.350 operaciones mixtas de 50 cuentas, recuperación de
52 tablas/181 filas/cuatro documentos, cobertura, seguridad, revisión visual e
inventarios reales AMD64/ARM64. Los comandos añadidos se verifican también en
los logs originales de ambos jobs de imágenes; no basta con aprobar el parser.

## Concurrencia verificable del auxiliar de pruebas

Se reprodujo un bloqueo previo: cerrar una reserva anidada esperaba a que todo
el pool llegara a cero, aunque sus compañeros seguían retenidos por el contexto
exterior. La prueba nueva con dos trabajadores falla con el auxiliar anterior y
pasa al esperar únicamente la liberación de la reserva propia. El auxiliar exige
además que el worker haya terminado correctamente, evitando ocultar una expiración
como limpieza exitosa. Se conservan los cuerpos, acciones, aserciones y plazos de
los casos anteriores; no se omiten ni se relajan pruebas. Los 66 casos relacionados
pasaron con esta corrección. Lint, formato y mypy de los 243 archivos de aplicación
se ejecutaron localmente antes de publicar el commit corregido. El colector nuevo
implementa explícitamente el contrato nominal de Prometheus.

## Alcance

No cambia frontend, rutas, esquema, dependencias, permisos, dinero, OTP ni cuotas.
Conserva los casos y aserciones anteriores. Corrige únicamente la espera del
auxiliar de workers de las pruebas, manteniendo sus plazos y exigiendo que el
worker termine correctamente. No cambia clientes Redis, fixtures de carga ni
los scripts de respaldo. Cambia únicamente instrumentación del pool y respuesta de métricas,
con los ensayos y documentación asociados. Ver MONITOREO_CONTRASENAS.md para
interpretación, límites y consultas operativas.

Los números son por proceso; no confirman éxito HTTP, autenticación o transacción.
Siguen SLO, hardware definitivo, alertas operativas y aceptación. No se habilita
infraestructura ni se certifica producción. Rendimiento 2/4 y global 22/35 se
mantienen hasta cerrar sus evidencias externas.
