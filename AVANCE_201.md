# Avance del sistema después de la entrega 201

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

## Mejoras técnicas de la 201

- Comprobantes persistentes por actor y clave UUID para eliminar una zona con revisión original. La eliminación, desasignación y comprobante se confirman en una sola transacción.
- Repetir explícitamente la misma solicitud devuelve su comprobante sin eliminar otra vez; reutilizar la clave con otro contenido produce conflicto. La consulta independiente solo lee el comprobante del usuario autenticado.
- Revalidación de sesión/rol antes del commit; comprobantes inmutables en PostgreSQL y migración que impide su eliminación mediante downgrade destructivo.
- Servicio tipado optativo con validación estricta de procedencia, revisión y resultado, sin reintentos de negocio añadidos ni fallback hacia rutas antiguas. Pruebas reales de concurrencia, rollback y aislamiento, además de contratos frontend.
- La nueva tabla se incluye en los snapshots de protección operativa y las copias generales.

La interfaz existente conserva su estructura y colores. **La recuperación visual tras recargar y la adopción del nuevo protocolo por la pantalla siguen pendientes**; esta entrega prepara API y SDK, no declara idempotencia de todas las operaciones. No cambia cobros, OTP ni dependencias. Estos cierres técnicos no sustituyen los 13 criterios productivos pendientes, por lo que el porcentaje global permanece en 63%.
