# Diagnóstico operativo local de Delivery360

`python scripts/operational_snapshot.py --base-url http://127.0.0.1:8073`

El comando observa una API local mediante tres GET consecutivos: `/health/live`,
`/health/ready` y `/metrics`. No recibe credenciales ni acepta destinos remotos.
Tampoco sigue redirecciones, usa proxies del entorno o reintenta solicitudes. Exige HTTP
con puerto explícito en `localhost` o `127.0.0.1`; cada petición usa un timeout de I/O de
cuatro segundos y cada respuesta un máximo de 256 KiB. Este timeout limita una
espera de transporte, no garantiza un plazo total frente a un flujo continuo. No escribe datos de negocio.
La consulta de readiness sí ejecuta las comprobaciones existentes de PostgreSQL y
Redis: este comando no debe confundirse con la lectura sin IO de los gauges.

El informe JSON contiene únicamente campos permitidos: versión, alcance, salud,
checks booleanos de dependencias, estado, señales y las nueve series del pool de
contraseñas y once de Redis. No devuelve URL, cabeceras, cuerpos arbitrarios,
identificadores, claves, mensajes privados ni las demás métricas del proceso.
Los JSON de salud con claves duplicadas o checks no booleanos se rechazan.
Readiness debe coincidir con el status HTTP y ambas dependencias.

## Interpretación

| Observación | Significado y actuación |
| --- | --- |
| `state=ready` | Readiness observada con HTTP 200 y ambas dependencias disponibles. No certifica aceptación de negocio ni capacidad productiva. |
| `state=not_ready` | Readiness observada con HTTP 503; las señales distinguen PostgreSQL y Redis. Revisar la dependencia indicada. |
| `state=attention` | Dependencias disponibles, pero se capturó un propietario Redis retirado. Revisar el cierre y volver a observar con criterio operativo. |
| `password_capacity_in_use` | Todas las reservas del pool están ocupadas en esa lectura. No demuestra saturación sostenida ni contraseña incorrecta. |
| `redis_async_capacity_in_use` / `redis_sync_capacity_in_use` | Reservas pendientes iguales a capacidad para un propietario presente. No representa uso de conexiones Redis ni confirma una caída. |
| `redis_async_retired` | La retirada con cero pendientes puede ser cierre en curso o barrera conservada tras un fallo. No se inventa un resultado de cierre. |
| `redis_sync_retired` | Consultar `pending`, `close_started`, `close_completed` y `close_failed` juntos. Una referencia recién cerrada puede aparecer durante una lectura. |
| `redis_sync_close_failed` | El propietario conservó un fallo de cierre. Revisar el proceso; no borrar el propietario ni recrearlo automáticamente para franquear su barrera. |

Las lecturas son independientes y llevan `atomic=false`. Los estados pueden
cambiar entre peticiones; el informe no es una transacción ni una serie temporal.
Un propietario presente no prueba conectividad Redis. Los contadores de trabajo
no son resultados de autenticación, cobro, entrega ni commit SQL. El endpoint de
una API no informa otro proceso Celery. Una ocupación instantánea no activa una
alarma de saturación sostenida. No se recomienda reiniciar automáticamente por una
señal; la retirada puede corresponder a un apagado normal.

## Resultado del comando

- Código 0: se observó `state=ready`; puede contener señales informativas de ocupación.
- Código 2: el informe válido requiere atención o readiness no disponible.
- Fallo de transporte/protocolo: mensaje fijo `Operational snapshot failed`, sin
  reproducir datos del destino ni sus excepciones; no se emite un informe parcial.

`--expect-redis-down` se reserva para un ensayo controlado: permite código 0 solo
cuando readiness es 503 con PostgreSQL disponible, Redis caído y la única señal es
`redis_unavailable`. El JSON sigue diciendo `state=not_ready`. No oculta fallos de
PostgreSQL, retiro de propietarios, ocupación completa ni una recuperación
inesperada. No usar esta opción para considerar saludable una instalación.

## Ensayo de CI y pendientes

Ambas imágenes backend producen ocho informes cada una: API predeterminada
antes/durante la caída de Redis y dos API con propietario async antes/durante/después.
Son 16 informes y 48 GET adicionales, sin modificar los informes anteriores de
cuotas, lecturas de métricas, apagados o trabajadores. Los logs oficiales conservan
los JSON acotados; el cotejo debe exigir el commit exacto y las imágenes originales.

Siguen pendientes SLO, ventanas y umbrales acordados, scraping por proceso,
notificación de alarmas y aceptación en la infraestructura definitiva. Este comando
no instala Prometheus, despliega alertas, observa trabajadores ajenos ni certifica
50 repartidores en hardware productivo. Los objetivos de capacidad y recuperación
necesitan su validación independiente.
