# Avance de la entrega 315

Se refuerza la edición de órdenes: confirmación central antes del PATCH,
aislamiento por cuenta/sesión/ruta, recordatorio mínimo ante resultado incierto,
validación del comprobante y consulta sin sobrescribir el borrador. La adopción
de la versión consultada es explícita. Se conservan precios exactos, conflicto
412, cobros bloqueados y datos del cliente de solo lectura.

| Frente | Verificado | Avance | Pendiente |
|---|---:|---:|---:|
| Operación | 3/4 | 75% | 25% |
| Frontend | 3/4 | 75% | 25% |
| Finanzas USD/VES | 3/4 | 75% | 25% |
| Seguridad | 3/4 | 75% | 25% |
| CI y publicación verificable | 4/4 | 100% | 0% |
| Copias y recuperación | 2/3 | 67% | 33% |
| Rendimiento y capacidad | 3/4 | 75% | 25% |
| Infraestructura productiva | 1/5 | 20% | 80% |
| Proveedores habilitados | 1/3 | 33% | 67% |

**Total: 23/35 (66%); doce criterios pendientes.** Tres aceptaciones de los
responsables, siete criterios del entorno definitivo y dos de proveedores.
Las pruebas automáticas y la mejora del formulario no sustituyen la aceptación
humana, el servidor/dominio/TLS/secretos, el monitoreo y la recuperación del entorno
final, la prueba de capacidad en ese hardware ni las integraciones reales.

La publicación de la 314 fue verificada con sus 19 trabajos y artefactos de
imágenes/inventarios. La publicación propia de la 315 se registra separadamente
después de integrar main. No se presenta una ejecución pendiente como aprobada.
El ensayo de referencia conserva 50 repartidores, 900 segundos y 15 ciclos de
órdenes con workers; un p95 global aprobado no garantiza cada intervalo de GPS,
ni acredita la capacidad del futuro servidor productivo.
