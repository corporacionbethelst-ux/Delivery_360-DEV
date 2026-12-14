# Entrega 175 — admisión HTTP asíncrona y atómica en Redis

La preparación anterior conservaba adaptadores Redis síncronos con decisiones
separadas de lectura/escritura. El middleware HTTP dispone ahora de una ruta
asíncrona opcional para su ventana deslizante, con una única operación Lua
atómica, reloj de Redis y un miembro aleatorio por petición. Dos procesos que
comparten identidad y política consumen el mismo presupuesto, incluso si llegan
peticiones con la misma marca temporal.

`RATE_LIMIT_REDIS_ENABLED=false` conserva el presupuesto local por defecto.
La opción se transmite al contenedor del Compose de desarrollo; el cliente
asíncrono se crea y cierra dentro del ciclo de vida de la aplicación. Al activarla,
Redis requiere permisos EVAL/TIME y las operaciones de sorted sets/expiración.
No realiza conexiones al importar módulos, migraciones ni limpieza global.

La admisión Redis admite hasta 64 operaciones pendientes por proceso y tiene un
plazo de 250 ms. Saturación, caída, respuesta inválida o resultado incierto
rechazan la petición con el contrato HTTP 429 existente y Retry-After 1. No se
reintenta la escritura ni se permite una segunda cuota local. La cancelación se
propaga y libera la reserva; Redis puede haber contabilizado una petición cuya
respuesta se perdió. El servicio exige Redis disponible cuando la opción está
activada. Apagar/encender el modo reinicia la frontera de presupuesto: no hay
traspaso de consumos local/Redis.

Las claves contienen una huella de identidad, límite y ventana, sin guardar el
identificador original. Solo se retienen los eventos admitidos y la clave caduca
tras el último evento vigente; los rechazos no renuevan su expiración. Las
cuotas, agrupación de rutas, exenciones, CORS, JWT y respuesta pública se conservan.
Las estrategias fijas/token de los adaptadores síncronos antiguos permanecen
separadas; este bloque no declara su migración.

Añade 46 contratos, incluidos siete con Redis real seleccionado expresamente en
loopback/base 15 y claves exclusivas por prueba. Se conservan los anteriores:
se requieren 4.444 backend y 341 controles tempranos, además de 4.323 frontend,
171 herramientas y todos los escenarios, recuperación y controles de imágenes.

La publicación 174 queda cerrada con main CI49179988688 aprobado, imágenes por
digest, inventarios AMD64/ARM64 de 73 paquetes y exportaciones GHA verificadas.
Rendimiento sigue en 2/4 (50%) y el cuadro global en 22/35 (~63%). Esta entrega
no sustituye carga sostenida, SLO de negocio, hardware definitivo ni aceptación.
Véase REDIS_LIMITES_HTTP.md para activación y límites operativos. Sin despliegue.

La primera ejecución aprobó las 4.444 pruebas, pero consumió el presupuesto de
45 minutos al subir cobertura a un servicio externo sin token. El trabajo backend
dispone ahora de 60 minutos, conserva su XML como artefacto de GitHub y limita a
dos minutos la subida opcional a Codecov. Esta conserva su carácter no bloqueante;
ninguna prueba o condición de admisión de la suite se omite.
