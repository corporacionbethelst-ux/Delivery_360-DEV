# Entrega 186 — propiedad Redis conservada hasta el cierre del trabajador

La 185 se verificó primero: main `0844913`, CI 50053617755 con sus 17 jobs
aprobados, digests publicados, inventarios AMD64/ARM64 de 73 paquetes coincidentes
con el lock auditado y ambas exportaciones GHA completadas.

## Fallo reproducido y comportamiento

El adaptador síncrono ya retiraba las admisiones y dejaba cerrar el cliente al
último hilo reservado. Sin embargo, su contexto borraba el propietario y liberaba
el bloqueo antes de ese cierre. Otra llamada podía consumir cuota local o abrir
un segundo propietario mientras el anterior seguía activo. Una prueba conservada
falla con el código anterior al observar esa pérdida de propiedad.

Ahora el contexto registra una notificación única que solo se ejecuta después
del cierre real exitoso. Conserva el adaptador retirado y el bloqueo mientras
quedan reservas o se está cerrando el transporte. Todas las estrategias, incluida
la desconocida, rechazan entonces sin IO nuevo ni crédito local. Las respuestas
tardías siguen rechazadas y sus posibles débitos permanecen en Redis.

Se conserva la semántica síncrona anterior: con reservas activas, el contexto
inicia el retiro y puede retornar antes del cierre; el último hilo admitido
completa la limpieza. No se añade una espera de drenaje al bucle HTTP ni un hilo
de limpieza. HTTP mantiene su presupuesto local o su cliente asíncrono separado.
El cierre sin reservas sigue siendo síncrono. Solo después de completar el cierre
se libera la propiedad y puede abrirse otra sesión.

La notificación funciona también si el cliente ya se cerró directamente antes de
terminar el contexto. No se sustituye un propietario registrado ni se notifica dos
veces ante cierres concurrentes. Un fallo del cierre conserva la barrera retirada
y se propaga al llamante que ejecuta ese cierre; si ocurre en el último trabajador
después de retornar el contexto, se observa en el resultado de ese trabajador.
Un cierre posterior observa el fallo previo sin reintentar el transporte. El
operador debe resolver el fallo y reiniciar el propietario/proceso; no se declara
recuperación transparente ni se promete un plazo absoluto para el cierre nativo.

## Validación y evidencia de las imágenes

21 contratos nuevos cubren tres estrategias, fin de contexto sin bloqueo adicional,
retención durante el cierre, errores ordinarios y BaseException, errores del
cuerpo, ocho trabajadores finales, cierres concurrentes, notificación tardía,
contextos deshabilitados y separación HTTP. Tres casos con Redis real verifican
un débito confirmado y una denegación real desde un cliente independiente, sin
replay ni devolución de cuota. Los 46 contratos síncronos y los 18 asíncronos
anteriores se conservan.

Un auxiliar CLI exige autorización explícita de ensayo y Redis aislado en base 15;
rechaza destinos remotos, credenciales y parámetros adicionales. Retiene el ACK
y el cierre únicamente mediante un proxy de pruebas que delega al cliente nativo,
conservando sus métodos y destructor originales. No usa SQL ni FLUSHDB y limpia
solo su prefijo aleatorio. Sus 14 contratos rechazan resultados incompletos,
conteos optimistas, procesos vivos, SIGKILL/OOM, reinicios y permisos incorrectos.

El CI ejecuta ese auxiliar en un trabajador de cada imagen AMD64, base y con SDK:
seis casos nativos en total, usuario 10001, raíz de solo lectura, capacidades
retiradas y no-new-privileges. Un artefacto separado conserva el informe limitado
y hechos Docker filtrados para enlazarlo a la imagen auditada, sin variables de
entorno ni textos privados de errores. Se mantienen intactos los 66 HTTP y cuatro
apagados de API de la 185, y todos los escenarios anteriores.

Antes de integrar el commit exacto se requieren 4.691 backend más las dos
omisiones previstas de SDK opcionales, 564 controles tempranos, 4.384 frontend en
192 suites y 283 herramientas, además de las verificaciones funcionales,
recuperación, cobertura, seguridad, inventarios y revisión visual conservadas.

## Alcance

No cambian los tres scripts Lua, límites, claves, plazos de IO, reintentos,
configuración predeterminada, cierre asíncrono 185, frontend, dinero, OTP, rutas,
dependencias ni esquema. La causa de la intermitencia numérica anterior de Redis
continúa sin confirmarse. No se activa Redis fuera del laboratorio ni se despliega
la aplicación. Persisten SLO/hardware, infraestructura, alertas y aceptación:
rendimiento 2/4 y global 22/35 sin certificar producción.
