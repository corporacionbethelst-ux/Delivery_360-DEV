# Avance del sistema después de la entrega 207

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

## Mejoras técnicas de la 207

- Copia operativa descargable desde las dos vistas del comprobante validado.
- Identidad completa, aislamiento de sesión y formato distinto de la recuperación.
- Errores privados en modal central y controles móviles conservados.
- Nuevo escenario real de replay de un comprobante ya confirmado y descargas.
- Cotejo de las tablas protegidas sin nuevas filas ni efectos de negocio.
- CI ampliado a 30 escenarios, conservando sus recorridos anteriores.

Las copias no tienen firma digital ni sustituyen el respaldo. La descarga no
contacta la API y no autoriza reenvíos. La idempotencia sigue limitada a la misma
cuenta/clave/identidad; los 13 criterios productivos requieren aceptación,
infraestructura, proveedores y acuerdos SLO/RPO/RTO.
