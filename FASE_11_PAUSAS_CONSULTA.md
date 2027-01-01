# Fase 11: pausas de lectura y cabeceras de recuperación

Base: fase 10 PR #504, main 68c35ee70e9cf4d5057d6ab7d6e83b582f28b147.
El CI y la publicación previa se verifican antes de integrar. El cierre del PR
registra fuente, resultados, artefactos e integración efectivos.

## Problema y alcance

Las consultas podían repetirse manualmente durante el plazo Retry-After de una
respuesta 429. Además, las respuestas tempranas del limitador quedaban fuera de
CORS, por lo que un navegador de otro origen no podía leer ese plazo.

CORS y las cabeceras de seguridad ahora envuelven también al limitador temprano.
Se exponen Retry-After y Date junto a las cabeceras existentes. No se amplían
orígenes, métodos, permisos ni cuotas; el grupo de órdenes conserva 30 intentos
por 60 segundos. Los preflights siguen sin consumir intentos; los GET sí cuentan.
Una configuración explícita de exposición continúa prevaleciendo sobre defaults.

## Órdenes y exportaciones

Gerencia, Operador y Repartidor muestran una pausa tras 429 o un 503 con plazo
válido. Admite segundos enteros de 0 a 2.147.483.647 o fecha HTTP canónica IMF,
sin enteros desbordados, fechas ambiguas ni lectura del cuerpo privado del error.

Una fecha utiliza Date del servidor si es válida; en su ausencia usa el reloj de
recepción del navegador como referencia. No acredita sincronización de relojes.
El plazo aceptado se convierte una vez a tiempo monotónico: cambiar el reloj
civil no lo acorta. Se cuenta con ticks de un segundo, sin programar temporizadores
gigantes. Un 429 sin referencia válida conserva una pausa mínima de un segundo;
un 503 sin referencia válida conserva la recuperación manual previa sin inventar
una espera. No se usan otros códigos HTTP ni datos arbitrarios del cuerpo.

Las lecturas de órdenes y sus exportaciones quedan bloqueadas durante la pausa,
también desde callbacks capturados antes de pintarla. Caducar el contador solo
habilita una nueva acción explícita: no consulta ni descarga automáticamente.
Tras un fallo de lectura se sigue exigiendo confirmar la consulta antes de operar.
Una exportación limitada mantiene su página confirmada y no descarga un parcial.

La pausa pertenece a su montaje y generación de credenciales. Salir o cambiar
credenciales retira su temporizador; una respuesta antigua no impone un plazo
a una consulta nueva. No es una reserva global del servidor ni se persiste al
recargar/cambiar de sesión. El backend conserva la autoridad sobre cada solicitud.

Los errores usan el modal central existente. El contador es un estado visible
adaptable; no anuncia cada segundo ni ofrece un botón que borre el plazo.
Se mantienen cancelación de lecturas, plazo total de 30 segundos, filtros,
precios exactos, avisos y protección de descargas de la fase 10.

## Verificación

- ASGI real: 429 temprano, origen permitido/rechazado, preflight sin intento,
  GET con cuota intacta, exposición de Retry-After/Date en 503 y overrides CORS.
- Parser y reloj: fechas canónicas, desfase de reloj, AxiosHeaders/plain headers,
  datos inválidos/privados, límites, plazo largo sin overflow, cambios de
  credenciales/montaje y callbacks retirados.
- Hooks: pausa tras lectura/corrección/exportación, callbacks anteriores que
  intentan reenviar, caducidad sin solicitud y recuperación explícita.
- Navegador de producción con API simulada: 4/3/3 controles nuevos y siete capturas
  para Gerencia/Operador/Repartidor. Comprueba deltas/fechas expuestas en XHR,
  controles bloqueados, datos anteriores, expiración sin GET/CSV, referencia
  inválida privada y exportación manual tras esperar. Conserva 6/5/5 controles
  y nueve capturas de cancelación anteriores.

Se conservan los cincuenta escenarios nativos, guías/evidencias, perfiles SDK y
ambos ensayos de 50 repartidores/900 s; 15 órdenes y 30 tareas SLA en el combinado,
p95 global por endpoint <= 1000 ms. No se amplían timeouts ni reducen umbrales.

Preparación verificada: 23/35 (66%), doce pendientes: tres aceptaciones locales
y nueve criterios de entorno/proveedores. No hay servidor/dominio; RPO/RTO y
canales/SMTP requieren decisión. El código no concede aceptación ni despliegue.
Base USD/VES-BCV, cobros manuales y devoluciones a moneda/tasa original se conservan.
Ver AVANCE_FASE_11.md. El entorno local se informa según la comprobación efectiva.
