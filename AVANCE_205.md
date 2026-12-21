# Avance del sistema después de la entrega 205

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

## Mejoras técnicas de la 205

- Copia voluntaria de una solicitud pendiente en IndexedDB, aislada por cuenta.
- Reserva local transaccional que no sobrescribe otra copia desde dos pestañas.
- Recuperación después de cerrar la pestaña sin consultas ni reenvíos automáticos.
- Retirada exacta de la copia solo después de verificar su comprobante completo.
- Protección de lecturas tardías y retirada de datos al cambiar credenciales.
- Pruebas móviles con IndexedDB nativo y conservación de los casos anteriores.

El cierre de pestaña requiere guardar explícitamente la copia o el archivo.
Continúan pendientes respaldo automático, coordinación de escrituras de negocio
entre pestañas/dispositivos y recuperación de PATCH. Los 13 criterios productivos
requieren aceptación, infraestructura, proveedores y acuerdos SLO/RPO/RTO.
