# Avance del sistema después de la entrega 199

El avance verificable hacia producción conserva **22 de 35 criterios cerrados:
63% completado y 37% pendiente**. Se mantiene la misma escala de las auditorías
anteriores. Las mejoras técnicas y pruebas adicionales refuerzan los criterios
existentes; no sustituyen la aceptación humana ni la infraestructura pendiente.

| Frente | Criterios cerrados | Avance | Pendiente | Qué falta cerrar |
| --- | --- | --- | --- | --- |
| Operación: órdenes, entregas y turnos | 3/4 | 75% | 25% | Aceptación completa por responsables con cuentas reales |
| Frontend | 3/4 | 75% | 25% | Validación en dispositivos y navegadores habituales |
| Finanzas USD/VES, cobros y devoluciones | 3/4 | 75% | 25% | Aceptación administrativa y conciliación de casos reales |
| Seguridad | 3/4 | 75% | 25% | Secretos, TLS y configuración del entorno productivo |
| CI y procedimiento de publicación verificable | 4/4 | 100% | 0% | Procedimiento comprobado; cada nueva publicación se coteja por separado |
| Copias y recuperación | 2/3 | 67% | 33% | Ensayar recuperación en infraestructura definitiva y acordar RPO/RTO |
| Rendimiento y capacidad | 2/4 | 50% | 50% | Carga y SLO aceptados por el negocio; hardware final y ensayo representativo |
| Infraestructura de producción | 1/5 | 20% | 80% | Servidor/dominio, TLS y secretos, staging y monitoreo operativo |
| Proveedores externos que se habiliten | 1/3 | 33% | 67% | Configuración real y homologación completa con evidencia del resultado |

## Mejoras técnicas de la 199

- PATCH/DELETE de metadatos condicionados a una revisión del estado operativo bajo bloqueo de fila.
- Conflictos tipados: consulta explícita y descarte del borrador antes de una nueva acción; no se repite la operación.
- Revalidación de cuenta, rol y sesión después de esperar el bloqueo de la zona.
- Acuses comprobados contra identidad, campos y revisión; eliminación conserva la revisión retirada.
- Tarifas USD y factores de bonos conservan sus revisiones independientes. Sin migraciones ni nuevas dependencias.
- Publicación y CI de la 198 cotejados previamente (main 6af3b265, CI 50676859503, 17 trabajos correctos).

La revisión representa contenido, no un contador de eventos: volver al mismo estado produce la misma revisión. No ofrece idempotencia persistente. Los endpoints anteriores conservan compatibilidad; las garantías condicionales requieren clientes que usen /metadata e If-Match. El cliente actualizado no retrocede a escrituras antiguas si el servidor no ofrece el contrato.

Siguen pendientes aceptación humana, servidor/dominio, secretos/TLS, homologación de proveedores, SLO y RPO/RTO finales. El CI y publicación de cada nueva integración se informan por separado; no se consideran terminados por anticipado.
