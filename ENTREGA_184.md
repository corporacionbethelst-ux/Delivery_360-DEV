# Entrega 184 — Redis compartido real, privacidad y evidencia de fallos

La comprobación de la 183 se inicia primero contra main `c94e4cd` y su ejecución
49960818915. Mientras termina esa publicación, la 184 se prepara en una rama
aislada. Antes de integrarla deben quedar verificados el CI de main,
los digests e inventarios publicados AMD64/ARM64 y las exportaciones de caché de
la 183. La preparación local no se presenta como cierre de esa publicación.

## Avisos de cuotas con datos mínimos

Se reproduce con ASGI un aviso que incluía identificador, IP y ruta arbitraria.
El middleware conserva la decisión y registra únicamente política estable,
cuota, ventana y espera normalizada. Ocho contratos comprueban las políticas de
autenticación, órdenes, telemetría y rutas desconocidas, con JWT sintéticos.
Conservan identificador usado por el presupuesto, cuerpo, cabeceras y ausencia
de dispatch tras un 429. Esta corrección se limita al aviso del middleware;
no afirma anonimizar los logs de acceso, auditoría u otros componentes.

## Dos procesos reales de API sobre Redis

El CI añade dos API independientes de la misma imagen backend, en puertos
loopback 8074/8075, con UID 10001, filesystem de solo lectura, capacidades
retiradas y no-new-privileges. Comparten la base 15 de su Redis temporal. La API
anterior, el smoke, las métricas de contraseñas y sus controles se conservan.

El lector requiere dos URLs loopback con puertos explícitos distintos y
`--allow-isolated-rate-test`. Solo envía cuerpos JSON deliberadamente incompletos
(`{`), sin credenciales ni instrucciones de negocio válidas. Omite proxies,
redirecciones y reintentos de cuota; acota cuerpos a 256 KiB y cada fase del
transporte a cuatro segundos. No promete un plazo total ante un servidor lento.

1. Redis disponible: cinco llamadas alternadas entre API reciben 422 y restantes
   4/3/2/1/0; la siguiente de cada API recibe 429. Los resets deben coincidir.
2. Redis detenido: login y registro rechazan en ambas API con 429/Retry-After 1.
   Registro no se gastó antes: un fallback local no puede aparentar este resultado.
   Readiness es 503; liveness y las métricas siguen disponibles.
3. Redis recuperado: sin reiniciar API, la política nueva de recuperación de
   contraseña comparte dos admisiones 422 y rechaza las siguientes de ambas API.
   No afirma conservar una cuota anterior si Redis pierde su contenido.

Son 33 solicitudes por perfil: 18 GET de salud/métricas y 15 POST inválidos.
Base y SDK opcionales suman cuatro procesos, seis informes, 66 solicitudes,
14 validaciones rechazadas con 422 y 16 rechazos de cuota. Capturas Docker
filtradas antes/después comprueban dos IDs y PIDs distintos, misma imagen,
arranque y PID conservados, cero reinicios, loopback y restricciones. No capturan
variables de entorno. La tabla `users` permanece ausente: no se migra ni se
preparan cuentas. Solo se retiran los contenedores propios del ensayo.

Los 27 contratos del lector incluyen TCP real, cuotas independientes detectadas,
fallback durante caída, recuperación, protocolo, respuestas incoherentes,
proxies/redirecciones, cuerpos acotados, ausencia de reintentos, salida sin
datos privados y rechazo de procesos duplicados/reiniciados o restricciones
debilitadas. Se mantienen los contratos anteriores del lector de métricas.

## Diagnóstico del modelo numérico Redis

La incidencia intermitente de la 183 sigue sin causa confirmada. Un auxiliar
exclusivo de pruebas conserva EVAL, TIME controlado, argumentos, respuestas y
excepciones originales, con una sola llamada y sin cambiar plazos. Retiene
únicamente la última observación: reloj sintético, duración, coincidencia de
hasta dos loops y cuatro campos enteros/tipos o el tipo de excepción. No retiene
claves, scripts, miembros, mensajes de error ni valores no enteros.

Los seis modelos de 150 pasos conservan sus expectativas; el diagnóstico se
añade al mensaje de la igualdad. Siete casos comprueban forwarding, identidad de
excepción/cancelación, límites y privacidad. No se presenta como reparación de
una causa que no se logró confirmar.

## Validación e integración

Local: 33 contratos de privacidad/observación/cuotas anteriores, 525 controles
tempranos nativos en 86,31 s y 261 herramientas aprobados. Mypy, formato y lint
de los 243 archivos de aplicación aprobados. Dos procesos reales con Python
3.11.17 y Redis 7.4.12 pasaron las tres fases y 33 solicitudes, sin reinicios:
tabla de usuarios ausente, cero esquemas temporales y cero claves al limpiar.
Los servicios temporales se detuvieron. La ejecución nativa no acredita las
restricciones Docker, que deben verificarse en las imágenes reales del CI.

Antes de integrar el commit exacto se exigen 4.652 backend más las dos omisiones
previstas de SDK opcionales, 525 controles tempranos, 4.384 frontend/192 suites,
261 herramientas, los dos nuevos artefactos HTTP y todos los controles anteriores:
28 escenarios funcionales, 400/1.300 lecturas, 1.350 operaciones mixtas de
50 cuentas, restauración de 52 tablas/181 filas/cuatro documentos, cobertura,
seguridad, inventarios de ambas arquitecturas y revisión visual.

Las cuotas, scripts Lua, clientes, plazos, modo predeterminado, rutas, finanzas,
OTP, esquema, dependencias y frontend permanecen. La única modificación de
aplicación es el aviso de cuota. No se activa Redis fuera del ensayo ni se
despliega la aplicación. Continúan infraestructura, SLO/hardware, integración
de monitoreo y aceptación: rendimiento 2/4 y global 22/35 sin certificar
capacidad productiva. Ver REDIS_LIMITES_HTTP.md.
