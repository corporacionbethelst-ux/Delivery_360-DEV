# Fase 4: monitoreo y capacidad

Continuidad del PR #497 integrado en main. Este bloque añade instrumentación
privada de HTTP, un paquete de alertas probado por su motor y revisión suplementaria
de recursos. Su cierre registra CI, fuente, publicación previa e integración reales.

## Alcance

- Conteos e histogramas de las tres clases de endpoints del ensayo acordado,
  con cardinalidad fija y sin datos personales. Métricas por proceso.
- Medición al final de la respuesta, errores y cancelaciones diferenciados,
  observación de solo lectura y tolerancia a fallas del propio observador.
- Seis reglas de Prometheus, nueve escenarios y trece comprobaciones del motor:
  activación, recuperación, ausencia de datos y tráfico cero.
- promtool oficial fijado por versión y SHA-256; solo dependencia de verificación
  en CI, sin agregarlo al runtime ni activar notificaciones externas.
- Probe de métricas limitado a loopback, sin credenciales/redirecciones/reintentos,
  con límites de lectura y validación independiente del formato exportado.
- Revisión de memoria/recursos desde evidencia original de carga: contadores
  coherentes, límites desconocidos explícitos e informe con hash del origen.
- Prueba real de las métricas después del GPS existente y conservación del
  informe suplementario junto al ensayo del worker.

Consultar infrastructure/monitoring/README.md para semántica, reglas, topología
privada y límites. No se modifica el esquema HTTP ni se añaden rutas de negocio.

## Criterios que requieren infraestructura definitiva

| Criterio | Qué falta demostrar | Estado |
|---|---|---|
| infrastructure.monitoring | Destinos privados, persistencia, umbrales revisados, recepción real y recuperación de una alerta controlada | Pendiente |
| capacity.target-hardware | Repetir el ensayo acordado en el servidor definitivo y revisar recursos y margen con responsables | Pendiente |

El usuario confirmó en fase 3 que no tiene servidor ni dominio; esa dependencia
se conserva. No se instala infraestructura ni se afirma recepción de mensajes.
La aceptación de estos dos criterios sigue 0/2.

La referencia permanece: 50 repartidores simultáneos, 15 minutos, 15 ciclos de
órdenes y 30 tareas SLA con worker; p95 del cliente por endpoint <= 1 segundo
sobre todo el ensayo. Histogramas internos y alertas por ventanas no sustituyen
esa evidencia. Las referencias de memoria no son un SLA de negocio aprobado.

Cloud sigue sin arrancar. Se trabaja desde el proveedor conectado y GitHub
Actions; no se modifica la copia local, stash, respaldos, imágenes o volúmenes.
