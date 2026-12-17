# Entrega 185 — retirada y cierre seguro del propietario Redis asíncrono

La publicación 184 quedó verificada antes de preparar esta entrega: main
`05060e9`, CI 49972546095 aprobado en sus 17 jobs, digests inmutables de backend
y frontend, inventarios publicados AMD64/ARM64 de 73 paquetes coincidentes con
el lock auditado y ambas exportaciones de caché GHA completadas.

## Retirada, drenaje y propiedad

Se reprodujo un cierre que desconectaba el cliente con un EVAL aún activo y
retiraba inmediatamente el adaptador, permitiendo consumir un presupuesto local
durante la limpieza. La sesión ahora retira primero la admisión, conserva el
propietario y espera sus reservas antes de cerrar el cliente una sola vez.

Las tres estrategias y las llamadas de estrategia desconocida rechazan durante
la retirada sin IO nuevo ni crédito local. Una respuesta positiva que llega
después de retirar el adaptador no autoriza trabajo de negocio; su posible débito
permanece en Redis. Se conservan validación, scripts Lua, claves, políticas,
64 reservas y plazo asíncrono predeterminado de 250 ms.

Cancelar al propietario, incluso repetidamente durante el drenaje o cierre del
cliente, no cancela la limpieza propia: esta se conserva y se espera antes de
propagar la cancelación. No queda una tarea de limpieza abandonada al regresar
el contexto. Cancelar la petición sí conserva su semántica anterior y libera su
reserva al terminar EVAL. El cierre no reintenta ni devuelve créditos.

Si el cierre del cliente falla o se cancela internamente, se propaga ese fallo y
se mantiene el propietario retirado. No se declara una limpieza exitosa ni se
habilita un fallback local. El operador debe resolver el fallo y reiniciar el
propietario/proceso; no se promete recuperación transparente en ese estado.
El modo local predeterminado y la retirada de un propietario cerrado correctamente
se conservan. Otro propietario no sustituye una sesión mientras drena.

La espera utiliza un evento de reservas, sin sondeo ni cola de nuevas admisiones.
El drenaje depende de la terminación/cancelación de las operaciones ya admitidas;
el cierre de la biblioteca no se presenta como un plazo absoluto independiente.
El adaptador sigue siendo propiedad de un único event loop.

## Pruebas de concurrencia y Redis real

Los 18 contratos nuevos cubren las tres estrategias, bloqueo previo a IO,
confirmación tardía, petición cancelada, timeout, cancelación inicial y repetida
del propietario, cancelación durante `aclose`, errores de limpieza y sustitución
concurrente. La reproducción anterior falla antes de modificar la aplicación.

Tres casos con Redis real demuestran un débito confirmado antes de pausar el ACK,
retirada sin replay y rechazo desde un cliente independiente. Se comprueba la
respuesta real del segundo EVAL, evitando confundir un error de transporte con
un rechazo de cuota. Usan base 15 de loopback y prefijos exclusivos; conservan
las expectativas y casos anteriores. El plazo de 2 s se usa solo para coordinar
el ACK sintético dentro del rango que ya admite el constructor; el predeterminado
de producción continúa en 250 ms.

## Apagado real de las imágenes

Se conservan las seis fases/informes y 66 solicitudes HTTP de la 184. Después de
verificar procesos y restricciones, el CI envía SIGTERM a las dos API de cada
perfil, sin reinicios. Un artefacto separado enlaza sus IDs, imagen y arranque
con los hechos anteriores y comprueba PID cero, proceso detenido, ausencia de
OOM/error del runtime y marcadores de aplicación y servidor finalizados.

Se aceptan salida 0 o 143 únicamente junto con ambos marcadores de apagado:
Uvicorn puede propagar SIGTERM después de finalizar correctamente. SIGKILL/137,
otros códigos, reinicios, procesos diferentes o marcadores incompletos fallan.
No se guardan variables de entorno ni mensajes privados del runtime.
Los ocho contratos nuevos del verificador cubren esos falsos positivos.

## Alcance y criterios

La entrega conserva frontend, dinero, OTP, rutas, esquema, dependencias, límites,
lectores e informes anteriores y el diagnóstico de intermitencia numérica de
Redis. No se declara resuelta aquella causa sin confirmar. La única modificación
de aplicación es el ciclo de retirada/cierre del cliente Redis opcional.

Antes de integrar el commit exacto se exigen 4.670 backend más las dos omisiones
previstas de SDK opcionales, 543 controles tempranos, 4.384 frontend/192 suites,
269 herramientas, cuatro apagados reales verificados y todos los controles
anteriores: 28 escenarios, 400/1.300 lecturas y 1.350 operaciones mixtas de
50 cuentas, recuperación de 52 tablas/181 filas/cuatro documentos, cobertura,
seguridad, inventarios de ambas arquitecturas y revisión visual.

No se activa Redis fuera del laboratorio ni se despliega la aplicación. Continúan
SLO/hardware, infraestructura, monitoreo/alertas y aceptación. Rendimiento 2/4 y
global 22/35 se conservan sin certificar producción. Ver REDIS_LIMITES_HTTP.md.
