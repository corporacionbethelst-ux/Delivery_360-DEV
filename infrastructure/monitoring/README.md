# Monitoreo privado: paquete de fase 4

Este paquete prepara observación y alertas. No instala Prometheus, no publica
puertos ni configura receptores, correo, SMS o webhooks. El usuario todavía no
tiene servidor ni dominio. Los criterios de monitoreo y hardware siguen pendientes.

## Métricas de la API

El endpoint existente /metrics conserva Cache-Control: no-store y añade:

- delivery360_operational_http_requests_total: solicitudes con etiquetas fijas
  endpoint y outcome.
- delivery360_operational_http_duration_seconds: histograma con frontera exacta
  de un segundo y las mismas etiquetas.
- delivery360_operational_http_observation_failures_total: observaciones perdidas.

Solo se seleccionan GET /api/v1/riders/me, GET /api/v1/orders/my/page,
PATCH /api/v1/riders/{UUID}/heartbeat y el POST de telemetría equivalente.
endpoint solo puede ser heartbeat, profile u owned_orders. Los cinco outcomes
son success, redirect, client_error, server_error e interrupted. No se retienen
UUID, ruta concreta, query, cuerpo, credenciales o identidad.

La medición termina al enviar el último fragmento de respuesta o al fallar.
Errores, cancelaciones y respuestas incompletas se distinguen de éxitos.
El trabajo posterior al envío no cambia el tiempo de esa respuesta enviada.
La instrumentación no consume el cuerpo entrante ni transforma mensajes o
excepciones. Una falla del observador no cambia la respuesta de negocio.
Contadores e histogramas se exportan bajo un snapshot coherente por proceso.

Estas duraciones internas no incluyen todo el viaje del cliente ni certifican
el p95 del ensayo de 15 minutos. La evidencia original de carga sigue siendo
obligatoria e independiente; no se cambian cuotas, tiempos o umbrales acordados.

## Configuración de ejemplo y topología

prometheus.example.json es un ejemplo de laboratorio para un Prometheus en el
mismo espacio de red que una API accesible en 127.0.0.1:8000. Usa /metrics,
timeout de cuatro segundos, límites de cuerpo/series/etiquetas y no sigue
redirecciones. Conserva solo familias privadas de Delivery360. No tiene destinos
de notificación y no debe copiarse a producción sin revisar su topología.

Las métricas son por proceso. Scraping de un Service balanceado entre réplicas
no permite sumar correctamente procesos ni conocer todas las muestras. En el
entorno definitivo se deben inventariar y observar los procesos individualmente.
Este paquete no activa recolección multiproceso de Gunicorn ni la certifica.

TrustedHost sigue vigente. Prometheus no admite establecer Host mediante
http_headers. La topología real debe proporcionar destinos privados cuyo hostname
esté permitido, o un proxy privado revisado. No desactivar TrustedHost ni exponer
/metrics por el ingress público para resolverlo. DNS, TLS, permisos, aislamiento,
descubrimiento de targets y persistencia se validarán con infraestructura real.

## Reglas y pruebas

rules.json contiene seis alertas: scrape ausente/caído, métricas ausentes,
errores sostenidos, menos del 95% de respuestas exitosas dentro de un segundo
interno, pérdida de observaciones y pool de contraseñas ocupado.

Las ventanas de alerta son referencias operativas para revisar, no nuevos SLA
aprobados. El umbral interno de un segundo orienta diagnóstico; no sustituye
la medición del cliente por endpoint sobre todo el ensayo.
Cero tráfico no se declara latencia sana ni provoca una alerta de lentitud.

rules.test.json contiene nueve escenarios y trece comprobaciones de activación
o recuperación. El CI verifica la configuración y ejecuta esas reglas con el
promtool oficial v3.17.0, descargado por HTTPS y verificado mediante el digest
del asset oficial fijado en promtool-lock.json antes de ejecutarlo.
La herramienta se usa solo en CI y no se incorpora a las imágenes de aplicación.

No se ejecutó una alerta hacia personas o proveedores. El responsable debe
configurar un receptor privado real y demostrar recepción y recuperación antes
de cerrar infrastructure.monitoring.

## Capacidad y recursos

scripts/capacity_headroom.py revisa el resources.json original y conserva su
hash. Reutiliza el validador existente, rechaza contadores intermedios reiniciados,
tipos inválidos o evidencia incompleta y escribe un informe nuevo privado.

Informa CPU observada (100% equivale a un núcleo), máximos y cambio de memoria,
límites reportados por Docker, presión de memoria y conexiones DB observadas.
El 80% de memoria es solo una referencia de ingeniería configurable.
Un límite desconocido o cambiante no se presenta como margen saludable.
El límite de Docker puede representar el host y no una cuota asignada.

El informe no estima núcleos faltantes, margen de CPU o capacidad de conexiones
de PostgreSQL. Crecimiento de memoria no demuestra una fuga. Incluye ventana
y sobrecarga del profiler y no certifica el hardware productivo.

El CI conserva 50 repartidores, 900 segundos, 15 órdenes y 30 tareas SLA, con
p95 del cliente por endpoint <= 1000 ms. Añade observación real de métricas al
recorrido GPS existente y un informe de memoria al ensayo combinado, sin repetir
escrituras ni reconstruir resultados.
